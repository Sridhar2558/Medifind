from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_audit
from apps.core.permissions import IsShopkeeper
from apps.payments.services import initiate_subscription_payment
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.serializers import (
    ShopSubscriptionSerializer,
    SubscriptionPlanSerializer,
    SubscriptionUpgradeSerializer,
)


@extend_schema(tags=["Subscriptions"])
class SubscriptionPlanListView(generics.ListAPIView):
    """Public list of available shopkeeper subscription plans."""

    serializer_class = SubscriptionPlanSerializer
    permission_classes = [AllowAny]
    queryset = SubscriptionPlan.objects.filter(is_active=True)


@extend_schema(tags=["Subscriptions"])
class ShopCurrentSubscriptionView(APIView):
    """View the authenticated shopkeeper's current subscription & usage quotas."""

    permission_classes = [IsShopkeeper]

    def get(self, request):
        shop_id = request.query_params.get("shop_id")
        shop = (
            request.user.owned_shops.filter(pk=shop_id).first()
            if shop_id
            else request.user.owned_shops.first()
        )
        if not shop:
            return Response({"detail": "No shop registered yet."}, status=status.HTTP_404_NOT_FOUND)
        sub = shop.active_subscription or shop.subscriptions.order_by("-end_date").first()
        return Response(
            {
                "shop_id": shop.id,
                "shop_name": shop.name,
                "subscription": ShopSubscriptionSerializer(sub).data if sub else None,
                "usage": {
                    "products": shop.inventory_items.count(),
                    "hidden_by_plan": shop.inventory_items.filter(is_hidden_by_plan=True).count(),
                    "staff": shop.staff_members.filter(is_active=True).count(),
                    "offer_banners": shop.offers.filter(is_banner=True, is_active=True).count(),
                },
            }
        )


@extend_schema(tags=["Subscriptions"])
class ShopSubscriptionUpgradeView(APIView):
    """
    Initiate online payment for upgrading/renewing a shopkeeper's subscription plan.
    (Note: payments in MediFind apply ONLY to subscriptions — never to medicines.)
    """

    permission_classes = [IsShopkeeper]

    @extend_schema(request=SubscriptionUpgradeSerializer)
    def post(self, request):
        serializer = SubscriptionUpgradeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan_slug = serializer.validated_data["plan_slug"]
        gateway = serializer.validated_data["gateway"]
        shop_id = serializer.validated_data.get("shop_id")

        shop = (
            request.user.owned_shops.filter(pk=shop_id).first()
            if shop_id
            else request.user.owned_shops.first()
        )
        if not shop:
            return Response({"detail": "No shop registered yet."}, status=status.HTTP_404_NOT_FOUND)

        plan = SubscriptionPlan.objects.filter(slug=plan_slug, is_active=True).first()
        if not plan:
            return Response({"detail": "Subscription plan not found."}, status=status.HTTP_404_NOT_FOUND)
        if plan.price <= 0:
            return Response(
                {"detail": "Free trial cannot be purchased. Choose a paid plan."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment_data = initiate_subscription_payment(shop=shop, plan=plan, gateway=gateway)
        log_audit(
            request.user,
            "subscription.upgrade_initiated",
            target=shop,
            metadata={"plan": plan.slug, "gateway": gateway, "txn_id": payment_data["txn_id"]},
            request=request,
        )
        return Response(payment_data, status=status.HTTP_201_CREATED)
