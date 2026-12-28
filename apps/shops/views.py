from django.core.cache import cache
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import ShopViewLog
from apps.core.audit import log_audit
from apps.core.geo import attach_distances, clamp_radius_km, filter_and_annotate_distance
from apps.core.permissions import IsShopkeeper, IsSuperAdmin
from apps.core.throttles import TrackEventThrottle
from apps.notifications.models import Notification
from apps.notifications.services import notify_new_shop_offer, notify_price_drop, notify_user
from apps.shops.models import MedicalShop, ShopInventory, ShopOffer
from apps.shops.serializers import (
    AdminShopActionSerializer,
    MedicalShopDetailSerializer,
    MedicalShopSummarySerializer,
    ShopInventorySerializer,
    ShopOfferSerializer,
    ShopRegisterSerializer,
    ShopToggleOpenSerializer,
    ShopTrackEventSerializer,
)
from apps.shops.services import bulk_import_inventory
from apps.subscriptions.decorators import require_plan_feature
from apps.subscriptions.services import (
    assign_free_trial,
    check_banner_quota,
    check_product_quota,
)


def _get_shopkeeper_shop(user, shop_id=None):
    if user.role == "admin":
        return MedicalShop.objects.filter(pk=shop_id).first() if shop_id else MedicalShop.objects.first()
    if shop_id:
        shop = user.owned_shops.filter(pk=shop_id).first()
        if shop:
            return shop
        membership = user.shop_memberships.filter(shop_id=shop_id, is_active=True).select_related("shop").first()
        return membership.shop if membership else None
    shop = user.owned_shops.first()
    if shop:
        return shop
    membership = user.shop_memberships.filter(is_active=True).select_related("shop").first()
    return membership.shop if membership else None


@extend_schema(
    tags=["Shops"],
    parameters=[
        OpenApiParameter("lat", float, required=False, description="User latitude"),
        OpenApiParameter("lng", float, required=False, description="User longitude"),
        OpenApiParameter("radius", float, required=False, description="Search radius in km (1-20)"),
        OpenApiParameter("pincode", str, required=False, description="Filter by pincode"),
        OpenApiParameter("city", str, required=False, description="Filter by city"),
    ],
)
class NearbyShopsView(generics.ListAPIView):
    """Discover approved medical shops near the user's location or pincode/city."""

    serializer_class = MedicalShopSummarySerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED).prefetch_related(
            "images", "subscriptions__plan"
        )
        pincode = self.request.query_params.get("pincode")
        city = self.request.query_params.get("city")
        if pincode:
            qs = qs.filter(pincode=pincode.strip())
        if city:
            qs = qs.filter(city__iexact=city.strip())

        lat = self.request.query_params.get("lat")
        lng = self.request.query_params.get("lng")
        if lat and lng:
            radius = clamp_radius_km(self.request.query_params.get("radius"))
            qs = filter_and_annotate_distance(qs, float(lat), float(lng), radius)
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        lat = request.query_params.get("lat")
        lng = request.query_params.get("lng")
        items = list(qs)
        if lat and lng:
            attach_distances(items, float(lat), float(lng))
            items.sort(
                key=lambda s: (
                    -(s.active_subscription.plan.search_priority_boost if s.active_subscription else 0),
                    getattr(s, "distance_km", 9999),
                )
            )
        page = self.paginate_queryset(items)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(items, many=True)
        return Response(serializer.data)


@extend_schema(tags=["Shops"])
class ShopDetailView(generics.RetrieveAPIView):
    """Retrieve public details of an approved medical shop including inventory, offers & timings."""

    serializer_class = MedicalShopDetailSerializer
    permission_classes = [AllowAny]
    queryset = MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED).prefetch_related(
        "images", "offers", "subscriptions__plan"
    )


