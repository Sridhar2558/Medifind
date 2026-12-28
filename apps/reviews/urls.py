from django.urls import path

from apps.reviews.views import (
    ReviewCreateListView,
    ShopReviewListView,
    ShopReviewReplyView,
)

urlpatterns = [
    path("reviews/", ReviewCreateListView.as_view(), name="reviews-list-create"),
    path("shop/reviews/", ShopReviewListView.as_view(), name="shop-reviews"),
    path("shop/reviews/<int:pk>/reply/", ShopReviewReplyView.as_view(), name="shop-review-reply"),
]
