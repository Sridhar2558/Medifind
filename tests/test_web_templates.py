import pytest
from tests.conftest import auth_client
from tests.factories import InventoryFactory, MedicineFactory, PlanFactory, ShopFactory, SubscriptionFactory


@pytest.mark.django_db
class TestWebTemplates:
    def test_public_pages_render(self, client):
        shop = ShopFactory()
        med = MedicineFactory(name="Dolo 650")
        InventoryFactory(shop=shop, medicine=med)
        PlanFactory(slug="basic", name="Basic", price=499)

        assert client.get("/").status_code == 200
        assert client.get("/search/?q=Dolo&lat=12.9716&lng=77.5946&radius=10").status_code == 200
        assert client.get(f"/medicines/{med.id}/compare/").status_code == 200
        assert client.get(f"/shops/{shop.id}/").status_code == 200
        assert client.get("/plans/").status_code == 200
        assert client.get("/login/").status_code == 200
        assert client.get("/register/").status_code == 200

    def test_shopkeeper_portal_renders_and_toggles_open(self, client, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        plan = PlanFactory(slug="prem-web", max_products=50)
        SubscriptionFactory(shop=shop, plan=plan)
        InventoryFactory(shop=shop)

        client.force_login(shopkeeper)
        resp = client.get("/portal/")
        assert resp.status_code == 200
        assert shop.name.encode() in resp.content

        t = client.post("/portal/toggle-open/", follow=True)
        assert t.status_code == 200
        shop.refresh_from_db()
        assert shop.is_manually_closed is True
