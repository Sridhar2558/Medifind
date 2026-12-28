from django.contrib import admin
from apps.reviews.models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("shop", "user", "rating", "is_visible", "replied_at", "created_at")
    list_filter = ("rating", "is_visible", "created_at")
    search_fields = ("shop__name", "user__email", "comment", "reply")
    raw_id_fields = ("shop", "user", "replied_by")
