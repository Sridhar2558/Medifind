from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import SearchLog
from apps.analytics.serializers import SearchLogSerializer
from apps.analytics.services import get_demand_insights, get_platform_kpis, get_shop_analytics
from apps.core.permissions import IsShopkeeper, IsSuperAdmin
from apps.subscriptions.decorators import require_plan_feature


@extend_schema(tags=["Analytics"])
class UserSearchHistoryView(generics.ListAPIView):
    """Retrieve the authenticated user's recent medicine searches."""

    serializer_class = SearchLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return SearchLog.objects.filter(user=self.request.user)[:50]


@extend_schema(tags=["Analytics"])
class ShopAnalyticsView(APIView):
    """
    Shopkeeper analytics dashboard (views, direction/call clicks, stocked medicine searches).
    Requires 'analytics' feature (Standard / Premium / Enterprise plan).
    """

    permission_classes = [IsShopkeeper]

    def get_current_shop(self):
        shop_id = self.request.query_params.get("shop_id")
        return (
            self.request.user.owned_shops.filter(pk=shop_id).first()
            if shop_id
            else self.request.user.owned_shops.first()
        )

    @require_plan_feature("analytics")
    def get(self, request):
        shop = self.get_current_shop()
        if not shop:
            return Response({"detail": "No shop found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            days = max(1, min(365, int(request.query_params.get("days", 30))))
        except ValueError:
            days = 30
        data = get_shop_analytics(shop, days=days)
        sub = shop.active_subscription
        if sub and sub.has_feature("demand_insights"):
            data["demand_insights"] = get_demand_insights(shop, days=days)
        else:
            data["demand_insights"] = None
            data["demand_insights_locked"] = True
        return Response(data)


@extend_schema(tags=["Admin"])
class AdminDashboardKPIView(APIView):
    """Super Admin platform KPIs (users, shops, searches, subscription revenue)."""

    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response(get_platform_kpis())
