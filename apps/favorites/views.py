from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.favorites.models import FavoriteMedicine, FavoriteShop
from apps.favorites.serializers import FavoriteMedicineSerializer, FavoriteShopSerializer


@extend_schema(tags=["Favorites"])
class FavoriteShopListCreateView(generics.ListCreateAPIView):
    """List or add saved/favorite medical shops."""

    serializer_class = FavoriteShopSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return FavoriteShop.objects.filter(user=self.request.user).select_related("shop")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fav, created = FavoriteShop.objects.get_or_create(
            user=request.user, shop=serializer.validated_data["shop"]
        )
        return Response(
            FavoriteShopSerializer(fav, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema(tags=["Favorites"])
class FavoriteShopDeleteView(generics.DestroyAPIView):
    """Remove a medical shop from favorites by shop ID."""

    permission_classes = [IsAuthenticated]
    lookup_field = "shop_id"

    def get_queryset(self):
        return FavoriteShop.objects.filter(user=self.request.user)


@extend_schema(tags=["Favorites"])
class FavoriteMedicineListCreateView(generics.ListCreateAPIView):
    """List or add wishlisted medicines (triggers price-drop alerts)."""

    serializer_class = FavoriteMedicineSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return FavoriteMedicine.objects.filter(user=self.request.user).select_related("medicine__category")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fav, created = FavoriteMedicine.objects.get_or_create(
            user=request.user, medicine=serializer.validated_data["medicine"]
        )
        return Response(
            FavoriteMedicineSerializer(fav, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema(tags=["Favorites"])
class FavoriteMedicineDeleteView(generics.DestroyAPIView):
    """Remove a medicine from wishlist by medicine ID."""

    permission_classes = [IsAuthenticated]
    lookup_field = "medicine_id"

    def get_queryset(self):
        return FavoriteMedicine.objects.filter(user=self.request.user)
