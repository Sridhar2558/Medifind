from rest_framework import serializers

from apps.reviews.models import Review


class ReviewSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    shop_name = serializers.CharField(source="shop.name", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "user",
            "user_name",
            "shop",
            "shop_name",
            "rating",
            "comment",
            "reply",
            "replied_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "reply", "replied_at", "created_at", "updated_at")


class ReviewReplySerializer(serializers.Serializer):
    reply = serializers.CharField(min_length=1, max_length=1000)
