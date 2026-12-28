from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.throttles import SearchRateThrottle
from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.medicines.serializers import MedicineMasterSerializer, TherapeuticCategorySerializer
from apps.medicines.services import (
    compare_medicine_prices,
    match_medicines_queryset,
    search_medicines_nearby,
)


def _parse_float(val):
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


@extend_schema(tags=["Medicines"])
class CategoryListView(generics.ListAPIView):
    """List active therapeutic medicine categories."""

    serializer_class = TherapeuticCategorySerializer
    permission_classes = [AllowAny]
    queryset = TherapeuticCategory.objects.filter(is_active=True)


@extend_schema(
    tags=["Medicines"],
    parameters=[
        OpenApiParameter("q", str, required=False, description="Search by name, brand, generic name, or composition"),
        OpenApiParameter("lat", float, required=False, description="User latitude"),
        OpenApiParameter("lng", float, required=False, description="User longitude"),
        OpenApiParameter("radius", float, required=False, description="Radius in km (1–20, default 5)"),
        OpenApiParameter(
            "sort",
            str,
            required=False,
            enum=["distance", "price", "discount", "rating"],
            description="Sort order",
        ),
        OpenApiParameter("pincode", str, required=False),
        OpenApiParameter("city", str, required=False),
    ],
)
class MedicineSearchView(APIView):
    """
    Search medicines and return nearby approved shops that have them in stock.
    Logs searches for shopkeeper demand insights and caches popular queries.
    """

    permission_classes = [AllowAny]
    throttle_classes = [SearchRateThrottle]

    def get(self, request):
        q = request.query_params.get("q", "")
        lat = _parse_float(request.query_params.get("lat"))
        lng = _parse_float(request.query_params.get("lng"))
        radius = _parse_float(request.query_params.get("radius"))
        sort_by = request.query_params.get("sort", "distance")
        pincode = request.query_params.get("pincode")
        city = request.query_params.get("city")

        payload = search_medicines_nearby(
            query=q,
            lat=lat,
            lng=lng,
            radius_km=radius,
            sort_by=sort_by,
            pincode=pincode,
            city=city,
            user=request.user,
            request=request,
        )
        return Response(payload)


@extend_schema(tags=["Medicines"])
class MedicineSuggestionsView(APIView):
    """Autocomplete suggestions for medicine search bar."""

    permission_classes = [AllowAny]

    def get(self, request):
        q = request.query_params.get("q", "").strip()
        if len(q) < 2:
            return Response({"suggestions": []})
        qs = match_medicines_queryset(q).values("id", "name", "brand", "generic_name", "strength")[:10]
        return Response({"suggestions": list(qs)})


@extend_schema(tags=["Medicines"])
class MedicineDetailView(generics.RetrieveAPIView):
    """Detailed information about a medicine (composition, description, Rx flag, images)."""

    serializer_class = MedicineMasterSerializer
    permission_classes = [AllowAny]
    queryset = MedicineMaster.objects.filter(is_active=True).select_related("category").prefetch_related("images")


@extend_schema(
    tags=["Medicines"],
    parameters=[
        OpenApiParameter("lat", float, required=False),
        OpenApiParameter("lng", float, required=False),
        OpenApiParameter("radius", float, required=False, description="Radius in km (1–20)"),
    ],
)
class MedicineCompareView(APIView):
    """Side-by-side price comparison of a medicine across nearby approved medical shops."""

    permission_classes = [AllowAny]

    def get(self, request, pk):
        medicine = MedicineMaster.objects.filter(pk=pk, is_active=True).first()
        if not medicine:
            return Response({"detail": "Medicine not found."}, status=status.HTTP_404_NOT_FOUND)
        lat = _parse_float(request.query_params.get("lat"))
        lng = _parse_float(request.query_params.get("lng"))
        radius = _parse_float(request.query_params.get("radius"))
        data = compare_medicine_prices(medicine, lat=lat, lng=lng, radius_km=radius, request=request)
        return Response(data)
