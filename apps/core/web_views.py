"""Server-rendered Django web template views for MediFind."""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.models import User
from apps.analytics.services import get_shop_analytics
from apps.core.audit import log_audit
from apps.medicines.models import MedicineMaster
from apps.medicines.services import compare_medicine_prices, search_medicines_nearby, shopkeeper_bulk_import_medicines, shopkeeper_create_medicine
from apps.notifications.services import notify_user
from apps.shops.models import MedicalShop, WEEKDAY_NAMES
from apps.subscriptions.models import SubscriptionPlan

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages

from apps.shops.models import MedicalShop
from apps.shops.serializers import ShopRegisterSerializer

def _parse_float(value, default):
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default
    
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from django.http import FileResponse, HttpResponse

from apps.analytics.services import get_platform_kpis
from apps.core.models import ReportIncorrectData
from apps.notifications.models import Notification
from apps.notifications.tasks import broadcast_notification_task
from apps.payments.models import PaymentTransaction
from apps.subscriptions.services import activate_subscription, assign_free_trial, check_product_quota
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.analytics.services import get_platform_kpis
from apps.core.models import ReportIncorrectData
from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.notifications.tasks import broadcast_notification_task
from apps.payments.models import PaymentTransaction
from apps.subscriptions.services import assign_free_trial

from django.db.models import Count, Q, Sum
from apps.accounts.models import OTPVerification, User
from apps.core.models import AuditLog, ContentPage, ReportIncorrectData
from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.reviews.models import Review
from apps.shops.models import MedicalShop, ShopInventory, ShopOffer
from apps.subscriptions.models import ShopSubscription, SubscriptionPlan

from django.http import JsonResponse
from django.core.paginator import Paginator
from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.medicines.serializers import MedicineMasterSerializer, TherapeuticCategorySerializer
from apps.medicines.services import (
    compare_medicine_prices,
    match_medicines_queryset,
    search_medicines_nearby,
)
from apps.shops.models import ShopInventory
from django.http import JsonResponse
from apps.core.geo import clamp_radius_km, haversine_km
from django.http import JsonResponse
from apps.core.geo import clamp_radius_km, haversine_km
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from django.http import HttpResponse

def _build_medicine_cards(request, lat, lng, radius_km):
    """
    Build carousel cards.
    STRICT: if lat/lng are provided, ONLY shops within radius_km are returned.
    If lat/lng are None, return an EMPTY list (never show other-city shops).
    """
    from apps.medicines.models import MedicineMaster
    from apps.shops.models import ShopInventory

    # No location yet -> return nothing (JS will call nearby-cards once it has GPS)
    if lat is None or lng is None:
        return []

    meds = (
        MedicineMaster.objects.filter(is_active=True, images__isnull=False)
        .prefetch_related("images")
        .select_related("category")
        .distinct()
        .order_by("-created_at")[:60]
    )
    if not meds:
        return []

    med_ids = [m.id for m in meds]
    inv_rows = (
        ShopInventory.objects.filter(
            medicine_id__in=med_ids,
            is_available=True,
            is_hidden_by_plan=False,
            shop__status=MedicalShop.Status.APPROVED,
        )
        .exclude(stock_status=ShopInventory.StockStatus.OUT_OF_STOCK)
        .select_related("shop")
        .order_by("price")
    )

    inv_by_med = {}
    for inv in inv_rows:
        shop = inv.shop
        if shop.lat is None or shop.lng is None:
            continue
        dist = haversine_km(lat, lng, shop.lat, shop.lng)
        if dist > radius_km:
            continue
        inv.distance_km = round(dist, 2)
        inv_by_med.setdefault(inv.medicine_id, inv)

    cards = []
    for med in meds:
        inv = inv_by_med.get(med.id)
        if inv is None:
            continue  # no nearby approved shop stocks this medicine
        img = med.images.first()
        unit = (med.pack_size or med.strength or med.dosage_form or "").strip()
        cards.append({
            "medicine": med,
            "image_url": img.image.url if img else (med.image.url if med.image else None),
            "price": inv.price,
            "mrp": inv.mrp,
            "discount_pct": inv.discount_pct,
            "shop": inv.shop,
            "shop_id": inv.shop.id,
            "shop_name": inv.shop.name,
            "distance_km": inv.distance_km,
            "unit": unit,
        })
        if len(cards) >= 20:
            break
    return cards


def home_view(request):
    featured_shops = (
        MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED)
        .prefetch_related("subscriptions__plan")
        .order_by("-rating_avg", "-review_count")[:6]
    )
    popular_terms = ["Dolo 650", "Paracetamol", "Augmentin 625", "Azithral 500", "Shelcal 500", "Telma 40"]

    # Only use a location if the user explicitly passed lat/lng in the query string,
    # OR (optionally) if a logged-in user has a saved last_lat/last_lng.
    lat = _parse_float(request.GET.get("lat"), None)
    lng = _parse_float(request.GET.get("lng"), None)
    if (lat is None or lng is None) and request.user.is_authenticated:
        lat = getattr(request.user, "last_lat", None)
        lng = getattr(request.user, "last_lng", None)

    radius_km = clamp_radius_km(request.GET.get("radius"))
    medicine_cards = _build_medicine_cards(request, lat, lng, radius_km)

    return render(request, "web/home.html", {
        "featured_shops": featured_shops,
        "popular_terms": popular_terms,
        "default_lat": lat if lat is not None else 12.9716,
        "default_lng": lng if lng is not None else 77.5946,
        "default_radius_km": radius_km,
        "medicine_cards": medicine_cards,
        "has_user_location": (lat is not None and lng is not None),
    })


def nearby_medicine_cards_view(request):
    """JSON endpoint: strictly location-filtered medicine cards for the home carousel."""
    lat = _parse_float(request.GET.get("lat"), None)
    lng = _parse_float(request.GET.get("lng"), None)
    if lat is None or lng is None:
        return JsonResponse({"cards": [], "count": 0, "radius_km": 0,
                             "error": "lat and lng are required"})

    radius_km = clamp_radius_km(request.GET.get("radius"))
    cards = _build_medicine_cards(request, lat, lng, radius_km)

    payload = []
    for c in cards:
        payload.append({
            "id": c["medicine"].id,
            "name": c["medicine"].name,
            "brand": c["medicine"].brand,
            "generic_name": c["medicine"].generic_name,
            "image_url": c["image_url"],
            "price": float(c["price"]) if c["price"] is not None else None,
            "mrp": float(c["mrp"]) if c["mrp"] is not None else None,
            "discount_pct": float(c["discount_pct"]) if c["discount_pct"] else 0,
            "shop_id": c["shop_id"],
            "shop_name": c["shop_name"],
            "distance_km": c["distance_km"],
            "unit": c["unit"],
        })
    return JsonResponse({"cards": payload, "count": len(payload), "radius_km": radius_km})

