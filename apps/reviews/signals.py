from decimal import Decimal

from django.db.models import Avg, Count
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.reviews.models import Review
from apps.shops.models import MedicalShop


def recompute_shop_rating(shop_id: int):
    stats = Review.objects.filter(shop_id=shop_id, is_visible=True).aggregate(
        avg=Avg("rating"), count=Count("id")
    )
    avg_val = round(Decimal(str(stats["avg"] or 0)), 2)
    MedicalShop.objects.filter(pk=shop_id).update(
        rating_avg=avg_val, review_count=stats["count"] or 0
    )


@receiver(post_save, sender=Review)
def review_saved_handler(sender, instance, **kwargs):
    recompute_shop_rating(instance.shop_id)


@receiver(post_delete, sender=Review)
def review_deleted_handler(sender, instance, **kwargs):
    recompute_shop_rating(instance.shop_id)
