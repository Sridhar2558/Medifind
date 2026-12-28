"""Bulk CSV / Excel inventory importer for medical shopkeepers."""
import csv
import io
from decimal import Decimal, InvalidOperation

from django.db import transaction
from openpyxl import load_workbook

from apps.medicines.models import MedicineMaster, TherapeuticCategory
from apps.shops.models import ShopInventory
from apps.subscriptions.services import check_product_quota

VALID_STOCK = {"in", "low", "out"}


def _parse_decimal(val, default=None):
    if val is None or str(val).strip() == "":
        return default
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return default


def _iter_rows(uploaded_file):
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
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            yield {str(k or "").strip().lower(): v for k, v in row.items()}


@transaction.atomic
def bulk_import_inventory(shop, uploaded_file) -> dict:
    """
    Import/update shop inventory rows from CSV or Excel (.xlsx).

    Expected columns:
      name, brand, generic_name, composition, category, price, mrp,
      stock_status (in/low/out), stock_qty, offer_text, prescription_required
    """
    created = 0
    updated = 0
    errors = []

    for idx, row in enumerate(_iter_rows(uploaded_file), start=2):
        med_name = str(row.get("name") or row.get("medicine_name") or "").strip()
        if not med_name:
            errors.append({"row": idx, "error": "Missing medicine name."})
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
        offer_text = str(row.get("offer_text") or "").strip()[:160]
        rx_raw = str(row.get("prescription_required") or "").strip().lower()
        rx = rx_raw in ("true", "1", "yes", "y", "h", "h1", "x")

        category = None
        if cat_name:
            category, _ = TherapeuticCategory.objects.get_or_create(name=cat_name)

        medicine, _ = MedicineMaster.objects.get_or_create(
            name__iexact=med_name,
            brand__iexact=brand,
            defaults={
                "name": med_name,
                "brand": brand,
                "generic_name": generic_name,
                "composition": composition,
                "category": category,
                "prescription_required": rx,
                "schedule_type": MedicineMaster.ScheduleType.H if rx else MedicineMaster.ScheduleType.OTC,
            },
        )

        existing = ShopInventory.objects.filter(shop=shop, medicine=medicine).first()
        if existing:
            existing.price = price
            existing.mrp = mrp
            existing.stock_status = stock_status
            existing.stock_qty = stock_qty
            existing.offer_text = offer_text
            existing.is_available = stock_status != ShopInventory.StockStatus.OUT_OF_STOCK
            existing.save()
            updated += 1
        else:
            can_add, _, limit = check_product_quota(shop)
            if not can_add:
                errors.append(
                    {
                        "row": idx,
                        "error": f"Plan product limit ({limit}) reached. Remaining rows skipped.",
                    }
                )
                break
            ShopInventory.objects.create(
                shop=shop,
                medicine=medicine,
                price=price,
                mrp=mrp,
                stock_status=stock_status,
                stock_qty=stock_qty,
                offer_text=offer_text,
                is_available=stock_status != ShopInventory.StockStatus.OUT_OF_STOCK,
            )
            created += 1

    return {"created": created, "updated": updated, "errors": errors}