@login_required(login_url="/login/")
def search_view(request):
    query = request.GET.get("q", "").strip()
    lat = _parse_float(request.GET.get("lat"), 12.9716)
    lng = _parse_float(request.GET.get("lng"), 77.5946)
    radius_km = _parse_float(request.GET.get("radius"), 10.0)
    sort_by = request.GET.get("sort", "distance")
    city = request.GET.get("city", "").strip() or None

    payload = search_medicines_nearby(
        query=query,
        lat=lat,
        lng=lng,
        radius_km=radius_km,
        sort_by=sort_by,
        city=None,  # Keep city input flexible when GPS coords are provided
        user=request.user,
        request=request,
        log_search=bool(query),
    )
    return render(
        request,
        "web/search_results.html",
        {
            "query": query,
            "lat": lat,
            "lng": lng,
            "radius_km": payload["radius_km"],
            "sort_by": sort_by,
            "city": city or "",
            "result_count": payload["count"],
            "results": payload["results"],
        },
    )

@login_required(login_url="/login/")
def medicine_compare_view(request, pk):
    medicine = get_object_or_404(MedicineMaster, pk=pk, is_active=True)
    lat = _parse_float(request.GET.get("lat"), 12.9716)
    lng = _parse_float(request.GET.get("lng"), 77.5946)
    radius_km = _parse_float(request.GET.get("radius"), 10.0)
    comparison = compare_medicine_prices(medicine, lat=lat, lng=lng, radius_km=radius_km, request=request)
    return render(
        request,
        "web/medicine_compare.html",
        {"medicine": medicine, "comparison": comparison, "lat": lat, "lng": lng},
    )

@login_required(login_url="/login/")
def shop_detail_view(request, pk):
    shop = get_object_or_404(
        MedicalShop.objects.prefetch_related("subscriptions__plan"),
        pk=pk,
        status=MedicalShop.Status.APPROVED,
    )
    offers = shop.offers.filter(is_active=True)
    inventory = shop.inventory_items.filter(is_hidden_by_plan=False).select_related("medicine")[:100]
    reviews = shop.reviews.filter(is_visible=True).select_related("user")[:20]
    raw_timings = shop.weekly_timings or {}
    timings_rows = [(day, raw_timings.get(day, {"open": str(shop.opening_time)[:5], "close": str(shop.closing_time)[:5], "is_closed": False})) for day in WEEKDAY_NAMES]
    return render(
        request,
        "web/shop_detail.html",
        {
            "shop": shop,
            "offers": offers,
            "inventory": inventory,
            "reviews": reviews,
            "timings_rows": timings_rows,
        },
    )


def subscription_plans_view(request):
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by("sort_order", "price")
    return render(request, "web/subscription_plans.html", {"plans": plans})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("web-home")
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        user = authenticate(request, email=email, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.full_name or user.email}!")
            if user.role == User.Role.SHOPKEEPER:
                return redirect("web-shopkeeper-dashboard")
            return redirect("web-home")
        messages.error(request, "Invalid email or password.")
    return render(request, "web/auth_login.html")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("web-home")
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip() or None
        full_name = request.POST.get("full_name", "").strip()
        role = request.POST.get("role", User.Role.USER)
        if role not in (User.Role.USER, User.Role.SHOPKEEPER):
            role = User.Role.USER
        password = request.POST.get("password", "")
        city = request.POST.get("city", "").strip()
        pincode = request.POST.get("pincode", "").strip()

        if User.objects.filter(email=email).exists():
            messages.error(request, "An account with this email already exists.")
        elif phone and User.objects.filter(phone=phone).exists():
            messages.error(request, "An account with this phone number already exists.")
        elif len(password) < 8:
            messages.error(request, "Password must be at least 8 characters long.")
        else:
            user = User.objects.create_user(
                email=email,
                phone=phone,
                full_name=full_name,
                role=role,
                city=city,
                pincode=pincode,
                password=password,
            )
            login(request, user)
            messages.success(request, "Account created successfully!")
            if role == User.Role.SHOPKEEPER:
                return redirect("web-shopkeeper-dashboard")
            return redirect("web-home")
    return render(request, "web/auth_register.html")


def logout_view(request):
    if request.method == "POST":
        logout(request)
        messages.info(request, "You have been logged out.")
    return redirect("web-home")


@login_required(login_url="/login/")
def shopkeeper_dashboard_view(request):
    shop = request.user.owned_shops.prefetch_related("subscriptions__plan").first()
    context = {"shop": shop}
    if shop:
        context["analytics"] = get_shop_analytics(shop, days=30)
        context["subscription"] = shop.active_subscription
        context["inventory"] = shop.inventory_items.select_related("medicine").order_by("medicine__name")[:100]
        context["offers"] = shop.offers.filter(is_active=True)
        context["reviews"] = shop.reviews.select_related("user")[:10]
    return render(request, "web/shopkeeper_dashboard.html", context)


@login_required(login_url="/login/")
def shopkeeper_toggle_open_view(request):
    if request.method == "POST":
        shop = request.user.owned_shops.first()
        if shop:
            shop.is_manually_closed = not shop.is_manually_closed
            shop.save(update_fields=["is_manually_closed", "updated_at"])
            state = "closed manually" if shop.is_manually_closed else "re-opened"
            messages.success(request, f"{shop.name} has been {state}.")
    return redirect("web-shopkeeper-dashboard")

