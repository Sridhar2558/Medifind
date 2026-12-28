from django.conf import settings
from django.db import models


class SearchLog(models.Model):
    """Logs user medicine searches for history & shopkeeper demand insights."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="search_logs",
    )
    query = models.CharField(max_length=255, db_index=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    radius_km = models.FloatField(default=5.0)
    sort_by = models.CharField(max_length=20, default="distance")
    result_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Search Log"
        verbose_name_plural = "Search Logs"
        indexes = [
            models.Index(fields=["query", "-created_at"]),
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["lat", "lng", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Search '{self.query}' ({self.result_count} results)"


class ShopViewLog(models.Model):
    """Tracks user engagement with a medical shop (views, directions, calls)."""

    class ActionType(models.TextChoices):
        VIEW = "view", "Profile View"
        DIRECTION_CLICK = "direction_click", "Get Directions Click"
        CALL_CLICK = "call_click", "Call Click"
        WHATSAPP_CLICK = "whatsapp_click", "WhatsApp Click"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shop_view_logs",
    )
    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="view_logs",
    )
    action_type = models.CharField(
        max_length=20,
        choices=ActionType.choices,
        default=ActionType.VIEW,
        db_index=True,
    )
    source = models.CharField(max_length=50, blank=True, help_text="e.g., search, compare, nearby")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Shop View Log"
        verbose_name_plural = "Shop View Logs"
        indexes = [
            models.Index(fields=["shop", "action_type", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action_type} @ {self.shop.name}"
