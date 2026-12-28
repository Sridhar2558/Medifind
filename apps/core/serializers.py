from rest_framework import serializers

from apps.core.models import ContentPage, ReportIncorrectData
from apps.shops.models import MedicalShop


class ContentPageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentPage
        fields = ("id", "page_type", "title", "slug", "body", "sort_order", "updated_at")
        read_only_fields = fields


class ReportIncorrectDataSerializer(serializers.ModelSerializer):
    shop_name = serializers.CharField(source="shop.name", read_only=True)
    medicine_name = serializers.CharField(source="medicine.name", read_only=True, default=None)

    class Meta:
        model = ReportIncorrectData
        fields = (
            "id",
            "shop",
            "shop_name",
            "medicine",
            "medicine_name",
            "issue_type",
            "reported_price",
            "comment",
            "status",
            "created_at",
        )
        read_only_fields = ("id", "status", "created_at")
        
class ShopRegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalShop
        fields = ("license_doc",)   # must be present