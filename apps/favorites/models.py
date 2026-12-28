from django.conf import settings
from django.db import models


class FavoriteShop(models.Model):
    """Customer's saved/favorited medical shops."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_shops",
    )
    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="favorited_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "shop")
        ordering = ["-created_at"]
        verbose_name = "Favorite Shop"
        verbose_name_plural = "Favorite Shops"

    def __str__(self) -> str:
        return f"{self.user.email} ♥ {self.shop.name}"


class FavoriteMedicine(models.Model):
    """Customer's saved/wishlisted medicines (receives price-drop alerts)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_medicines",
    )
    medicine = models.ForeignKey(
        "medicines.MedicineMaster",
        on_delete=models.CASCADE,
        related_name="favorited_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "medicine")
        ordering = ["-created_at"]
        verbose_name = "Favorite Medicine"
        verbose_name_plural = "Favorite Medicines"

    def __str__(self) -> str:
        return f"{self.user.email} ♥ {self.medicine.name}"
