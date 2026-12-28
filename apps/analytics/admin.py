from django.contrib import admin
from apps.analytics.models import SearchLog, ShopViewLog


@admin.register(SearchLog)
class SearchLogAdmin(admin.ModelAdmin):
    list_display = ("query", "user", "result_count", "radius_km", "sort_by", "created_at")
    list_filter = ("sort_by", "created_at")
    search_fields = ("query", "user__email")
    readonly_fields = ("created_at",)


@admin.register(ShopViewLog)
class ShopViewLogAdmin(admin.ModelAdmin):
    list_display = ("shop", "action_type", "user", "source", "created_at")
    list_filter = ("action_type", "source", "created_at")
    search_fields = ("shop__name", "user__email")
    readonly_fields = ("created_at",)
