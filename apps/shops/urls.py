from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.shops.views import (
    AdminApproveShopView,
    AdminRejectShopView,
    AdminSuspendShopView,
    NearbyShopsView,
    ShopDetailView,
    ShopInventoryBulkImportView,
    ShopInventoryViewSet,
    ShopOfferViewSet,
    ShopRegisterView,
    ShopToggleOpenView,
    ShopTrackEventView,
)

router = DefaultRouter()
router.register("shop/inventory", ShopInventoryViewSet, basename="shop-inventory")
router.register("shop/offers", ShopOfferViewSet, basename="shop-offers")

urlpatterns = [
    path("shops/nearby/", NearbyShopsView.as_view(), name="shops-nearby"),
    path("shops/<int:pk>/", ShopDetailView.as_view(), name="shops-detail"),
    path("shops/<int:pk>/track/", ShopTrackEventView.as_view(), name="shops-track"),
    path("shop/register/", ShopRegisterView.as_view(), name="shop-register"),
    path("shop/toggle-open/", ShopToggleOpenView.as_view(), name="shop-toggle-open"),
    path("shop/inventory/bulk-import/", ShopInventoryBulkImportView.as_view(), name="shop-inventory-bulk-import"),
    path("admin/shops/<int:pk>/approve/", AdminApproveShopView.as_view(), name="admin-shop-approve"),
    path("admin/shops/<int:pk>/reject/", AdminRejectShopView.as_view(), name="admin-shop-reject"),
    path("admin/shops/<int:pk>/suspend/", AdminSuspendShopView.as_view(), name="admin-shop-suspend"),
    path("", include(router.urls)),
]
