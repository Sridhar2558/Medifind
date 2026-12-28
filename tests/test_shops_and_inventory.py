from decimal import Decimal
import io
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.shops.models import MedicalShop, ShopInventory
from tests.conftest import auth_client
from tests.factories import MedicineFactory, PlanFactory, ShopFactory, SubscriptionFactory


@pytest.mark.django_db
class TestShopsAndInventory:
    def test_shop_register_and_admin_approval_starts_trial(self, shopkeeper, admin_user):
        s_client = auth_client(shopkeeper)
        reg = s_client.post(
            "/api/v1/shop/register/",
            {
                "name": "Apex Medicals",
                "license_no": "KA-NEW-101",
                "address": "Indiranagar 100ft Rd",
                "city": "Bengaluru",
                "pincode": "560038",
                "lat": 12.9784,
                "lng": 77.6408,
                "phone": "+919876500001",
            },
            format="json",
        )
        assert reg.status_code == 201
        shop_id = reg.data["id"]
        assert reg.data["status"] == "pending"

        # Approve via Super Admin
        a_client = auth_client(admin_user)
        app_resp = a_client.post(f"/api/v1/admin/shops/{shop_id}/approve/", {"reason": "Verified"}, format="json")
        assert app_resp.status_code == 200
        assert app_resp.data["status"] == "approved"

        shop = MedicalShop.objects.get(pk=shop_id)
        assert shop.active_subscription is not None
        assert shop.active_subscription.status == "trial"

    def test_toggle_open_closed_and_track_clicks(self, api_client, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        s_client = auth_client(shopkeeper)

        r = s_client.patch("/api/v1/shop/toggle-open/", {"is_manually_closed": True}, format="json")
        assert r.status_code == 200
        assert r.data["is_open"] is False

        t = api_client.post(f"/api/v1/shops/{shop.id}/track/", {"action_type": "direction_click"}, format="json")
        assert t.status_code == 200
        assert t.data["tracked"] is True

    def test_inventory_crud_and_product_quota_limit(self, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        small_plan = PlanFactory(slug="tiny", max_products=1, features=["basic_listing"])
        SubscriptionFactory(shop=shop, plan=small_plan)
        med1 = MedicineFactory(name="Med One")
        med2 = MedicineFactory(name="Med Two")

        client = auth_client(shopkeeper)
        r1 = client.post(
            "/api/v1/shop/inventory/",
            {"medicine": med1.id, "price": "80.00", "mrp": "100.00", "stock_status": "in"},
            format="json",
        )
        assert r1.status_code == 201
        assert Decimal(r1.data["discount_pct"]) == Decimal("20.00")

        r2 = client.post(
            "/api/v1/shop/inventory/",
            {"medicine": med2.id, "price": "50.00", "mrp": "60.00", "stock_status": "in"},
            format="json",
        )
        assert r2.status_code == 403
        assert r2.data["upgrade_required"] is True

    def test_bulk_import_feature_gated_and_csv_works(self, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        basic_plan = PlanFactory(slug="basic-no-bulk", max_products=100, features=["basic_listing"])
        SubscriptionFactory(shop=shop, plan=basic_plan)

        csv_bytes = (
            "name,brand,generic_name,composition,category,price,mrp,stock_status,stock_qty\n"
            "Crocin 500,GSK,Paracetamol,Paracetamol 500mg,Pain,18.00,22.00,in,30\n"
            "Shelcal 500,Torrent,Calcium,Calcium 500mg,Vitamins,115.00,140.00,low,5\n"
        ).encode("utf-8")
        client = auth_client(shopkeeper)

        denied = client.post(
            "/api/v1/shop/inventory/bulk-import/",
            {"file": SimpleUploadedFile("inv.csv", csv_bytes, content_type="text/csv")},
            format="multipart",
        )
        assert denied.status_code == 403

        prem_plan = PlanFactory(slug="prem-bulk", max_products=None, features=["basic_listing", "bulk_import"])
        SubscriptionFactory(shop=shop, plan=prem_plan)
        ok = client.post(
            "/api/v1/shop/inventory/bulk-import/",
            {"file": SimpleUploadedFile("inv.csv", csv_bytes, content_type="text/csv")},
            format="multipart",
        )
        assert ok.status_code == 200
        assert ok.data["created"] == 2
        assert ShopInventory.objects.filter(shop=shop).count() == 2
