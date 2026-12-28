import csv
from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from apps.core.audit import log_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.shops.models import MedicalShop, ShopImage, ShopInventory, ShopOffer, ShopStaff
from apps.subscriptions.services import assign_free_trial


class ShopImageInline(admin.TabularInline):
    model = ShopImage
    extra = 0


class ShopStaffInline(admin.TabularInline):
    model = ShopStaff
    extra = 0
    raw_id_fields = ("user",)


class ShopOfferInline(admin.TabularInline):
    model = ShopOffer
    extra = 0


@admin.register(MedicalShop)
class MedicalShopAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "license_no",
        "city",
        "status_badge",
        "license_viewer",
        "rating_avg",
        "review_count",
        "is_manually_closed",
        "created_at",
    )
    list_filter = ("status", "city", "is_manually_closed", "created_at")
    search_fields = ("name", "license_no", "gst_no", "phone", "city", "pincode", "owner__email")
    readonly_fields = ("license_viewer", "rating_avg", "review_count", "verified_by", "verified_at", "created_at", "updated_at")
    inlines = [ShopImageInline, ShopStaffInline, ShopOfferInline]
    actions = ["approve_shops", "reject_shops", "suspend_shops", "export_shops_csv"]

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("owner")
        if request.user.is_superuser or request.user.role == "admin":
            return qs
        # Shopkeepers accessing admin only see their own shops
        return qs.filter(owner=request.user)

    @admin.display(description="Status")
    def status_badge(self, obj):
        colors = {
            "approved": "#16a34a",
            "pending": "#d97706",
            "rejected": "#dc2626",
            "suspended": "#6b7280",
        }
        color = colors.get(obj.status, "#374151")
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;">{}</span>',
            color,
            obj.get_status_display(),
        )

    @admin.display(description="License Doc")
    def license_viewer(self, obj):
        if obj.license_doc:
            return format_html('<a href="{}" target="_blank" rel="noopener">View License</a>', obj.license_doc.url)
        return "—"

    @admin.action(description="Approve selected shops (+ start 14-day Free Trial)")
    def approve_shops(self, request, queryset):
        count = 0
        for shop in queryset.select_related("owner"):
            shop.status = MedicalShop.Status.APPROVED
            shop.verified_by = request.user
            shop.verified_at = timezone.now()
            shop.rejection_reason = ""
            shop.save(update_fields=["status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
            assign_free_trial(shop)
            notify_user(
                shop.owner,
                title=f"Shop Approved: {shop.name}",
                body="Your shop is now live on MediFind with a 14-day Free Trial!",
                notification_type=Notification.NotificationType.SHOP_STATUS,
            )
            log_audit(request.user, "shop.approved_admin", target=shop, request=request)
            count += 1
        self.message_user(request, f"Approved {count} shop(s).")

    @admin.action(description="Reject selected shops")
    def reject_shops(self, request, queryset):
        updated = queryset.update(status=MedicalShop.Status.REJECTED)
        self.message_user(request, f"Rejected {updated} shop(s).")

    @admin.action(description="Suspend selected shops")
    def suspend_shops(self, request, queryset):
        updated = queryset.update(status=MedicalShop.Status.SUSPENDED)
        self.message_user(request, f"Suspended {updated} shop(s).")

    @admin.action(description="Export selected shops to CSV")
    def export_shops_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="medifind_shops_export.csv"'
        writer = csv.writer(response)
        writer.writerow(["ID", "Name", "License", "City", "Pincode", "Status", "Phone", "Rating"])
        for shop in queryset:
            writer.writerow([shop.id, shop.name, shop.license_no, shop.city, shop.pincode, shop.status, shop.phone, shop.rating_avg])
        return response


@admin.register(ShopInventory)
class ShopInventoryAdmin(admin.ModelAdmin):
    list_display = ("medicine", "shop", "price", "mrp", "discount_pct", "stock_status", "is_available", "is_hidden_by_plan", "updated_at")
    list_filter = ("stock_status", "is_available", "is_hidden_by_plan")
    search_fields = ("medicine__name", "medicine__brand", "shop__name")
    raw_id_fields = ("shop", "medicine")


@admin.register(ShopOffer)
class ShopOfferAdmin(admin.ModelAdmin):
    list_display = ("title", "shop", "discount_pct", "min_order_value", "is_banner", "is_active", "valid_until")
    list_filter = ("is_active", "is_banner")
    search_fields = ("title", "shop__name")
