from datetime import timedelta
from django.contrib import admin

from apps.subscriptions.models import ShopSubscription, SubscriptionPlan


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "price", "billing_cycle", "duration_days", "max_products", "max_staff", "search_priority_boost", "is_active")
    list_filter = ("billing_cycle", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("sort_order", "price")


@admin.register(ShopSubscription)
class ShopSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("shop", "plan", "status", "start_date", "end_date", "grace_until", "auto_renew", "payment_id")
    list_filter = ("status", "plan", "auto_renew")
    search_fields = ("shop__name", "payment_id")
    raw_id_fields = ("shop",)
    actions = ["extend_30_days", "mark_expired"]

    @admin.action(description="Manually extend selected subscriptions by 30 days")
    def extend_30_days(self, request, queryset):
        for sub in queryset:
            sub.end_date = sub.end_date + timedelta(days=30)
            sub.grace_until = sub.end_date + timedelta(days=3)
            sub.status = ShopSubscription.Status.ACTIVE
            sub.override_notes = (sub.override_notes + f"\nExtended +30d by {request.user.email}").strip()
            sub.save()
        self.message_user(request, f"Extended {queryset.count()} subscription(s) by 30 days.")

    @admin.action(description="Force expire selected subscriptions")
    def mark_expired(self, request, queryset):
        from apps.subscriptions.services import enforce_plan_product_limit

        for sub in queryset.select_related("shop"):
            sub.status = ShopSubscription.Status.EXPIRED
            sub.save(update_fields=["status", "updated_at"])
            enforce_plan_product_limit(sub.shop, None)
        self.message_user(request, f"Expired {queryset.count()} subscription(s).")
