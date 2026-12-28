from django.contrib import admin
from django.utils import timezone

from apps.core.models import AuditLog, ContentPage, ReportIncorrectData


@admin.register(ContentPage)
class ContentPageAdmin(admin.ModelAdmin):
    list_display = ("title", "page_type", "slug", "sort_order", "is_published", "updated_at")
    list_filter = ("page_type", "is_published")
    search_fields = ("title", "body")
    prepopulated_fields = {"slug": ("title",)}
    ordering = ("page_type", "sort_order")


@admin.register(ReportIncorrectData)
class ReportIncorrectDataAdmin(admin.ModelAdmin):
    list_display = ("issue_type", "shop", "medicine", "reported_price", "status", "user", "created_at")
    list_filter = ("status", "issue_type", "created_at")
    search_fields = ("shop__name", "medicine__name", "comment")
    raw_id_fields = ("shop", "medicine", "user", "resolved_by")
    actions = ["mark_resolved", "mark_dismissed"]

    @admin.action(description="Mark selected reports as Resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(
            status=ReportIncorrectData.Status.RESOLVED,
            resolved_by=request.user,
            resolved_at=timezone.now(),
        )

    @admin.action(description="Mark selected reports as Dismissed")
    def mark_dismissed(self, request, queryset):
        queryset.update(
            status=ReportIncorrectData.Status.DISMISSED,
            resolved_by=request.user,
            resolved_at=timezone.now(),
        )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_model", "target_id", "ip_address")
    list_filter = ("action", "target_model", "created_at")
    search_fields = ("actor__email", "action", "description")
    readonly_fields = ("actor", "action", "target_model", "target_id", "description", "metadata", "ip_address", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