@login_required(login_url="/login/")
def shop_register_view(request):
    """
    Server-rendered medical shop registration for shopkeepers.
    Reuses the DRF ShopRegisterSerializer so validation (license doc
    extension/size, lat/lng bounds, etc.) is identical to the API.
    """
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        messages.error(request, "Only shopkeeper accounts can register a medical shop.")
        return redirect("web-home")

    if request.user.owned_shops.exists():
        return redirect("web-shopkeeper-dashboard")

    if request.method == "POST":
        # Merge POST + FILES into one mapping for DRF (no `files=` kwarg).
        payload = request.POST.copy()
        for key, file_obj in request.FILES.items():
            payload[key] = file_obj

        serializer = ShopRegisterSerializer(data=payload)
        if serializer.is_valid():
            shop = serializer.save(owner=request.user, status=MedicalShop.Status.PENDING)
            log_audit(request.user, "shop.registered", target=shop, request=request)
            messages.success(
                request,
                f"'{shop.name}' has been submitted for verification. "
                "You'll receive a 14-day Free Trial once a Super Admin approves your license.",
            )
            return redirect("web-shopkeeper-dashboard")

        for field, errs in serializer.errors.items():
            for err in errs:
                label = field.replace("_", " ").capitalize()
                messages.error(request, f"{label}: {err}")

    context = {
        "form_data": request.POST if request.method == "POST" else {},
        "default_lat": 12.9716,
        "default_lng": 77.5946,
    }
    return render(request, "web/shop_register.html", context)

def _is_super_admin(obj) -> bool:
    """
    Accept either a WSGIRequest or a User object.
    Returns True only if the resolved user is an active admin/superuser.
    """
    user = getattr(obj, "user", obj)
    return bool(
        user
        and getattr(user, "is_authenticated", False)
        and (getattr(user, "role", None) == "admin" or getattr(user, "is_superuser", False))
    )

@staff_member_required(login_url="/login/")
def admin_portal_view(request):
    """Super Admin web dashboard: KPIs, pending approvals, payments, reports."""
    if not _is_super_admin(request.user):
        messages.error(request, "Super Admin privileges are required.")
        return redirect("web-home")

    kpis = get_platform_kpis()

    pending_shops = (
        MedicalShop.objects.filter(status=MedicalShop.Status.PENDING)
        .select_related("owner")
        .order_by("-created_at")[:25]
    )
    recent_payments = (
        PaymentTransaction.objects.select_related("shop", "plan")
        .order_by("-created_at")[:15]
    )
    open_reports = (
        ReportIncorrectData.objects.filter(status=ReportIncorrectData.Status.OPEN)
        .select_related("shop", "medicine", "user")
        .order_by("-created_at")[:20]
    )

    return render(
        request,
        "web/admin_portal.html",
        {
            "kpis": kpis,
            "pending_shops": pending_shops,
            "recent_payments": recent_payments,
            "open_reports": open_reports,
        },
    )


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_shop_action_view(request, pk):
    """Approve / reject / suspend a shop from the web admin portal."""
    if not _is_super_admin(request.user):
        messages.error(request, "Super Admin privileges are required.")
        return redirect("web-home")

    shop = get_object_or_404(MedicalShop.objects.select_related("owner"), pk=pk)
    action = request.POST.get("action", "").strip().lower()
    reason = request.POST.get("reason", "").strip()

    if action == "approve":
        shop.status = MedicalShop.Status.APPROVED
        shop.verified_by = request.user
        shop.verified_at = timezone.now()
        shop.rejection_reason = ""
        shop.save(update_fields=["status", "verified_by", "verified_at", "rejection_reason", "updated_at"])
        assign_free_trial(shop)
        title = f"Shop Approved: {shop.name}"
        body = "Your medical shop is now live on MediFind with a 14-day Free Trial!"
        messages.success(request, f"Approved '{shop.name}' and started its free trial.")
    elif action == "reject":
        shop.status = MedicalShop.Status.REJECTED
        shop.rejection_reason = reason
        shop.save(update_fields=["status", "rejection_reason", "updated_at"])
        title = f"Shop Rejected: {shop.name}"
        body = reason or "Your shop registration was rejected."
        messages.warning(request, f"Rejected '{shop.name}'.")
    elif action == "suspend":
        shop.status = MedicalShop.Status.SUSPENDED
        shop.rejection_reason = reason
        shop.save(update_fields=["status", "rejection_reason", "updated_at"])
        title = f"Shop Suspended: {shop.name}"
        body = reason or "Your shop has been suspended."
        messages.warning(request, f"Suspended '{shop.name}'.")
    else:
        messages.error(request, "Unknown action.")
        return redirect("web-admin-portal")

    notify_user(
        shop.owner,
        title=title,
        body=body,
        notification_type=Notification.NotificationType.SHOP_STATUS,
        data={"shop_id": shop.id, "status": shop.status},
    )
    log_audit(request.user, f"shop.{action}", target=shop, description=reason, request=request)
    return redirect("web-admin-portal")


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_broadcast_view(request):
    """Broadcast an in-app + push notification to a role segment."""
    if not _is_super_admin(request.user):
        messages.error(request, "Super Admin privileges are required.")
        return redirect("web-home")

    target_role = request.POST.get("target_role", "all").strip()
    title = request.POST.get("title", "").strip()
    body = request.POST.get("body", "").strip()

    if not title or not body:
        messages.error(request, "Title and body are required for a broadcast.")
        return redirect("web-admin-portal")
    if target_role not in ("all", "user", "shopkeeper"):
        target_role = "all"

    broadcast_notification_task.delay(
        target_role=target_role,
        title=title,
        body=body,
        data={},
    )
    log_audit(
        request.user,
        "notification.broadcast",
        description=f"Broadcast '{title}' to {target_role}",
        request=request,
    )
    messages.success(request, f"Broadcast queued to '{target_role}'.")
    return redirect("web-admin-portal")


def _require_super_admin(request):
    if not _is_super_admin(request.user):
        messages.error(request, "Super Admin privileges are required.")
        return False
    return True


@staff_member_required(login_url="/login/")
def admin_portal_users_view(request):
    """List / filter users (customers, shopkeepers, admins) with activate/deactivate."""
    if not _require_super_admin(request):
        return redirect("web-home")

    qs = User.objects.all().order_by("-date_joined")
    role = request.GET.get("role", "").strip()
    q = request.GET.get("q", "").strip()
    if role in (User.Role.USER, User.Role.SHOPKEEPER, User.Role.ADMIN):
        qs = qs.filter(role=role)
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(phone__icontains=q) | Q(full_name__icontains=q))

    return render(request, "web/admin_portal_users.html", {
        "users": qs[:100],
        "role_filter": role,
        "q": q,
        "total_count": qs.count(),
    })


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_user_action_view(request, pk):
    """Toggle active status or change role of a user."""
    if not _require_super_admin(request):
        return redirect("web-home")

    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You cannot modify your own account from here.")
        return redirect("web-admin-users")

    action = request.POST.get("action", "").strip()
    if action == "toggle_active":
        user.is_active = not user.is_active
        user.save(update_fields=["is_active", "updated_at"])
        log_audit(request.user, f"user.{'activated' if user.is_active else 'deactivated'}", target=user, request=request)
        messages.success(request, f"{'Activated' if user.is_active else 'Deactivated'} {user.email}.")
    elif action in ("make_admin", "make_shopkeeper", "make_user"):
        new_role = {
            "make_admin": User.Role.ADMIN,
            "make_shopkeeper": User.Role.SHOPKEEPER,
            "make_user": User.Role.USER,
        }[action]
        user.role = new_role
        if new_role == User.Role.ADMIN:
            user.is_staff = True
        user.save(update_fields=["role", "is_staff", "updated_at"])
        log_audit(request.user, f"user.role_changed", target=user,
                  description=f"Role set to {new_role}", request=request)
        messages.success(request, f"Role updated to {user.get_role_display()}.")
    return redirect("web-admin-users")


