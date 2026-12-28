from rest_framework import serializers

from apps.subscriptions.models import ShopSubscription, SubscriptionPlan


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "price",
            "currency",
            "duration_days",
            "billing_cycle",
            "max_products",
            "max_staff",
            "max_offer_banners",
            "search_priority_boost",
            "features",
            "support_level",
            "sort_order",
        )


class ShopSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    is_effective = serializers.BooleanField(read_only=True)
    is_in_grace_period = serializers.BooleanField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)

    class Meta:
        model = ShopSubscription
        fields = (
            "id",
            "shop",
            "plan",
            "start_date",
            "end_date",
            "grace_until",
            "status",
            "payment_id",
            "auto_renew",
            "is_effective",
            "is_in_grace_period",
            "days_remaining",
            "override_notes",
        )


class SubscriptionUpgradeSerializer(serializers.Serializer):
    plan_slug = serializers.SlugField()
    gateway = serializers.ChoiceField(choices=[("razorpay", "Razorpay"), ("stripe", "Stripe")], default="razorpay")
    shop_id = serializers.IntegerField(required=False)
