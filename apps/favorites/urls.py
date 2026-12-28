from django.urls import path

from apps.favorites.views import (
    FavoriteMedicineDeleteView,
    FavoriteMedicineListCreateView,
    FavoriteShopDeleteView,
    FavoriteShopListCreateView,
)

urlpatterns = [
    path("favorites/shops/", FavoriteShopListCreateView.as_view(), name="favorites-shops"),
    path("favorites/shops/<int:shop_id>/", FavoriteShopDeleteView.as_view(), name="favorites-shops-delete"),
    path("favorites/medicines/", FavoriteMedicineListCreateView.as_view(), name="favorites-medicines"),
    path("favorites/medicines/<int:medicine_id>/", FavoriteMedicineDeleteView.as_view(), name="favorites-medicines-delete"),
]
