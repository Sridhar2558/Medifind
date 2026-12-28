"""Core medicine search, nearby-shop ranking, and price comparison engine."""
import hashlib
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Q

from apps.analytics.models import SearchLog
from apps.core.geo import clamp_radius_km, filter_and_annotate_distance, haversine_km
from apps.medicines.models import MedicineMaster
from apps.shops.models import MedicalShop, ShopInventory


def _build_cache_key(prefix: str, **params) -> str:
    raw = "|".join(f"{k}={v}" for k, v in sorted(params.items()))
    digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
    return f"medifind:{prefix}:{digest}"


def match_medicines_queryset(query: str):
    """Find MedicineMaster matches by name, generic_name, brand, or composition."""
    query = (query or "").strip()
    qs = MedicineMaster.objects.filter(is_active=True).select_related("category")
    if not query:
        return qs

    if connection.vendor == "postgresql":
        from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

        vector = (
            SearchVector("name", weight="A")
            + SearchVector("brand", weight="A")
            + SearchVector("generic_name", weight="B")
            + SearchVector("composition", weight="C")
        )
        sq = SearchQuery(query, search_type="websearch")
        fts_qs = qs.annotate(rank=SearchRank(vector, sq)).filter(
            Q(rank__gt=0.01)
            | Q(name__icontains=query)
            | Q(generic_name__icontains=query)
            | Q(brand__icontains=query)
            | Q(composition__icontains=query)
        ).order_by("-rank", "name")
        return fts_qs

    return qs.filter(
        Q(name__icontains=query)
        | Q(generic_name__icontains=query)
        | Q(brand__icontains=query)
        | Q(composition__icontains=query)
    )


def _serialize_inventory_result(inv: ShopInventory, distance_km: Optional[float], request=None) -> Dict[str, Any]:
    shop = inv.shop
    med = inv.medicine
    sub = shop.active_subscription
    priority_boost = sub.plan.search_priority_boost if sub and sub.is_effective else 0
    plan_slug = sub.plan.slug if sub and sub.is_effective else None

    med_img_url = None
    if med.image:
        med_img_url = request.build_absolute_uri(med.image.url) if request else med.image.url
    else:
        first_gallery = med.images.first()
        if first_gallery:
            med_img_url = request.build_absolute_uri(first_gallery.image.url) if request else first_gallery.image.url

    return {
        "inventory_id": inv.id,
        "medicine": {
            "id": med.id,
            "name": med.name,
            "generic_name": med.generic_name,
            "brand": med.brand,
            "composition": med.composition,
            "strength": med.strength,
            "dosage_form": med.dosage_form,
            "pack_size": med.pack_size,
            "prescription_required": med.prescription_required,
            "schedule_type": med.schedule_type,
            "image": med_img_url,
        },
        "shop": {
            "id": shop.id,
            "name": shop.name,
            "address": shop.address,
            "city": shop.city,
            "pincode": shop.pincode,
            "lat": shop.lat,
            "lng": shop.lng,
            "phone": shop.phone,
            "whatsapp": shop.whatsapp,
            "is_open": shop.is_open_now(),
            "opening_time": str(shop.opening_time),
            "closing_time": str(shop.closing_time),
            "rating_avg": float(shop.rating_avg),
            "review_count": shop.review_count,
            "google_maps_url": shop.google_maps_url,
            "has_verified_badge": shop.has_verified_badge,
            "plan_slug": plan_slug,
            "priority_boost": priority_boost,
        },
        "distance_km": round(distance_km, 2) if distance_km is not None else None,
        "price": float(inv.price),
        "mrp": float(inv.mrp),
        "discount_pct": float(inv.discount_pct),
        "offer_text": inv.offer_text,
        "stock_status": inv.stock_status,
        "stock_qty": inv.stock_qty,
        "updated_at": inv.updated_at.isoformat(),
    }


def _sort_results(results: List[Dict[str, Any]], sort_by: str) -> List[Dict[str, Any]]:
    sort_by = (sort_by or "distance").lower()
    if sort_by == "price":
        results.sort(key=lambda r: (r["price"], r["distance_km"] if r["distance_km"] is not None else 9999))
    elif sort_by == "discount":
        results.sort(key=lambda r: (-r["discount_pct"], r["price"]))
    elif sort_by == "rating":
        results.sort(
            key=lambda r: (
                -r["shop"]["rating_avg"],
                -r["shop"]["review_count"],
                r["distance_km"] if r["distance_km"] is not None else 9999,
            )
        )
    else:
        # Default "distance": Premium/Standard plan shops get a slight boost within nearby tiers
        def default_key(r):
            dist = r["distance_km"] if r["distance_km"] is not None else 9999.0
            boost = r["shop"]["priority_boost"]
            # Boost effectively improves sort score by up to 0.75 km per boost level
            effective_dist = max(0.0, dist - (boost * 0.75))
            return (effective_dist, dist, r["price"])

        results.sort(key=default_key)
    return results