@staff_member_required(login_url="/login/")
def admin_portal_shops_view(request):
    """List all shops with status filter and quick approve/reject/suspend/verify."""
    if not _require_super_admin(request):
        return redirect("web-home")

    qs = MedicalShop.objects.select_related("owner").order_by("-created_at")
    status = request.GET.get("status", "").strip()
    if status in [s.value for s in MedicalShop.Status]:
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(license_no__icontains=q) | Q(city__icontains=q))

    return render(request, "web/admin_portal_shops.html", {
        "shops": qs[:100],
        "status_filter": status,
        "q": q,
        "status_choices": MedicalShop.Status.choices,
        "total_count": qs.count(),
    })


@staff_member_required(login_url="/login/")
def admin_portal_medicines_view(request):
    """Master medicine catalog management (list + create/edit via form)."""
    if not _require_super_admin(request):
        return redirect("web-home")

    qs = MedicineMaster.objects.select_related("category").order_by("name")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(brand__icontains=q)
            | Q(generic_name__icontains=q) | Q(composition__icontains=q)
        )
    return render(request, "web/admin_portal_medicines.html", {
        "medicines": qs[:100],
        "q": q,
        "total_count": qs.count(),
    })


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_medicine_toggle_view(request, pk):
    """Deactivate/activate a medicine in the master catalog."""
    if not _require_super_admin(request):
        return redirect("web-home")
    med = get_object_or_404(MedicineMaster, pk=pk)
    med.is_active = not med.is_active
    med.save(update_fields=["is_active", "updated_at"])
    log_audit(request.user, f"medicine.{'activated' if med.is_active else 'deactivated'}",
              target=med, request=request)
    messages.success(request, f"Medicine '{med.name}' {'activated' if med.is_active else 'deactivated'}.")
    return redirect(request.META.get("HTTP_REFERER", "/admin-portal/medicines/"))


@staff_member_required(login_url="/login/")
def admin_portal_reviews_view(request):
    """Review moderation: show flagged/unwanted reviews and toggle visibility."""
    if not _require_super_admin(request):
        return redirect("web-home")

    qs = Review.objects.select_related("user", "shop").order_by("-created_at")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(comment__icontains=q) | Q(shop__name__icontains=q))
    return render(request, "web/admin_portal_reviews.html", {
        "reviews": qs[:100],
        "q": q,
        "total_count": qs.count(),
    })


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_review_toggle_view(request, pk):
    """Toggle review visibility."""
    if not _require_super_admin(request):
        return redirect("web-home")
    review = get_object_or_404(Review, pk=pk)
    review.is_visible = not review.is_visible
    review.save(update_fields=["is_visible", "updated_at"])
    log_audit(request.user, f"review.{'shown' if review.is_visible else 'hidden'}",
              target=review, request=request)
    messages.success(request, f"Review {'made visible' if review.is_visible else 'hidden'}.")
    return redirect(request.META.get("HTTP_REFERER", "/admin-portal/reviews/"))


@staff_member_required(login_url="/login/")
def admin_portal_subscriptions_view(request):
    """Manage subscription plans and list shop subscriptions."""
    if not _require_super_admin(request):
        return redirect("web-home")

    plans = SubscriptionPlan.objects.order_by("sort_order", "price")
    subs = ShopSubscription.objects.select_related("shop", "plan").order_by("-end_date")[:50]

    return render(request, "web/admin_portal_subscriptions.html", {
        "plans": plans,
        "subscriptions": subs,
    })


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_manual_override_view(request, shop_pk, plan_pk):
    """Grant or extend a subscription manually (no payment) — 'manual override' gateway."""
    if not _require_super_admin(request):
        return redirect("web-home")

    shop = get_object_or_404(MedicalShop, pk=shop_pk)
    plan = get_object_or_404(SubscriptionPlan, pk=plan_pk)
    notes = request.POST.get("notes", "").strip()

    activate_subscription(
        shop=shop,
        plan=plan,
        payment_id="manual-override",
        override_notes=notes,
    )
    log_audit(request.user, "subscription.manual_override", target=shop,
              description=f"Plan {plan.slug} granted manually; notes: {notes}",
              request=request)
    messages.success(request, f"Manually activated '{plan.name}' for '{shop.name}'.")
    return redirect("web-admin-subscriptions")


@staff_member_required(login_url="/login/")
def admin_portal_analytics_view(request):
    """High-level analytics: searches, shop views, top searched medicines, per-shop views."""
    if not _require_super_admin(request):
        return redirect("web-home")

    from apps.analytics.models import SearchLog, ShopViewLog

    top_searches = (
        SearchLog.objects.values("query")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )
    top_shops = (
        ShopViewLog.objects.values("shop__name", "shop_id")
        .annotate(views=Count("id"))
        .order_by("-views")[:10]
    )
    return render(request, "web/admin_portal_analytics.html", {
        "top_searches": top_searches,
        "top_shops": top_shops,
    })


@staff_member_required(login_url="/login/")
def admin_portal_cms_view(request):
    """CMS page management."""
    if not _require_super_admin(request):
        return redirect("web-home")
    pages = ContentPage.objects.order_by("page_type", "sort_order", "title")
    return render(request, "web/admin_portal_cms.html", {"pages": pages})


