from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.analytics.models import SearchLog, ShopViewLog
from apps.core.geo import bounding_box
from apps.core.models import ReportIncorrectData
from apps.payments.models import PaymentTransaction
from apps.shops.models import MedicalShop
from apps.subscriptions.models import ShopSubscription


def get_shop_analytics(shop: MedicalShop, days: int = 30) -> dict:
    """Compute profile views, direction/call clicks, and medicine search counts for a shop."""
    since = timezone.now() - timedelta(days=days)
    logs = ShopViewLog.objects.filter(shop=shop, created_at__gte=since)
    breakdown = dict(
        logs.values("action_type").annotate(cnt=Count("id")).values_list("action_type", "cnt")
    )

    # Searches matching medicines stocked by this shop
    stocked_names = list(
        shop.inventory_items.select_related("medicine").values_list("medicine__name", flat=True)[:200]
    )
    matched_searches = 0
    if stocked_names:
        q_filter = Q()
        for name in stocked_names[:50]:
            q_filter |= Q(query__icontains=name)
        matched_searches = SearchLog.objects.filter(created_at__gte=since).filter(q_filter).count()

    return {
        "shop_id": shop.id,
        "shop_name": shop.name,
        "period_days": days,
        "profile_views": breakdown.get(ShopViewLog.ActionType.VIEW, 0),
        "direction_clicks": breakdown.get(ShopViewLog.ActionType.DIRECTION_CLICK, 0),
        "call_clicks": breakdown.get(ShopViewLog.ActionType.CALL_CLICK, 0),
        "whatsapp_clicks": breakdown.get(ShopViewLog.ActionType.WHATSAPP_CLICK, 0),
        "stocked_medicine_searches": matched_searches,
        "inventory_count": shop.inventory_items.count(),
        "rating_avg": float(shop.rating_avg),
        "review_count": shop.review_count,
    }


def get_demand_insights(shop: MedicalShop, radius_km: float = 10.0, days: int = 30, limit: int = 15) -> list:
    """Most-searched medicines near the shop (Premium/Enterprise demand insights)."""
    since = timezone.now() - timedelta(days=days)
    min_lat, max_lat, min_lng, max_lng = bounding_box(shop.lat, shop.lng, radius_km)
    qs = SearchLog.objects.filter(
        created_at__gte=since,
        lat__gte=min_lat,
        lat__lte=max_lat,
        lng__gte=min_lng,
        lng__lte=max_lng,
    )
    return list(
        qs.values("query")
        .annotate(search_count=Count("id"))
        .order_by("-search_count")[:limit]
    )


def get_platform_kpis() -> dict:
    """Super Admin platform-wide KPI summary (subscription revenue only)."""
    now = timezone.now()
    month_start = now - timedelta(days=30)

    total_revenue = (
        PaymentTransaction.objects.filter(status=PaymentTransaction.Status.SUCCEEDED).aggregate(
            total=Sum("total_amount")
        )["total"]
        or 0
    )
    monthly_revenue = (
        PaymentTransaction.objects.filter(
            status=PaymentTransaction.Status.SUCCEEDED,
            paid_at__gte=month_start,
        ).aggregate(total=Sum("total_amount"))["total"]
        or 0
    )

    return {
        "total_users": User.objects.filter(role=User.Role.USER).count(),
        "total_shopkeepers": User.objects.filter(role=User.Role.SHOPKEEPER).count(),
        "total_shops": MedicalShop.objects.count(),
        "active_shops": MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED).count(),
        "pending_shop_approvals": MedicalShop.objects.filter(status=MedicalShop.Status.PENDING).count(),
        "total_searches": SearchLog.objects.count(),
        "searches_last_30d": SearchLog.objects.filter(created_at__gte=month_start).count(),
        "total_shop_views": ShopViewLog.objects.filter(action_type=ShopViewLog.ActionType.VIEW).count(),
        "active_subscriptions": ShopSubscription.objects.filter(
            status__in=[ShopSubscription.Status.TRIAL, ShopSubscription.Status.ACTIVE, ShopSubscription.Status.GRACE]
        ).count(),
        "subscription_revenue_total": float(total_revenue),
        "subscription_revenue_30d": float(monthly_revenue),
        "open_data_reports": ReportIncorrectData.objects.filter(status=ReportIncorrectData.Status.OPEN).count(),
    }