def search_medicines_nearby(
    query: str,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: Optional[float] = None,
    sort_by: str = "distance",
    pincode: Optional[str] = None,
    city: Optional[str] = None,
    user=None,
    request=None,
    log_search: bool = True,
) -> Dict[str, Any]:
    """
    Search medicines and return nearby approved shops that have them in stock.
    Caches popular results in Redis/cache for 5 minutes and logs to SearchLog.
    """
    radius = clamp_radius_km(radius_km)
    has_geo = lat is not None and lng is not None

    cache_key = _build_cache_key(
        "search",
        q=(query or "").lower().strip(),
        lat=round(lat, 3) if has_geo else "",
        lng=round(lng, 3) if has_geo else "",
        r=round(radius, 1),
        s=sort_by,
        pin=(pincode or "").strip(),
        city=(city or "").lower().strip(),
    )
    cached = cache.get(cache_key)
    if cached is not None:
        if log_search and query:
            SearchLog.objects.create(
                user=user if (user and user.is_authenticated) else None,
                query=query.strip(),
                lat=lat,
                lng=lng,
                radius_km=radius,
                sort_by=sort_by,
                result_count=cached["count"],
            )
        return {**cached, "cached": True}

    med_ids = list(match_medicines_queryset(query).values_list("id", flat=True)[:200])
    if not med_ids:
        payload = {"query": query, "radius_km": radius, "sort": sort_by, "count": 0, "results": []}
        cache.set(cache_key, payload, timeout=getattr(settings, "SEARCH_CACHE_TTL_SECONDS", 300))
        if log_search and query:
            SearchLog.objects.create(
                user=user if (user and user.is_authenticated) else None,
                query=query.strip(),
                lat=lat,
                lng=lng,
                radius_km=radius,
                sort_by=sort_by,
                result_count=0,
            )
        return {**payload, "cached": False}

    shops_qs = MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED)
    if pincode:
        shops_qs = shops_qs.filter(pincode=pincode.strip())
    if city:
        shops_qs = shops_qs.filter(city__iexact=city.strip())
    if has_geo:
        shops_qs = filter_and_annotate_distance(shops_qs, lat, lng, radius)

    shop_ids = list(shops_qs.values_list("id", flat=True))
    if not shop_ids:
        payload = {"query": query, "radius_km": radius, "sort": sort_by, "count": 0, "results": []}
        if log_search and query:
            SearchLog.objects.create(
                user=user if (user and user.is_authenticated) else None,
                query=query.strip(),
                lat=lat,
                lng=lng,
                radius_km=radius,
                sort_by=sort_by,
                result_count=0,
            )
        return {**payload, "cached": False}

    inventories = (
        ShopInventory.objects.filter(
            medicine_id__in=med_ids,
            shop_id__in=shop_ids,
            is_available=True,
            is_hidden_by_plan=False,
        )
        .exclude(stock_status=ShopInventory.StockStatus.OUT_OF_STOCK)
        .select_related("medicine", "shop")
        .prefetch_related("shop__subscriptions__plan")
    )

    results = []
    for inv in inventories:
        dist = haversine_km(lat, lng, inv.shop.lat, inv.shop.lng) if has_geo else None
        if has_geo and dist > radius:
            continue
        results.append(_serialize_inventory_result(inv, dist, request=request))

    results = _sort_results(results, sort_by)
    payload = {
        "query": query,
        "radius_km": radius,
        "sort": sort_by,
        "count": len(results),
        "results": results,
    }
    cache.set(cache_key, payload, timeout=getattr(settings, "SEARCH_CACHE_TTL_SECONDS", 300))

    if log_search and query:
        SearchLog.objects.create(
            user=user if (user and user.is_authenticated) else None,
            query=query.strip(),
            lat=lat,
            lng=lng,
            radius_km=radius,
            sort_by=sort_by,
            result_count=len(results),
        )
    return {**payload, "cached": False}