@staff_member_required(login_url="/login/")
def admin_portal_audit_view(request):
    """Immutable audit log viewer."""
    if not _require_super_admin(request):
        return redirect("web-home")
    logs = AuditLog.objects.select_related("actor").order_by("-created_at")[:200]
    return render(request, "web/admin_portal_audit.html", {"logs": logs})


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_report_action_view(request, pk):
    """Update a data report's status from the web portal."""
    if not _require_super_admin(request):
        return redirect("web-home")
    report = get_object_or_404(ReportIncorrectData, pk=pk)
    new_status = request.POST.get("status", "").strip()
    if new_status in [s.value for s in ReportIncorrectData.Status]:
        report.status = new_status
        if new_status == ReportIncorrectData.Status.RESOLVED:
            report.resolved_by = request.user
            report.resolved_at = timezone.now()
        report.admin_notes = request.POST.get("admin_notes", "").strip()
        report.save(update_fields=["status", "admin_notes", "resolved_by", "resolved_at", "updated_at"])
        log_audit(request.user, f"report.{new_status}", target=report, request=request)
        messages.success(request, f"Report marked as {new_status}.")
    return redirect("web-admin-portal")

@staff_member_required(login_url="/login/")
def admin_portal_invoice_view(request, txn_id):
    """Session-auth PDF invoice download for Super Admins (no owner restriction)."""
    if not _require_super_admin(request):
        return redirect("web-home")
    txn = get_object_or_404(PaymentTransaction, txn_id=txn_id)
    if not txn.invoice_pdf:
        messages.error(request, "Invoice not yet generated.")
        return redirect("web-admin-portal")
    return FileResponse(
        txn.invoice_pdf.open("rb"),
        content_type="application/pdf",
        as_attachment=True,
        filename=f"{txn.invoice_number or txn.txn_id}.pdf",
    )

@staff_member_required(login_url="/login/")
def admin_portal_reports_view(request):
    """List / filter all data quality reports with status management."""
    if not _require_super_admin(request):
        return redirect("web-home")

    qs = ReportIncorrectData.objects.select_related("shop", "medicine", "user").order_by("-created_at")
    status = request.GET.get("status", "").strip()
    if status in [s.value for s in ReportIncorrectData.Status]:
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(shop__name__icontains=q) | Q(comment__icontains=q))

    return render(request, "web/admin_portal_reports.html", {
        "reports": qs[:100],
        "status_filter": status,
        "status_choices": ReportIncorrectData.Status.choices,
        "q": q,
        "total_count": qs.count(),
    })
from apps.subscriptions.models import SubscriptionPlan, ShopSubscription
from apps.subscriptions.services import activate_subscription


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_plan_create_view(request):
    """Create a new subscription plan from the web portal."""
    if not _require_super_admin(request):
        return redirect("web-home")

    name = request.POST.get("name", "").strip()
    slug = request.POST.get("slug", "").strip()
    price = request.POST.get("price", "0").strip()
    duration_days = request.POST.get("duration_days", "30").strip()
    billing_cycle = request.POST.get("billing_cycle", "monthly").strip()
    max_products = request.POST.get("max_products", "").strip()
    max_staff = request.POST.get("max_staff", "").strip()
    max_offer_banners = request.POST.get("max_offer_banners", "").strip()
    search_priority_boost = request.POST.get("search_priority_boost", "0").strip()
    features_raw = request.POST.get("features", "").strip()

    if not name or not slug:
        messages.error(request, "Name and slug are required.")
        return redirect("web-admin-subscriptions")

    if SubscriptionPlan.objects.filter(slug=slug).exists():
        messages.error(request, f"A plan with slug '{slug}' already exists.")
        return redirect("web-admin-subscriptions")

    features = [f.strip() for f in features_raw.split(",") if f.strip()]

    try:
        plan = SubscriptionPlan.objects.create(
            name=name,
            slug=slug,
            price=price,
            duration_days=int(duration_days or 30),
            billing_cycle=billing_cycle,
            max_products=int(max_products) if max_products else None,
            max_staff=int(max_staff) if max_staff != "" else None,
            max_offer_banners=int(max_offer_banners) if max_offer_banners != "" else None,
            search_priority_boost=int(search_priority_boost or 0),
            features=features,
            is_active=True,
        )
        log_audit(request.user, "plan.created", target=plan, request=request)
        messages.success(request, f"Plan '{plan.name}' created.")
    except Exception as exc:
        messages.error(request, f"Could not create plan: {exc}")
    return redirect("web-admin-subscriptions")


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_plan_toggle_view(request, pk):
    """Activate/deactivate a subscription plan."""
    if not _require_super_admin(request):
        return redirect("web-home")
    plan = get_object_or_404(SubscriptionPlan, pk=pk)
    plan.is_active = not plan.is_active
    plan.save(update_fields=["is_active", "updated_at"])
    log_audit(request.user, f"plan.{'activated' if plan.is_active else 'deactivated'}",
              target=plan, request=request)
    messages.success(request, f"Plan '{plan.name}' {'activated' if plan.is_active else 'deactivated'}.")
    return redirect("web-admin-subscriptions")


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_subscription_cancel_view(request, pk):
    """Cancel a shop's active subscription."""
    if not _require_super_admin(request):
        return redirect("web-home")
    sub = get_object_or_404(ShopSubscription, pk=pk)
    sub.status = ShopSubscription.Status.CANCELLED
    sub.save(update_fields=["status", "updated_at"])
    log_audit(request.user, "subscription.cancelled", target=sub.shop,
              description=f"Cancelled sub #{sub.pk}", request=request)
    messages.success(request, f"Cancelled '{sub.plan.name}' for '{sub.shop.name}'.")
    return redirect("web-admin-subscriptions")

def categories_view(request):
    """Public list of therapeutic categories with medicine counts."""
    categories = (
        TherapeuticCategory.objects.filter(is_active=True, parent__isnull=True)
        .prefetch_related("subcategories")
        .annotate(medicine_count=Count("medicines", filter=Q(medicines__is_active=True)))
        .order_by("sort_order", "name")
    )
    return render(request, "web/categories.html", {"categories": categories})


def category_detail_view(request, slug):
    """Browse medicines in a specific category."""
    category = get_object_or_404(TherapeuticCategory, slug=slug, is_active=True)
    medicines = (
        MedicineMaster.objects.filter(is_active=True, category=category)
        .order_by("name", "brand")[:100]
    )
    return render(request, "web/category_detail.html", {
        "category": category,
        "medicines": medicines,
    })

