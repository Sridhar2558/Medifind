from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel


class Review(TimeStampedModel):
    """Customer review & rating for a medical shop, with optional shopkeeper reply."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True)
    reply = models.TextField(blank=True)
    replied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="review_replies",
    )
    replied_at = models.DateTimeField(null=True, blank=True)
    is_visible = models.BooleanField(default=True, db_index=True)

    class Meta:
        unique_together = ("user", "shop")
        ordering = ["-created_at"]
        verbose_name = "Shop Review"
        verbose_name_plural = "Shop Reviews"

    def __str__(self) -> str:
        return f"{self.rating}★ for {self.shop.name} by {self.user.email}"
