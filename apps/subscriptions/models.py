from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class SubscriptionPlan(TimeStampedModel):
    """Shopkeeper subscription tiers (payments exist ONLY for these plans)."""

    class BillingCycle(models.TextChoices):
        TRIAL = "trial", "Trial"
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        YEARLY = "yearly", "Yearly"
        CUSTOM = "custom", "Custom"

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=10, default="INR")
    duration_days = models.PositiveIntegerField(default=30)
    billing_cycle = models.CharField(
        max_length=20,
        choices=BillingCycle.choices,
        default=BillingCycle.MONTHLY,
    )
    max_products = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Null means unlimited products.",
    )
    max_staff = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Null means unlimited staff accounts.",
    )
    max_offer_banners = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Null means unlimited offer banners.",
    )
    search_priority_boost = models.PositiveSmallIntegerField(
        default=0,
        help_text="0=Standard, 1=Priority (Standard plan), 2=Top-of-search (Premium/Enterprise).",
    )
    features = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "List of enabled feature keys, e.g. "
            "['basic_listing', 'analytics', 'verified_badge', 'bulk_import', "
            "'demand_insights', 'homepage_banner', 'priority_listing', "
            "'top_placement', 'api_access', 'multi_branch']."
        ),
    )
    support_level = models.CharField(max_length=60, default="Standard support")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "price"]
        verbose_name = "Subscription Plan"
        verbose_name_plural = "Subscription Plans"

    def has_feature(self, feature_key: str) -> bool:
        if isinstance(self.features, dict):
            return bool(self.features.get(feature_key, False))
        return feature_key in (self.features or [])

    def __str__(self) -> str:
        return f"{self.name} (₹{self.price}/{self.billing_cycle})"


class ShopSubscription(TimeStampedModel):
    """Active or historical subscription attached to a MedicalShop."""

    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        GRACE = "grace", "Grace Period"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="subscriptions",
    )
    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="shop_subscriptions",
    )
    start_date = models.DateTimeField(default=timezone.now)
    end_date = models.DateTimeField(db_index=True)
    grace_until = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.TRIAL,
        db_index=True,
    )
    payment_id = models.CharField(max_length=150, blank=True)
    auto_renew = models.BooleanField(default=False)
    last_reminder_stage = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Tracks last reminder sent: 7, 3, or 1 day(s) before expiry.",
    )
    override_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-end_date", "-created_at"]
        verbose_name = "Shop Subscription"
        verbose_name_plural = "Shop Subscriptions"
        indexes = [
            models.Index(fields=["shop", "status", "end_date"]),
            models.Index(fields=["status", "end_date"]),
        ]

    def save(self, *args, **kwargs):
        if self.end_date and not self.grace_until:
            grace_days = getattr(settings, "SUBSCRIPTION_GRACE_PERIOD_DAYS", 3)
            self.grace_until = self.end_date + timedelta(days=grace_days)
        super().save(*args, **kwargs)

    @property
    def is_effective(self) -> bool:
        now = timezone.now()
        if self.status in (self.Status.ACTIVE, self.Status.TRIAL):
            return now <= (self.grace_until or self.end_date)
        if self.status == self.Status.GRACE:
            return bool(self.grace_until and now <= self.grace_until)
        return False

    @property
    def is_in_grace_period(self) -> bool:
        now = timezone.now()
        return self.end_date < now <= (self.grace_until or self.end_date)

    @property
    def days_remaining(self) -> int:
        delta = self.end_date - timezone.now()
        return max(0, delta.days)

    def has_feature(self, feature_key: str) -> bool:
        if not self.is_effective:
            return False
        return self.plan.has_feature(feature_key)

    def __str__(self) -> str:
        return f"{self.shop.name} — {self.plan.name} ({self.status})"