def medicine_detail_view(request, pk):
    """Public medicine detail page (composition, pack size, Rx flag, nearby availability CTA)."""
    medicine = get_object_or_404(
        MedicineMaster.objects.prefetch_related("images").select_related("category"),
        pk=pk,
        is_active=True,
    )
    lat = _parse_float(request.GET.get("lat"), 12.9716)
    lng = _parse_float(request.GET.get("lng"), 77.5946)
    radius_km = _parse_float(request.GET.get("radius"), 10.0)

    # Quick availability summary: how many approved shops nearby list this medicine.
    shops_with_stock = (
        ShopInventory.objects.filter(
            medicine=medicine,
            is_available=True,
            is_hidden_by_plan=False,
            shop__status="approved",
        )
        .values("shop_id").distinct().count()
    )

    return render(request, "web/medicine_detail.html", {
        "medicine": medicine,
        "lat": lat,
        "lng": lng,
        "radius_km": radius_km,
        "shops_with_stock": shops_with_stock,
    })


def medicine_suggestions_view(request):
    """JSON autocomplete for the medicine search bar (min 2 chars, top 10)."""
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"suggestions": []})
    qs = match_medicines_queryset(q).values("id", "name", "brand", "generic_name", "strength")[:10]
    return JsonResponse({"suggestions": list(qs)})    


@login_required(login_url="/login/")
def shopkeeper_add_medicine_view(request):
    """
    Shopkeeper-facing catalog browser for adding medicines to their inventory.
    Uses the same search as the API's /medicines/search/ (name/brand/generic/composition).
    """
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        messages.error(request, "Shopkeeper account required.")
        return redirect("web-home")

    shop = _get_shopkeeper_shop_for_web(request.user)
    q = request.GET.get("q", "").strip()
    results = []

    if q and len(q) >= 2:
        qs = match_medicines_queryset(q)[:50]
        already_stocked_ids = set()
        if shop:
            already_stocked_ids = set(
                ShopInventory.objects.filter(shop=shop, medicine__in=qs).values_list("medicine_id", flat=True)
            )
        for med in qs:
            med.in_stock = med.id in already_stocked_ids
            results.append(med)

    return render(request, "web/shopkeeper_add_medicine.html", {
        "shop": shop,
        "q": q,
        "results": results,
    })


def _get_shopkeeper_shop_for_web(user):
    """Resolve a shop for the current shopkeeper (owned first, then staff membership)."""
    shop = user.owned_shops.first()
    if shop:
        return shop
    membership = user.shop_memberships.filter(is_active=True).select_related("shop").first()
    return membership.shop if membership else None


@login_required(login_url="/login/")
@require_POST
def shopkeeper_add_medicine_action_view(request):
    """
    Quick-add a master medicine to the shopkeeper's inventory from the web portal.
    Reuses the same quota check as the API (ShopInventoryViewSet.create).
    """
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        messages.error(request, "Shopkeeper account required.")
        return redirect("web-home")

    shop = _get_shopkeeper_shop_for_web(request.user)
    if not shop:
        messages.error(request, "Register a shop first.")
        return redirect("web-shopkeeper-dashboard")

    med_id = request.POST.get("medicine_id")
    medicine = get_object_or_404(MedicineMaster, pk=med_id, is_active=True)

    if ShopInventory.objects.filter(shop=shop, medicine=medicine).exists():
        messages.info(request, f"'{medicine.name}' is already in your inventory.")
        return redirect(request.META.get("HTTP_REFERER", "web-shopkeeper-add-medicine"))

    can_add, current, limit = check_product_quota(shop)
    if not can_add:
        messages.error(
            request,
            f"Product limit reached ({current} of {limit if limit is not None else '∞'}). "
            "Upgrade your plan to add more medicines.",
        )
        return redirect("web-plans")

    price = request.POST.get("price", "").strip() or "0.01"
    mrp = request.POST.get("mrp", "").strip() or price
    try:
        price_d = Decimal(price)
        mrp_d = Decimal(mrp)
        if price_d <= 0:
            raise ValueError("price must be > 0")
        if mrp_d < price_d:
            mrp_d = price_d
    except Exception:
        messages.error(request, "Enter a valid price and MRP.")
        return redirect(request.META.get("HTTP_REFERER", "web-shopkeeper-add-medicine"))

    inv = ShopInventory.objects.create(
        shop=shop,
        medicine=medicine,
        price=price_d,
        mrp=mrp_d,
        stock_status=request.POST.get("stock_status", "in"),
        stock_qty=request.POST.get("stock_qty") or None,
        is_available=True,
    )
    log_audit(request.user, "inventory.added_from_catalog", target=inv, request=request)
    messages.success(request, f"Added '{medicine.name}' to inventory at ₹{inv.price}.")
    return redirect("web-shopkeeper-dashboard")


@staff_member_required(login_url="/login/")
def admin_portal_medicines_view(request):
    """Super Admin: list, search, create, edit medicines in the master catalog."""
    if not _is_super_admin(request):
        messages.error(request, "Super Admin privileges are required.")
        return redirect("web-home")

    qs = MedicineMaster.objects.select_related("category").order_by("name")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(brand__icontains=q)
            | Q(generic_name__icontains=q) | Q(composition__icontains=q)
        )
    categories = TherapeuticCategory.objects.filter(is_active=True).order_by("name")

    return render(request, "web/admin_portal_medicines.html", {
        "medicines": qs[:100],
        "categories": categories,
        "q": q,
        "total_count": qs.count(),
    })


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_medicine_create_view(request):
    """Create a new medicine in the master catalog."""
    if not _is_super_admin(request):
        return redirect("web-home")

    name = request.POST.get("name", "").strip()
    if not name:
        messages.error(request, "Medicine name is required.")
        return redirect("web-admin-medicines")

    category_id = request.POST.get("category") or None
    schedule_type = request.POST.get("schedule_type", "OTC")
    prescription_required = request.POST.get("prescription_required") == "on"

    med = MedicineMaster.objects.create(
        name=name,
        brand=request.POST.get("brand", "").strip(),
        generic_name=request.POST.get("generic_name", "").strip(),
        composition=request.POST.get("composition", "").strip(),
        category_id=category_id or None,
        dosage_form=request.POST.get("dosage_form", "").strip(),
        strength=request.POST.get("strength", "").strip(),
        pack_size=request.POST.get("pack_size", "").strip(),
        manufacturer=request.POST.get("manufacturer", "").strip(),
        schedule_type=schedule_type,
        prescription_required=prescription_required,
        description=request.POST.get("description", "").strip(),
    )
    log_audit(request.user, "medicine.created", target=med, request=request)
    messages.success(request, f"Medicine '{med.name}' created.")
    return redirect("web-admin-medicines")