@extend_schema(tags=["Shops"])
class ShopTrackEventView(APIView):
    """Log profile view, Get Directions click, call click, or WhatsApp click."""

    permission_classes = [AllowAny]
    throttle_classes = [TrackEventThrottle]

    @extend_schema(request=ShopTrackEventSerializer)
    def post(self, request, pk):
        shop = MedicalShop.objects.filter(pk=pk, status=MedicalShop.Status.APPROVED).first()
        if not shop:
            return Response({"detail": "Shop not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ShopTrackEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ShopViewLog.objects.create(
            user=request.user if request.user.is_authenticated else None,
            shop=shop,
            action_type=serializer.validated_data["action_type"],
            source=serializer.validated_data.get("source", "app"),
        )
        return Response({"tracked": True, "action_type": serializer.validated_data["action_type"]})


@extend_schema(tags=["Shops"])
class ShopRegisterView(APIView):
    """Register a new medical shop (enters Pending status for Super Admin verification)."""

    permission_classes = [IsShopkeeper]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=ShopRegisterSerializer, responses={201: MedicalShopDetailSerializer})
    def post(self, request):
        serializer = ShopRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop = serializer.save(owner=request.user, status=MedicalShop.Status.PENDING)
        log_audit(request.user, "shop.registered", target=shop, request=request)
        return Response(
            MedicalShopDetailSerializer(shop, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["Shops"])
class ShopToggleOpenView(APIView):
    """Manually override open/closed status of the shopkeeper's shop."""

    permission_classes = [IsShopkeeper]

    @extend_schema(request=ShopToggleOpenSerializer)
    def patch(self, request):
        serializer = ShopToggleOpenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop = _get_shopkeeper_shop(request.user, serializer.validated_data.get("shop_id"))
        if not shop:
            return Response({"detail": "No shop found for this account."}, status=status.HTTP_404_NOT_FOUND)
        shop.is_manually_closed = serializer.validated_data["is_manually_closed"]
        shop.save(update_fields=["is_manually_closed", "updated_at"])
        return Response(
            {
                "shop_id": shop.id,
                "is_manually_closed": shop.is_manually_closed,
                "is_open": shop.is_open_now(),
            }
        )


@extend_schema(tags=["Inventory"])
class ShopInventoryViewSet(viewsets.ModelViewSet):
    """Shopkeeper CRUD for their medicine inventory (enforces plan product limits)."""

    serializer_class = ShopInventorySerializer
    permission_classes = [IsShopkeeper]

    def get_current_shop(self):
        return _get_shopkeeper_shop(
            self.request.user,
            self.request.query_params.get("shop_id") or self.request.data.get("shop_id"),
        )

    def get_queryset(self):
        shop = self.get_current_shop()
        if not shop:
            return ShopInventory.objects.none()
        return ShopInventory.objects.filter(shop=shop).select_related("medicine", "shop")

    def create(self, request, *args, **kwargs):
        shop = self.get_current_shop()
        if not shop:
            return Response({"detail": "Register a shop first."}, status=status.HTTP_400_BAD_REQUEST)
        can_add, current, limit = check_product_quota(shop)
        if not can_add:
            return Response(
                {
                    "detail": (
                        f"Your subscription allows up to {limit} products "
                        f"(currently {current}). Upgrade your plan to add more."
                    ),
                    "upgrade_required": True,
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(shop=shop)
        cache.clear()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        old_price = serializer.instance.price
        instance = serializer.save()
        if instance.price < old_price:
            notify_price_drop(instance, old_price=old_price, new_price=instance.price)
        cache.clear()


@extend_schema(tags=["Inventory"])
class ShopInventoryBulkImportView(APIView):
    """Bulk import shop inventory via CSV or Excel (.xlsx). Requires Premium/Enterprise plan."""

    permission_classes = [IsShopkeeper]
    parser_classes = [MultiPartParser, FormParser]

    def get_current_shop(self):
        return _get_shopkeeper_shop(self.request.user, self.request.data.get("shop_id"))

    @require_plan_feature("bulk_import")
    def post(self, request):
        shop = self.get_current_shop()
        if not shop:
            return Response({"detail": "No shop found."}, status=status.HTTP_404_NOT_FOUND)
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"detail": "Upload a CSV or .xlsx file under 'file'."}, status=status.HTTP_400_BAD_REQUEST)
        summary = bulk_import_inventory(shop, file_obj)
        cache.clear()
        log_audit(request.user, "inventory.bulk_import", target=shop, metadata=summary, request=request)
        return Response(summary)


@extend_schema(tags=["Offers"])
class ShopOfferViewSet(viewsets.ModelViewSet):
    """Shopkeeper CRUD for shop-level promotional offers."""

    serializer_class = ShopOfferSerializer
    permission_classes = [IsShopkeeper]

    def get_current_shop(self):
        return _get_shopkeeper_shop(
            self.request.user,
            self.request.query_params.get("shop_id") or self.request.data.get("shop_id"),
        )

    def get_queryset(self):
        shop = self.get_current_shop()
        if not shop:
            return ShopOffer.objects.none()
        return ShopOffer.objects.filter(shop=shop)

    def create(self, request, *args, **kwargs):
        shop = self.get_current_shop()
        if not shop:
            return Response({"detail": "Register a shop first."}, status=status.HTTP_400_BAD_REQUEST)
        if request.data.get("is_banner"):
            can_add, current, limit = check_banner_quota(shop)
            if not can_add:
                return Response(
                    {
                        "detail": (
                            f"Your plan allows {limit} offer banner(s) (currently {current}). "
                            "Upgrade to add more banners."
                        ),
                        "upgrade_required": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        offer = serializer.save(shop=shop)
        if offer.is_active:
            notify_new_shop_offer(offer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# --- Admin Approval Workflow ---

class _BaseAdminShopActionView(APIView):
    permission_classes = [IsSuperAdmin]
    target_status: str = ""
    action_name: str = ""

    @extend_schema(request=AdminShopActionSerializer)
    def post(self, request, pk):
        shop = MedicalShop.objects.select_related("owner").filter(pk=pk).first()
        if not shop:
            return Response({"detail": "Shop not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = AdminShopActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get("reason", "")

        shop.status = self.target_status
        if self.target_status == MedicalShop.Status.APPROVED:
            shop.verified_by = request.user
            shop.verified_at = timezone.now()
            shop.rejection_reason = ""
            shop.save(update_fields=["status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
            assign_free_trial(shop)
            notif_title = f"Shop Approved: {shop.name}"
            notif_body = "Your medical shop is now live on MediFind with a 14-day Free Trial!"
        else:
            shop.rejection_reason = reason
            shop.save(update_fields=["status", "rejection_reason", "updated_at"])
            notif_title = f"Shop {self.target_status.title()}: {shop.name}"
            notif_body = reason or f"Your shop status was updated to {self.target_status}."

        notify_user(
            shop.owner,
            title=notif_title,
            body=notif_body,
            notification_type=Notification.NotificationType.SHOP_STATUS,
            data={"shop_id": shop.id, "status": shop.status},
        )
        log_audit(request.user, f"shop.{self.action_name}", target=shop, description=reason, request=request)
        return Response(MedicalShopSummarySerializer(shop, context={"request": request}).data)


@extend_schema(tags=["Admin"])
class AdminApproveShopView(_BaseAdminShopActionView):
    """Approve a medical shop license and auto-provision 14-day Free Trial."""
    target_status = MedicalShop.Status.APPROVED
    action_name = "approved"


@extend_schema(tags=["Admin"])
class AdminRejectShopView(_BaseAdminShopActionView):
    """Reject a medical shop registration with reason."""
    target_status = MedicalShop.Status.REJECTED
    action_name = "rejected"


@extend_schema(tags=["Admin"])
class AdminSuspendShopView(_BaseAdminShopActionView):
    """Suspend an active medical shop."""
    target_status = MedicalShop.Status.SUSPENDED
    action_name = "suspended"