def compare_medicine_prices(
    medicine: MedicineMaster,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: Optional[float] = None,
    request=None,
) -> Dict[str, Any]:
    """Side-by-side price comparison of one medicine across nearby approved shops."""
    radius = clamp_radius_km(radius_km)
    has_geo = lat is not None and lng is not None

    shops_qs = MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED)
    if has_geo:
        shops_qs = filter_and_annotate_distance(shops_qs, lat, lng, radius)

    inventories = (
        ShopInventory.objects.filter(
            medicine=medicine,
            shop__in=shops_qs,
            is_available=True,
            is_hidden_by_plan=False,
        )
        .exclude(stock_status=ShopInventory.StockStatus.OUT_OF_STOCK)
        .select_related("medicine", "shop")
        .prefetch_related("shop__subscriptions__plan")
    )

    items = []
    for inv in inventories:
        dist = haversine_km(lat, lng, inv.shop.lat, inv.shop.lng) if has_geo else None
        if has_geo and dist > radius:
            continue
        items.append(_serialize_inventory_result(inv, dist, request=request))

    items.sort(key=lambda r: (r["price"], r["distance_km"] if r["distance_km"] is not None else 9999))
    lowest_price = min((r["price"] for r in items), default=None)
    highest_price = max((r["price"] for r in items), default=None)
    max_savings = round(highest_price - lowest_price, 2) if (lowest_price is not None and highest_price is not None) else 0.0

    return {
        "medicine_id": medicine.id,
        "medicine_name": medicine.name,
        "brand": medicine.brand,
        "generic_name": medicine.generic_name,
        "composition": medicine.composition,
        "prescription_required": medicine.prescription_required,
        "radius_km": radius,
        "lowest_price": lowest_price,
        "highest_price": highest_price,
        "max_savings": max_savings,
        "shop_count": len(items),
        "shops": items,
    }
import csv
import io
import uuid
from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from openpyxl import load_workbook

from apps.medicines.models import MedicineMaster, MedicineImage, TherapeuticCategory
from apps.shops.models import ShopInventory
from apps.subscriptions.services import check_product_quota

VALID_STOCK = {"in", "low", "out"}
ALLOWED_IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _save_image(uploaded_file, med: MedicineMaster, alt_text: str = "", primary: bool = False):
    """Persist an uploaded image as a MedicineImage row (validates extension)."""
    name = getattr(uploaded_file, "name", "")
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_IMG_EXT:
        raise ValueError(f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMG_EXT))}.")
    img = MedicineImage.objects.create(medicine=med, alt_text=alt_text or med.name)
    img.image.save(name or f"{med.slug}-{uuid.uuid4().hex[:6]}{ext}", uploaded_file, save=True)
    if primary and not med.image:
        med.image = img.image
        med.save(update_fields=["image", "updated_at"])
    return img


@transaction.atomic
def shopkeeper_create_medicine(shop, user, data: dict, image_file) -> MedicineMaster:
    """
    Create a MedicineMaster row owned by a shopkeeper, attach a MANDATORY image,
    and optionally create the ShopInventory row at the same time.
    """
    if not image_file:
        raise ValueError("A medicine image is required.")
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Medicine name is required.")

    category = None
    cat_id = data.get("category")
    if cat_id:
        category = TherapeuticCategory.objects.filter(pk=cat_id).first()

    med = MedicineMaster.objects.create(
        name=name,
        brand=(data.get("brand") or "").strip(),
        generic_name=(data.get("generic_name") or "").strip(),
        composition=(data.get("composition") or "").strip(),
        category=category,
        dosage_form=(data.get("dosage_form") or "").strip(),
        strength=(data.get("strength") or "").strip(),
        pack_size=(data.get("pack_size") or "").strip(),
        manufacturer=(data.get("manufacturer") or "").strip(),
        schedule_type=data.get("schedule_type") or MedicineMaster.ScheduleType.OTC,
        prescription_required=bool(data.get("prescription_required")),
        description=(data.get("description") or "").strip(),
        added_by=user,
        added_by_shop=shop,
        is_shopkeeper_added=True,
    )
    _save_image(image_file, med, alt_text=name, primary=True)

    # Auto-create the shop inventory row (price/mrp/stock from the same form)
    price = _parse_decimal(data.get("price"))
    mrp = _parse_decimal(data.get("mrp"), default=price)
    if price is not None and price > 0:
        ShopInventory.objects.create(
            shop=shop,
            medicine=med,
            price=price,
            mrp=mrp if mrp and mrp >= price else price,
            stock_status=data.get("stock_status") or ShopInventory.StockStatus.IN_STOCK,
            stock_qty=data.get("stock_qty") or None,
            is_available=True,
        )
    return med


def _parse_decimal(val, default=None):
    if val is None or str(val).strip() == "":
        return default
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return default


