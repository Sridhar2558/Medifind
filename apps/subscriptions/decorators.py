"""Subscription feature-gating decorator & DRF permission helpers."""
from functools import wraps

from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response


def _resolve_shop(view, request):
    user = request.user
    if not user or not user.is_authenticated:
        return None
    if hasattr(view, "get_current_shop"):
        shop = view.get_current_shop()
        if shop is not None:
            return shop
    shop_id = request.query_params.get("shop_id") or request.data.get("shop_id")
    if shop_id:
        shop = user.owned_shops.filter(pk=shop_id).first()
        if shop:
            return shop
    shop = user.owned_shops.first()
    if shop:
        return shop
    membership = user.shop_memberships.filter(is_active=True).select_related("shop").first()
    return membership.shop if membership else None


def require_plan_feature(feature_key: str):
    """
    Decorator for DRF view methods enforcing that the shopkeeper's active
    subscription plan includes `feature_key`.

    Example:
        class ShopAnalyticsView(APIView):
            @require_plan_feature("analytics")
            def get(self, request):
                ...
    """

    def decorator(view_method):
        @wraps(view_method)
        def wrapper(self, request, *args, **kwargs):
            user = request.user
            if user.is_authenticated and (user.role == "admin" or user.is_superuser):
                return view_method(self, request, *args, **kwargs)
            shop = _resolve_shop(self, request)
            if not shop:
                return Response(
                    {"detail": "No medical shop associated with this account."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            sub = shop.active_subscription
            if not sub or not sub.is_effective:
                return Response(
                    {
                        "detail": "Your shop does not have an active subscription. Please subscribe to continue.",
                        "required_feature": feature_key,
                        "upgrade_required": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not sub.has_feature(feature_key):
                return Response(
                    {
                        "detail": (
                            f"Your current plan ('{sub.plan.name}') does not include "
                            f"the '{feature_key}' feature. Please upgrade your subscription."
                        ),
                        "current_plan": sub.plan.slug,
                        "required_feature": feature_key,
                        "upgrade_required": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            return view_method(self, request, *args, **kwargs)

        return wrapper

    return decorator


class HasPlanFeature(BasePermission):
    """DRF permission class counterpart to @require_plan_feature."""

    required_feature: str = ""
    message = "Your current subscription plan does not include this feature."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == "admin" or user.is_superuser:
            return True
        feature = getattr(view, "required_plan_feature", self.required_feature)
        if not feature:
            return True
        shop = _resolve_shop(view, request)
        if not shop:
            return False
        sub = shop.active_subscription
        return bool(sub and sub.is_effective and sub.has_feature(feature))