@staff_member_required(login_url="/login/")
def admin_portal_medicine_edit_view(request, pk):
    """Edit form for a medicine in the master catalog."""
    if not _is_super_admin(request):
        return redirect("web-home")

    medicine = get_object_or_404(MedicineMaster, pk=pk)
    categories = TherapeuticCategory.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        medicine.name = request.POST.get("name", medicine.name).strip()
        medicine.brand = request.POST.get("brand", "").strip()
        medicine.generic_name = request.POST.get("generic_name", "").strip()
        medicine.composition = request.POST.get("composition", "").strip()
        medicine.category_id = request.POST.get("category") or None
        medicine.dosage_form = request.POST.get("dosage_form", "").strip()
        medicine.strength = request.POST.get("strength", "").strip()
        medicine.pack_size = request.POST.get("pack_size", "").strip()
        medicine.manufacturer = request.POST.get("manufacturer", "").strip()
        medicine.schedule_type = request.POST.get("schedule_type", medicine.schedule_type)
        medicine.prescription_required = request.POST.get("prescription_required") == "on"
        medicine.description = request.POST.get("description", "").strip()
        medicine.is_active = request.POST.get("is_active") == "on"
        medicine.save()
        log_audit(request.user, "medicine.updated", target=medicine, request=request)
        messages.success(request, f"Medicine '{medicine.name}' updated.")
        return redirect("web-admin-medicines")

    return render(request, "web/admin_portal_medicine_edit.html", {
    "medicine": medicine,
    "categories": categories,
    "schedule_choices": MedicineMaster.ScheduleType.choices,
})


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_medicine_toggle_view(request, pk):
    """Activate/deactivate a medicine."""
    if not _is_super_admin(request):
        return redirect("web-home")
    med = get_object_or_404(MedicineMaster, pk=pk)
    med.is_active = not med.is_active
    med.save(update_fields=["is_active", "updated_at"])
    log_audit(request.user, f"medicine.{'activated' if med.is_active else 'deactivated'}",
              target=med, request=request)
    messages.success(request, f"Medicine '{med.name}' {'activated' if med.is_active else 'deactivated'}.")
    return redirect(request.META.get("HTTP_REFERER", "web-admin-medicines"))


@staff_member_required(login_url="/login/")
def admin_portal_categories_view(request):
    """Super Admin: list and manage therapeutic categories."""
    if not _is_super_admin(request):
        return redirect("web-home")

    categories = (
        TherapeuticCategory.objects.prefetch_related("subcategories")
        .annotate(medicine_count=Count("medicines"))
        .order_by("sort_order", "name")
    )
    return render(request, "web/admin_portal_categories.html", {"categories": categories})


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_category_create_view(request):
    """Create a new therapeutic category."""
    if not _is_super_admin(request):
        return redirect("web-home")

    name = request.POST.get("name", "").strip()
    if not name:
        messages.error(request, "Category name is required.")
        return redirect("web-admin-categories")

    parent_id = request.POST.get("parent") or None
    cat = TherapeuticCategory.objects.create(
        name=name,
        parent_id=parent_id or None,
        description=request.POST.get("description", "").strip(),
        sort_order=int(request.POST.get("sort_order") or 0),
    )
    log_audit(request.user, "category.created", target=cat, request=request)
    messages.success(request, f"Category '{cat.name}' created.")
    return redirect("web-admin-categories")


@staff_member_required(login_url="/login/")
@require_POST
def admin_portal_category_toggle_view(request, pk):
    """Activate/deactivate a category."""
    if not _is_super_admin(request):
        return redirect("web-home")
    cat = get_object_or_404(TherapeuticCategory, pk=pk)
    cat.is_active = not cat.is_active
    cat.save(update_fields=["is_active", "updated_at"])
    log_audit(request.user, f"category.{'activated' if cat.is_active else 'deactivated'}",
              target=cat, request=request)
    messages.success(request, f"Category '{cat.name}' {'activated' if cat.is_active else 'deactivated'}.")
    return redirect("web-admin-categories")

@login_required(login_url="/login/")
def shopkeeper_add_medicine_view(request):
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        messages.error(request, "Shopkeeper account required.")
        return redirect("web-home")

    shop = _get_shopkeeper_shop_for_web(request.user)
    categories = TherapeuticCategory.objects.filter(is_active=True).order_by("name")

    if request.method == "POST":
        if not shop:
            messages.error(request, "Register a shop first.")
            return redirect("web-shopkeeper-dashboard")

        image_file = request.FILES.get("image")
        if not image_file:
            messages.error(request, "Medicine image is required.")
        else:
            try:
                med = shopkeeper_create_medicine(shop, request.user, request.POST, image_file)
                log_audit(request.user, "medicine.created_by_shopkeeper", target=med, request=request)
                messages.success(request, f"'{med.name}' added to your catalog and inventory.")
                return redirect("web-shopkeeper-add-medicine")
            except Exception as exc:
                messages.error(request, f"Could not add medicine: {exc}")

    # GET: show the form + recent additions by this shopkeeper
    recent = []
    if shop:
        recent = MedicineMaster.objects.filter(added_by_shop=shop).prefetch_related("images").order_by("-created_at")[:20]

    return render(request, "web/shopkeeper_add_medicine.html", {
        "shop": shop,
        "categories": categories,
        "recent": recent,
    })


@login_required(login_url="/login/")
@require_POST
def shopkeeper_bulk_import_medicines_view(request):
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        messages.error(request, "Shopkeeper account required.")
        return redirect("web-home")
    shop = _get_shopkeeper_shop_for_web(request.user)
    if not shop:
        messages.error(request, "Register a shop first.")
        return redirect("web-shopkeeper-dashboard")

    file_obj = request.FILES.get("file")
    images_zip = request.FILES.get("images_zip")
    if not file_obj:
        messages.error(request, "Upload a CSV or .xlsx file.")
        return redirect("web-shopkeeper-add-medicine")

    summary = shopkeeper_bulk_import_medicines(shop, request.user, file_obj, uploaded_images_zip=images_zip)
    log_audit(request.user, "medicine.bulk_import_shopkeeper", target=shop, metadata=summary, request=request)

    if summary["errors"]:
        for e in summary["errors"][:10]:
            messages.warning(request, f"Row {e['row']}: {e['error']}")
    messages.success(
        request,
        f"Import complete: {summary['created']} new, {summary['updated']} updated.",
    )
    return redirect("web-shopkeeper-add-medicine")

