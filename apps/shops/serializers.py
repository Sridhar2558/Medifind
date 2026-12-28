from rest_framework import serializers

from apps.medicines.models import MedicineMaster
from apps.shops.models import MedicalShop, ShopImage, ShopInventory, ShopOffer, ShopStaff


class ShopImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShopImage
        fields = ("id", "image", "caption", "is_primary", "sort_order")


class ShopOfferSerializer(serializers.ModelSerializer):
    is_currently_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = ShopOffer
        fields = (
            "id",
            "shop",
            "title",
            "description",
            "discount_pct",
            "min_order_value",
            "valid_from",
            "valid_until",
            "is_banner",
            "is_active",
            "is_currently_valid",
            "created_at",
        )
        read_only_fields = ("id", "shop", "created_at")


class ShopInventorySerializer(serializers.ModelSerializer):
    medicine_name = serializers.CharField(source="medicine.name", read_only=True)
    medicine_brand = serializers.CharField(source="medicine.brand", read_only=True)
    medicine_generic_name = serializers.CharField(source="medicine.generic_name", read_only=True)
    medicine_composition = serializers.CharField(source="medicine.composition", read_only=True)
    prescription_required = serializers.BooleanField(
        source="medicine.prescription_required", read_only=True
    )
    medicine_image = serializers.ImageField(source="medicine.image", read_only=True)

    class Meta:
        model = ShopInventory
        fields = (
            "id",
            "shop",
            "medicine",
            "medicine_name",
            "medicine_brand",
            "medicine_generic_name",
            "medicine_composition",
            "medicine_image",
            "prescription_required",
            "price",
            "mrp",
            "discount_pct",
            "stock_status",
            "stock_qty",
            "offer_text",
            "is_available",
            "is_hidden_by_plan",
            "updated_at",
        )
        read_only_fields = ("id", "shop", "discount_pct", "is_hidden_by_plan", "updated_at")

    def validate(self, attrs):
        price = attrs.get("price", getattr(self.instance, "price", None))
        mrp = attrs.get("mrp", getattr(self.instance, "mrp", None))
        if price and mrp and price > mrp:
            raise serializers.ValidationError({"price": "Selling price cannot exceed MRP."})
        return attrs


class ShopStaffSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = ShopStaff
        fields = (
            "id",
            "shop",
            "user",
            "user_email",
            "user_name",
            "designation",
            "can_manage_inventory",
            "can_manage_offers",
            "is_active",
        )
        read_only_fields = ("id", "shop")


class MedicalShopSummarySerializer(serializers.ModelSerializer):
    distance_km = serializers.FloatField(read_only=True, required=False)
    is_open = serializers.SerializerMethodField()
    has_verified_badge = serializers.BooleanField(read_only=True)
    google_maps_url = serializers.CharField(read_only=True)
    primary_image = serializers.SerializerMethodField()
    plan_slug = serializers.SerializerMethodField()

    class Meta:
        model = MedicalShop
        fields = (
            "id",
            "name",
            "slug",
            "address",
            "city",
            "state",
            "pincode",
            "lat",
            "lng",
            "phone",
            "whatsapp",
            "opening_time",
            "closing_time",
            "weekly_timings",
            "is_manually_closed",
            "is_open",
            "status",
            "rating_avg",
            "review_count",
            "distance_km",
            "has_verified_badge",
            "plan_slug",
            "google_maps_url",
            "primary_image",
        )

    def get_is_open(self, obj) -> bool:
        return obj.is_open_now()

    def get_primary_image(self, obj):
        img = obj.images.filter(is_primary=True).first() or obj.images.first()
        if not img or not img.image:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(img.image.url) if request else img.image.url

    def get_plan_slug(self, obj):
        sub = obj.active_subscription
        return sub.plan.slug if sub else None


class MedicalShopDetailSerializer(MedicalShopSummarySerializer):
    images = ShopImageSerializer(many=True, read_only=True)
    offers = serializers.SerializerMethodField()
    inventory = serializers.SerializerMethodField()

    class Meta(MedicalShopSummarySerializer.Meta):
        fields = MedicalShopSummarySerializer.Meta.fields + (
            "license_no",
            "gst_no",
            "email",
            "description",
            "delivery_radius_km",
            "images",
            "offers",
            "inventory",
            "created_at",
        )

    def get_offers(self, obj):
        qs = obj.offers.filter(is_active=True)
        return ShopOfferSerializer(qs, many=True).data

    def get_inventory(self, obj):
        qs = obj.inventory_items.filter(
            is_available=True, is_hidden_by_plan=False
        ).select_related("medicine")[:100]
        return ShopInventorySerializer(qs, many=True).data


class ShopRegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalShop
        fields = (
            "id",
            "name",
            "license_no",
            "license_doc",
            "gst_no",
            "description",
            "address",
            "city",
            "state",
            "pincode",
            "lat",
            "lng",
            "phone",
            "whatsapp",
            "email",
            "opening_time",
            "closing_time",
            "weekly_timings",
            "delivery_radius_km",
        )
        read_only_fields = ("id",)


class ShopTrackEventSerializer(serializers.Serializer):
    action_type = serializers.ChoiceField(
        choices=["view", "direction_click", "call_click", "whatsapp_click"]
    )
    source = serializers.CharField(max_length=50, required=False, default="app")


class ShopToggleOpenSerializer(serializers.Serializer):
    is_manually_closed = serializers.BooleanField()
    shop_id = serializers.IntegerField(required=False)


class AdminShopActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