def _iter_rows(uploaded_file):
    """Yield dict rows from CSV or .xlsx (same as inventory importer)."""
    name = uploaded_file.name.lower()
    raw = uploaded_file.read()
    if name.endswith(".xlsx") or name.endswith(".xlsm"):
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return
        headers = [str(h or "").strip().lower() for h in rows[0]]
        for r in rows[1:]:
            if not any(r):
                continue
            yield dict(zip(headers, r))
    else:
        text = raw.decode("utf-8-sig", errors="replace")
        for row in csv.DictReader(io.StringIO(text)):
            yield {str(k or "").strip().lower(): v for k, v in row.items()}


@transaction.atomic
def shopkeeper_bulk_import_medicines(shop, user, uploaded_file, uploaded_images_zip=None) -> dict:
    """
    Bulk import shopkeeper medicines from CSV/XLSX.

    Expected columns:
      name, brand, generic_name, composition, category, price, mrp,
      stock_status, stock_qty, schedule_type, prescription_required, image_filename

    Images: upload a ZIP alongside the CSV/XLSX. Each row's `image_filename` must
    match a file inside the ZIP. If ZIP isn't provided, the row's image cell can
    contain a URL, or the import fails for that row with 'image required'.
    """
    import zipfile

    created = 0
    updated = 0
    errors = []
    image_lookup = {}

    if uploaded_images_zip:
        try:
            zf = zipfile.ZipFile(uploaded_images_zip)
            for info in zf.infolist():
                if info.is_dir():
                    continue
                image_lookup[info.filename.lower()] = zf.read(info.filename)
        except zipfile.BadZipFile:
            return {"created": 0, "updated": 0,
                    "errors": [{"row": 0, "error": "Invalid ZIP file for images."}]}

    for idx, row in enumerate(_iter_rows(uploaded_file), start=2):
        med_name = str(row.get("name") or row.get("medicine_name") or "").strip()
        if not med_name:
            errors.append({"row": idx, "error": "Missing medicine name."})
            continue

        image_filename = str(row.get("image_filename") or "").strip().lower()
        image_bytes = image_lookup.get(image_filename) if image_filename else None
        if not image_bytes:
            errors.append({"row": idx, "error": f"'image_filename' missing or not found in ZIP for '{med_name}'."})
            continue

        price = _parse_decimal(row.get("price"))
        mrp = _parse_decimal(row.get("mrp"), default=price)
        if price is None or price <= 0:
            errors.append({"row": idx, "error": f"Invalid price for '{med_name}'."})
            continue
        if mrp is None or mrp < price:
            mrp = price

        brand = str(row.get("brand") or "").strip()
        generic_name = str(row.get("generic_name") or "").strip()
        composition = str(row.get("composition") or "").strip()
        cat_name = str(row.get("category") or "").strip()
        stock_status = str(row.get("stock_status") or "in").strip().lower()
        if stock_status not in VALID_STOCK:
            stock_status = "in"
        stock_qty_raw = row.get("stock_qty")
        try:
            stock_qty = int(stock_qty_raw) if stock_qty_raw not in (None, "") else None
        except (ValueError, TypeError):
            stock_qty = None
        schedule_type = str(row.get("schedule_type") or "OTC").strip().upper()
        if schedule_type not in ("OTC", "H", "H1", "X"):
            schedule_type = "OTC"
        rx_raw = str(row.get("prescription_required") or "").strip().lower()
        rx = rx_raw in ("true", "1", "yes", "y") or schedule_type in ("H", "H1", "X")

        category = None
        if cat_name:
            category, _ = TherapeuticCategory.objects.get_or_create(name=cat_name)

        # Match existing medicine by exact (case-insensitive) name+brand
        existing_med = MedicineMaster.objects.filter(name__iexact=med_name, brand__iexact=brand).first()
        if existing_med is None:
            can_add, _, limit = check_product_quota(shop)
            if not can_add:
                errors.append({"row": idx, "error": f"Plan product limit ({limit}) reached."})
                continue
            med = MedicineMaster.objects.create(
                name=med_name, brand=brand, generic_name=generic_name,
                composition=composition, category=category,
                schedule_type=schedule_type, prescription_required=rx,
                added_by=user, added_by_shop=shop, is_shopkeeper_added=True,
            )
            _save_image(ContentFile(image_bytes, name=image_filename), med, alt_text=med_name, primary=True)
        else:
            med = existing_med

        inv, inv_created = ShopInventory.objects.update_or_create(
            shop=shop, medicine=med,
            defaults={
                "price": price, "mrp": mrp, "stock_status": stock_status,
                "stock_qty": stock_qty,
                "is_available": stock_status != ShopInventory.StockStatus.OUT_OF_STOCK,
            },
        )
        if inv_created:
            created += 1
        else:
            updated += 1

    return {"created": created, "updated": updated, "errors": errors}