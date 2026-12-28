from django.urls import path

from apps.subscriptions.views import (
    ShopCurrentSubscriptionView,
    ShopSubscriptionUpgradeView,
    SubscriptionPlanListView,
)

urlpatterns = [
    path("subscriptions/plans/", SubscriptionPlanListView.as_view(), name="subscription-plans"),
    path("shop/subscription/", ShopCurrentSubscriptionView.as_view(), name="shop-subscription"),
    path("shop/subscription/upgrade/", ShopSubscriptionUpgradeView.as_view(), name="shop-subscription-upgrade"),
]
