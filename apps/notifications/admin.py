from django.contrib import admin
from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "notification_type", "is_read", "push_sent", "created_at")
    list_filter = ("notification_type", "is_read", "push_sent")
    search_fields = ("title", "body", "user__email")
    raw_id_fields = ("user",)
