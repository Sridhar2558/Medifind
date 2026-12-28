import csv

from django.db import connection
from django.http import HttpResponse, JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.core.models import ContentPage, ReportIncorrectData
from apps.core.permissions import IsSuperAdmin
from apps.core.serializers import ContentPageSerializer, ReportIncorrectDataSerializer


def health_check(request):
    """Lightweight liveness/readiness endpoint for Docker/Nginx/load balancers."""
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        db_ok = False
    status_code = 200 if db_ok else 503
    return JsonResponse({"status": "ok" if db_ok else "error", "database": db_ok}, status=status_code)


@extend_schema(tags=["CMS"])
class ContentPageListView(generics.ListAPIView):
    """Public CMS endpoint for FAQ, Terms & Conditions, Privacy Policy, and Help Articles."""

    serializer_class = ContentPageSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = ContentPage.objects.filter(is_published=True)
        page_type = self.request.query_params.get("type")
        if page_type:
            qs = qs.filter(page_type=page_type)
        return qs


@extend_schema(tags=["Reports"])
class ReportIncorrectDataCreateListView(generics.ListCreateAPIView):
    """Submit an incorrect price/stock report or list the current user's submitted reports."""

    serializer_class = ReportIncorrectDataSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.request.user.role == "admin":
            return ReportIncorrectData.objects.select_related("shop", "medicine")
        return ReportIncorrectData.objects.filter(user=self.request.user).select_related("shop", "medicine")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


@extend_schema(tags=["Admin"])
class AdminExportShopsCSVView(APIView):
    """Export all medical shops as CSV for Super Admin reporting."""

    permission_classes = [IsSuperAdmin]

    def get(self, request):
        from apps.shops.models import MedicalShop

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="medifind_shops.csv"'
        writer = csv.writer(response)
        writer.writerow(["ID", "Name", "License No", "City", "Pincode", "Status", "Rating", "Reviews", "Phone"])
        for shop in MedicalShop.objects.all().order_by("id"):
            writer.writerow(
                [
                    shop.id,
                    shop.name,
                    shop.license_no,
                    shop.city,
                    shop.pincode,
                    shop.status,
                    shop.rating_avg,
                    shop.review_count,
                    shop.phone,
                ]
            )
        return response
