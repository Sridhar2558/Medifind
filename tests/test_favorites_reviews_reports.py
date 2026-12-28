from decimal import Decimal
import pytest

from apps.notifications.models import Notification
from apps.reviews.models import Review
from tests.conftest import auth_client
from tests.factories import InventoryFactory, MedicineFactory, PlanFactory, ShopFactory, SubscriptionFactory


@pytest.mark.django_db
class TestFavoritesReviewsReports:
    def test_favorites_and_price_drop_alert(self, customer, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        med = MedicineFactory()
        plan = PlanFactory(slug="fav-plan", max_products=None)
        SubscriptionFactory(shop=shop, plan=plan)
        inv = InventoryFactory(shop=shop, medicine=med, price=Decimal("100.00"), mrp=Decimal("120.00"))

        c_client = auth_client(customer)
        assert c_client.post("/api/v1/favorites/shops/", {"shop": shop.id}, format="json").status_code == 201
        assert c_client.post("/api/v1/favorites/medicines/", {"medicine": med.id}, format="json").status_code == 201

        # Shopkeeper drops price -> customer receives price_drop notification
        s_client = auth_client(shopkeeper)
        upd = s_client.patch(f"/api/v1/shop/inventory/{inv.id}/", {"price": "85.00"}, format="json")
        assert upd.status_code == 200
        assert Notification.objects.filter(user=customer, notification_type="price_drop").exists()

        # Shopkeeper creates offer -> customer receives new_offer notification
        off = s_client.post(
            "/api/v1/shop/offers/",
            {"title": "10% off above ₹500", "discount_pct": "10.00"},
            format="json",
        )
        assert off.status_code == 201
        assert Notification.objects.filter(user=customer, notification_type="new_offer").exists()

        # Delete favorites
        assert c_client.delete(f"/api/v1/favorites/shops/{shop.id}/").status_code == 204
        assert c_client.delete(f"/api/v1/favorites/medicines/{med.id}/").status_code == 204

    def test_review_updates_shop_rating_and_shopkeeper_reply(self, customer, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        c_client = auth_client(customer)
        r = c_client.post(
            "/api/v1/reviews/",
            {"shop": shop.id, "rating": 4, "comment": "Great service"},
            format="json",
        )
        assert r.status_code == 201
        shop.refresh_from_db()
        assert shop.review_count == 1
        assert shop.rating_avg == Decimal("4.00")

        review_id = r.data["id"]
        s_client = auth_client(shopkeeper)
        rep = s_client.post(
            f"/api/v1/shop/reviews/{review_id}/reply/",
            {"reply": "Thank you for visiting!"},
            format="json",
        )
        assert rep.status_code == 200
        assert rep.data["reply"] == "Thank you for visiting!"

    def test_report_incorrect_data(self, customer):
        shop = ShopFactory()
        med = MedicineFactory()
        client = auth_client(customer)
        resp = client.post(
            "/api/v1/reports/",
            {
                "shop": shop.id,
                "medicine": med.id,
                "issue_type": "wrong_price",
                "reported_price": "99.00",
                "comment": "Counter price was higher.",
            },
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["status"] == "open"
