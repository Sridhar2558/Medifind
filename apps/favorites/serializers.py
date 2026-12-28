from rest_framework import serializers

from apps.favorites.models import FavoriteMedicine, FavoriteShop
from apps.medicines.serializers import MedicineMasterSerializer
from apps.shops.serializers import MedicalShopSummarySerializer


class FavoriteShopSerializer(serializers.ModelSerializer):
    shop_detail = MedicalShopSummarySerializer(source="shop", read_only=True)

    class Meta:
        model = FavoriteShop
        fields = ("id", "shop", "shop_detail", "created_at")
        read_only_fields = ("id", "created_at")


class FavoriteMedicineSerializer(serializers.ModelSerializer):
    medicine_detail = MedicineMasterSerializer(source="medicine", read_only=True)

    class Meta:
        model = FavoriteMedicine
        fields = ("id", "medicine", "medicine_detail", "created_at")
        read_only_fields = ("id", "created_at")