@login_required(login_url="/login/")
def shop_products_view(request, shop_id):
    """Customer-facing shopping-style product grid for one shop."""
    shop = get_object_or_404(MedicalShop, pk=shop_id, status=MedicalShop.Status.APPROVED)
    products = (
        ShopInventory.objects.filter(shop=shop, is_available=True, is_hidden_by_plan=False)
        .exclude(stock_status=ShopInventory.StockStatus.OUT_OF_STOCK)
        .select_related("medicine", "medicine__category")
        .prefetch_related("medicine__images")
        .order_by("-updated_at")[:60]
    )
    return render(request, "web/shop_products.html", {"shop": shop, "products": products})

@login_required(login_url="/login/")
def medicine_detail_view(request, pk):
    """Customer-facing shopping-style product detail with image gallery."""
    medicine = get_object_or_404(
        MedicineMaster.objects.prefetch_related("images").select_related("category", "added_by_shop"),
        pk=pk,
        is_active=True,
    )
    inventories = (
        ShopInventory.objects.filter(
            medicine=medicine, is_available=True, is_hidden_by_plan=False,
            shop__status=MedicalShop.Status.APPROVED,
        )
        .select_related("shop")
        .order_by("price")
    )
    return render(request, "web/medicine_detail.html", {
        "medicine": medicine,
        "inventories": inventories,
        "shops_with_stock": inventories.count(),
        "lowest_price": inventories.first().price if inventories else None,
    })

@login_required(login_url="/login/")
def shopkeeper_medicine_template_download_view(request):
    """
    Generate and stream a sample .xlsx template for bulk-adding medicines.
    Columns match `shopkeeper_bulk_import_medicines` expected headers.
    """
    if request.user.role not in (User.Role.SHOPKEEPER, User.Role.ADMIN):
        return HttpResponse("Shopkeeper account required.", status=403)

    wb = Workbook()

    # ---------------- Sheet 1: Medicines ----------------
    ws = wb.active
    ws.title = "Medicines"

    headers = [
        "name", "brand", "generic_name", "composition", "category",
        "dosage_form", "strength", "pack_size", "manufacturer",
        "schedule_type", "prescription_required",
        "price", "mrp", "stock_status", "stock_qty", "offer_text",
        "image_filename",
    ]
    ws.append(headers)

    # Header styling
    header_fill = PatternFill("solid", fgColor="1F6F78")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx, _ in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Example rows
    examples = [
        [
            "Dolo 650", "Micro Labs", "Paracetamol", "Paracetamol 650mg", "Pain Relief",
            "Tablet", "650mg", "Strip of 15", "Micro Labs Ltd",
            "OTC", "false", "28.50", "32.00", "in", "100",
            "Flat 10% off", "dolo_650.jpg",
        ],
        [
            "Azithral 500", "Alembic", "Azithromycin", "Azithromycin 500mg", "Antibiotics",
            "Tablet", "500mg", "Strip of 5", "Alembic Pharma",
            "H", "true", "112.00", "128.00", "low", "15",
            "", "azithral_500.jpg",
        ],
        [
            "Shelcal 500", "Torrent", "Calcium + Vitamin D3", "Calcium Carbonate 500mg + Vitamin D3", "Vitamins",
            "Tablet", "500mg", "Strip of 15", "Torrent Pharma",
            "OTC", "false", "105.00", "125.00", "in", "60",
            "Buy 2 Get 1 Free", "shelcal_500.jpg",
        ],
    ]
    for row in examples:
        ws.append(row)

    # Column widths
    widths = [22, 18, 20, 30, 20, 14, 12, 16, 22, 14, 22, 10, 10, 14, 12, 22, 24]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = "A2"

    # ---------------- Sheet 2: Instructions ----------------
    ins = wb.create_sheet("Instructions")
    ins.column_dimensions["A"].width = 26
    ins.column_dimensions["B"].width = 90

    instructions = [
        ("Column", "Description / Allowed values"),
        ("name", "REQUIRED. Medicine name (e.g. Dolo 650)."),
        ("brand", "Brand / manufacturer name (e.g. Micro Labs)."),
        ("generic_name", "Generic salt name (e.g. Paracetamol)."),
        ("composition", "Full composition (e.g. Paracetamol 650mg)."),
        ("category", "Therapeutic category (created automatically if new)."),
        ("dosage_form", "Tablet / Syrup / Capsule / Injection / etc."),
        ("strength", "e.g. 650mg, 10ml."),
        ("pack_size", "e.g. Strip of 10 tablets, Bottle of 100ml."),
        ("manufacturer", "Manufacturer name."),
        ("schedule_type", "OTC | H | H1 | X (default: OTC). H/H1/X imply prescription_required=true."),
        ("prescription_required", "true | false (default: false; forced true for H/H1/X)."),
        ("price", "REQUIRED. Selling price in ₹ (must be > 0)."),
        ("mrp", "MRP in ₹. If blank or less than price, set equal to price."),
        ("stock_status", "in | low | out (default: in)."),
        ("stock_qty", "Integer quantity (optional)."),
        ("offer_text", "Optional badge text, e.g. 'Flat 10% off'."),
        ("image_filename", "REQUIRED. Must exactly match a file name inside the uploaded Images ZIP (e.g. dolo_650.jpg). Allowed: .jpg .jpeg .png .webp"),
        ("", ""),
        ("HOW TO UPLOAD", ""),
        ("1.", "Fill this sheet (keep the header row intact). Save as .xlsx or export as .csv (same columns)."),
        ("2.", "Put one image per medicine in a folder and ZIP it. File names must match the image_filename column exactly."),
        ("3.", "Go to Shopkeeper Portal → Add Medicine → Bulk import, upload the sheet AND the images ZIP."),
        ("4.", "Rows without a matching image file in the ZIP will be reported as errors and skipped."),
        ("", ""),
        ("TIP", "Price and MRP are required; if MRP is empty we set MRP = price (0% discount)."),
    ]
    for a, b in instructions:
        ins.append([a, b])
    ins["A1"].font = Font(bold=True, color="FFFFFF")
    ins["B1"].font = Font(bold=True, color="FFFFFF")
    ins["A1"].fill = header_fill
    ins["B1"].fill = header_fill
    for cell in ins["A"]:
        cell.font = cell.font.copy(bold=True)

    # Stream response
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="medifind_medicine_template.xlsx"'
    wb.save(response)
    return response