from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.subscriptions.models import ShopSubscription, SubscriptionPlan


def get_or_create_trial_plan() -> SubscriptionPlan:
    plan, _ = SubscriptionPlan.objects.get_or_create(
        slug="free-trial",
        defaults={
            "name": "Free Trial",
            "description": "14-day free trial with up to 50 products.",
            "price": 0,
            "duration_days": getattr(settings, "TRIAL_DURATION_DAYS", 14),
            "billing_cycle": SubscriptionPlan.BillingCycle.TRIAL,
            "max_products": getattr(settings, "TRIAL_MAX_PRODUCTS", 50),
            "max_staff": 0,
            "max_offer_banners": 0,
            "search_priority_boost": 0,
            "features": ["basic_listing"],
            "support_level": "Standard support",
            "sort_order": 0,
        },
    )
    return plan


@transaction.atomic
def assign_free_trial(shop) -> ShopSubscription:
    """Provision a 14-day free trial subscription when a shop is approved."""
    existing = shop.subscriptions.first()
    if existing:
        return existing
    plan = get_or_create_trial_plan()
    now = timezone.now()
    end_date = now + timedelta(days=plan.duration_days)
    grace_days = getattr(settings, "SUBSCRIPTION_GRACE_PERIOD_DAYS", 3)
    return ShopSubscription.objects.create(
        shop=shop,
        plan=plan,
        start_date=now,
        end_date=end_date,
        grace_until=end_date + timedelta(days=grace_days),
        status=ShopSubscription.Status.TRIAL,
    )


def enforce_plan_product_limit(shop, plan: SubscriptionPlan | None = None):
    """
    Apply plan's `max_products` limit without deleting shop data.
    Items beyond the limit are marked `is_hidden_by_plan=True` so they stop
    appearing in public search until the shopkeeper upgrades.
    """
    from apps.shops.models import ShopInventory

    if plan is None:
        sub = shop.active_subscription
        plan = sub.plan if sub else None

    qs = ShopInventory.objects.filter(shop=shop).order_by("created_at", "id")
    if plan is None or plan.max_products == 0:
        qs.update(is_hidden_by_plan=True)
        return
    if plan.max_products is None:
        # Unlimited products
        qs.filter(is_hidden_by_plan=True).update(is_hidden_by_plan=False)
        return

    visible_ids = list(qs.values_list("id", flat=True)[: plan.max_products])
    qs.filter(id__in=visible_ids).update(is_hidden_by_plan=False)
    qs.exclude(id__in=visible_ids).update(is_hidden_by_plan=True)


@transaction.atomic
def activate_subscription(
    shop,
    plan: SubscriptionPlan,
    payment_id: str = "",
    auto_renew: bool = False,
    override_notes: str = "",
) -> ShopSubscription:
    """Activate a paid/admin-override subscription and unhide eligible inventory items."""
    now = timezone.now()
    # Mark prior active/trial/grace subscriptions as cancelled/superseded
    shop.subscriptions.filter(
        status__in=[
            ShopSubscription.Status.TRIAL,
            ShopSubscription.Status.ACTIVE,
            ShopSubscription.Status.GRACE,
        ]
    ).update(status=ShopSubscription.Status.CANCELLED)

    end_date = now + timedelta(days=plan.duration_days)
    grace_days = getattr(settings, "SUBSCRIPTION_GRACE_PERIOD_DAYS", 3)
    sub = ShopSubscription.objects.create(
        shop=shop,
        plan=plan,
        start_date=now,
        end_date=end_date,
        grace_until=end_date + timedelta(days=grace_days),
        status=ShopSubscription.Status.ACTIVE,
        payment_id=payment_id,
        auto_renew=auto_renew,
        override_notes=override_notes,
    )
    enforce_plan_product_limit(shop, plan)
    return sub


def check_product_quota(shop) -> tuple[bool, int, int | None]:
    """Return (can_add_more, current_count, max_allowed_or_None)."""
    sub = shop.active_subscription
    current = shop.inventory_items.count()
    if not sub or not sub.is_effective:
        return (False, current, 0)
    limit = sub.plan.max_products
    if limit is None:
        return (True, current, None)
    return (current < limit, current, limit)


def check_staff_quota(shop) -> tuple[bool, int, int | None]:
    sub = shop.active_subscription
    current = shop.staff_members.filter(is_active=True).count()
    if not sub or not sub.is_effective:
        return (False, current, 0)
    limit = sub.plan.max_staff
    if limit is None:
        return (True, current, None)
    return (current < limit, current, limit)


