from rest_framework import serializers

from apps.medicines.models import MedicineImage, MedicineMaster, TherapeuticCategory


class TherapeuticCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TherapeuticCategory
        fields = ("id", "name", "slug", "parent", "description", "sort_order")


class MedicineImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicineImage
        fields = ("id", "image", "alt_text", "sort_order")


class MedicineMasterSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    images = MedicineImageSerializer(many=True, read_only=True)

    class Meta:
        model = MedicineMaster
        fields = (
            "id",
            "name",
            "slug",
            "generic_name",
            "brand",
            "composition",
            "category",
            "category_name",
            "dosage_form",
            "strength",
            "pack_size",
            "manufacturer",
            "image",
            "images",
            "prescription_required",
            "schedule_type",
            "description",
        )
