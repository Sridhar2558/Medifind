from rest_framework.permissions import BasePermission


class IsSuperAdmin(BasePermission):
    """Allow access only to platform Super Admins."""

    message = "Super Admin privileges are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role == "admin" or user.is_superuser)
        )


class IsShopkeeper(BasePermission):
    """Allow access to shopkeepers (and super admins)."""

    message = "Medical Shopkeeper account is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.role in ("shopkeeper", "admin")
        )


class IsCustomer(BasePermission):
    """Allow access to customer role users."""

    message = "Customer account is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.role == "user"
        )


class IsOwner(BasePermission):
    """Object-level permission checking obj.user or obj.owner against request.user."""

    message = "You do not have permission to access this resource."

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == "admin" or user.is_superuser:
            return True
        if hasattr(obj, "owner_id"):
            return obj.owner_id == user.id
        if hasattr(obj, "user_id"):
            return obj.user_id == user.id
        return obj == user


class IsShopOwnerOrStaff(BasePermission):
    """Allow shop owner, active shop staff, or Super Admin."""

    message = "You do not have access to manage this medical shop."

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == "admin" or user.is_superuser:
            return True
        shop = obj if hasattr(obj, "owner_id") and hasattr(obj, "license_no") else getattr(obj, "shop", None)
        if not shop:
            return False
        if shop.owner_id == user.id:
            return True
        return shop.staff_members.filter(user=user, is_active=True).exists()


class IsSubscribed(BasePermission):
    """Require the shopkeeper's shop to hold an effective subscription (trial/active/grace)."""

    message = "An active subscription plan is required for this action."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == "admin" or user.is_superuser:
            return True
        shop = getattr(view, "get_current_shop", lambda: None)()
        if shop is None:
            shop = user.owned_shops.first()
        if shop is None:
            return False
        sub = shop.active_subscription
        return bool(sub and sub.is_effective)
