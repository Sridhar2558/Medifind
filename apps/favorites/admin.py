from django.contrib import admin
from apps.favorites.models import FavoriteMedicine, FavoriteShop


@admin.register(FavoriteShop)
class FavoriteShopAdmin(admin.ModelAdmin):
    list_display = ("user", "shop", "created_at")
    raw_id_fields = ("user", "shop")


@admin.register(FavoriteMedicine)
class FavoriteMedicineAdmin(admin.ModelAdmin):
    list_display = ("user", "medicine", "created_at")
    raw_id_fields = ("user", "medicine")
