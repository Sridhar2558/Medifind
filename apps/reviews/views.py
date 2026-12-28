from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsShopkeeper
from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.reviews.models import Review
from apps.reviews.serializers import ReviewReplySerializer, ReviewSerializer


@extend_schema(tags=["Reviews"])
class ReviewCreateListView(generics.ListCreateAPIView):
    """List reviews for a shop (?shop=<id>) or submit a new/updated review."""

    serializer_class = ReviewSerializer

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = Review.objects.filter(is_visible=True).select_related("user", "shop")
        shop_id = self.request.query_params.get("shop")
        if shop_id:
            qs = qs.filter(shop_id=shop_id)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop = serializer.validated_data["shop"]
        review, created = Review.objects.update_or_create(
            user=request.user,
            shop=shop,
            defaults={
                "rating": serializer.validated_data["rating"],
                "comment": serializer.validated_data.get("comment", ""),
            },
        )
        notify_user(
            shop.owner,
            title=f"New {review.rating}★ review for {shop.name}",
            body=review.comment[:160] or "A customer rated your shop.",
            notification_type=Notification.NotificationType.REVIEW,
            data={"shop_id": shop.id, "review_id": review.id},
        )
        return Response(
            ReviewSerializer(review).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema(tags=["Reviews"])
class ShopReviewListView(generics.ListAPIView):
    """Shopkeeper view of reviews received on their shop(s)."""

    serializer_class = ReviewSerializer
    permission_classes = [IsShopkeeper]

    def get_queryset(self):
        if self.request.user.role == "admin":
            return Review.objects.select_related("user", "shop")
        return Review.objects.filter(shop__owner=self.request.user).select_related("user", "shop")


@extend_schema(tags=["Reviews"])
class ShopReviewReplyView(APIView):
    """Shopkeeper reply to a customer review."""

    permission_classes = [IsShopkeeper]

    @extend_schema(request=ReviewReplySerializer)
    def post(self, request, pk):
        review = Review.objects.select_related("shop", "user").filter(pk=pk).first()
        if not review:
            return Response({"detail": "Review not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.role != "admin" and review.shop.owner_id != request.user.id:
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ReviewReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review.reply = serializer.validated_data["reply"]
        review.replied_by = request.user
        review.replied_at = timezone.now()
        review.save(update_fields=["reply", "replied_by", "replied_at", "updated_at"])
        notify_user(
            review.user,
            title=f"{review.shop.name} replied to your review",
            body=review.reply[:160],
            notification_type=Notification.NotificationType.REVIEW,
            data={"shop_id": review.shop_id, "review_id": review.id},
        )
        return Response(ReviewSerializer(review).data)
