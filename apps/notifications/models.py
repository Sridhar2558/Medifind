from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app and FCM push notifications."""

    class NotificationType(models.TextChoices):
        PRICE_DROP = "price_drop", "Price Drop Alert"
        NEW_OFFER = "new_offer", "New Shop Offer"
        SUBSCRIPTION = "subscription", "Subscription Reminder"
        SHOP_STATUS = "shop_status", "Shop Approval Status"
        REVIEW = "review", "Review Activity"
        BROADCAST = "broadcast", "Platform Broadcast"
        SYSTEM = "system", "System"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    body = models.TextField()
    notification_type = models.CharField(
        max_length=25,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
        db_index=True,
    )
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    push_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Notification"
        verbose_name_plural = "Notifications"
        indexes = [
            models.Index(fields=["user", "is_read", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.notification_type}] {self.title} -> {self.user.email}"