def check_banner_quota(shop) -> tuple[bool, int, int | None]:
    sub = shop.active_subscription
    current = shop.offers.filter(is_banner=True, is_active=True).count()
    if not sub or not sub.is_effective:
        return (False, current, 0)
    limit = sub.plan.max_offer_banners
    if limit is None:
        return (True, current, None)
    return (current < limit, current, limit)


def process_expiry_transitions(now=None) -> dict:
    """Move ended subscriptions into 3-day grace period, and grace-elapsed ones into expired."""
    now = now or timezone.now()
    moved_to_grace = 0
    moved_to_expired = 0

    to_grace = ShopSubscription.objects.filter(
        status__in=[ShopSubscription.Status.TRIAL, ShopSubscription.Status.ACTIVE],
        end_date__lt=now,
    ).select_related("shop", "shop__owner", "plan")

    for sub in to_grace:
        grace_until = sub.grace_until or (
            sub.end_date + timedelta(days=getattr(settings, "SUBSCRIPTION_GRACE_PERIOD_DAYS", 3))
        )
        if now <= grace_until:
            sub.status = ShopSubscription.Status.GRACE
            sub.grace_until = grace_until
            sub.save(update_fields=["status", "grace_until", "updated_at"])
            notify_user(
                sub.shop.owner,
                title="Subscription in 3-day grace period",
                body=(
                    f"Your '{sub.plan.name}' plan for {sub.shop.name} has ended. "
                    f"Renew within 3 days to keep your listings active."
                ),
                notification_type=Notification.NotificationType.SUBSCRIPTION,
                data={"shop_id": sub.shop_id, "subscription_id": sub.id},
            )
            moved_to_grace += 1
        else:
            sub.status = ShopSubscription.Status.EXPIRED
            sub.save(update_fields=["status", "updated_at"])
            enforce_plan_product_limit(sub.shop, None)
            moved_to_expired += 1

    to_expire = ShopSubscription.objects.filter(
        status=ShopSubscription.Status.GRACE,
        grace_until__lt=now,
    ).select_related("shop", "shop__owner", "plan")

    for sub in to_expire:
        sub.status = ShopSubscription.Status.EXPIRED
        sub.save(update_fields=["status", "updated_at"])
        enforce_plan_product_limit(sub.shop, None)
        notify_user(
            sub.shop.owner,
            title="Subscription expired",
            body=(
                f"Your '{sub.plan.name}' plan for {sub.shop.name} has expired. "
                f"Your inventory data is safely preserved—renew to re-enable listings."
            ),
            notification_type=Notification.NotificationType.SUBSCRIPTION,
            data={"shop_id": sub.shop_id, "subscription_id": sub.id},
        )
        moved_to_expired += 1

    return {"moved_to_grace": moved_to_grace, "moved_to_expired": moved_to_expired}


def send_expiry_reminder_notifications(now=None) -> int:
    """Send 7-day, 3-day, and 1-day expiry reminders (email + in-app + FCM)."""
    now = now or timezone.now()
    sent = 0
    stages = [7, 3, 1]
    subs = ShopSubscription.objects.filter(
        status__in=[ShopSubscription.Status.TRIAL, ShopSubscription.Status.ACTIVE],
        end_date__gt=now,
    ).select_related("shop", "shop__owner", "plan")

    for sub in subs:
        days_left = (sub.end_date - now).days
        matched_stage = None
        for stage in stages:
            if days_left <= stage and (sub.last_reminder_stage is None or sub.last_reminder_stage > stage):
                matched_stage = stage
        if matched_stage is None:
            continue
        title = f"Subscription expires in {matched_stage} day(s)"
        body = (
            f"Your '{sub.plan.name}' subscription for {sub.shop.name} "
            f"expires on {sub.end_date:%d %b %Y}. Renew to avoid interruption."
        )
        notify_user(
            sub.shop.owner,
            title=title,
            body=body,
            notification_type=Notification.NotificationType.SUBSCRIPTION,
            data={"shop_id": sub.shop_id, "days_left": matched_stage},
        )
        send_mail(
            subject=f"[MediFind] {title}",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[sub.shop.owner.email],
            fail_silently=True,
        )
        sub.last_reminder_stage = matched_stage
        sub.save(update_fields=["last_reminder_stage", "updated_at"])
        sent += 1
    return sent
