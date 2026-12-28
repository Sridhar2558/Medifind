from decimal import Decimal
import pytest

from apps.analytics.models import SearchLog
from apps.core.geo import clamp_radius_km, haversine_km
from apps.shops.models import MedicalShop, ShopInventory
from tests.factories import (
    InventoryFactory,
    MedicineFactory,
    PlanFactory,
    ShopFactory,
    SubscriptionFactory,
)


@pytest.mark.django_db
class TestSearchAndCompare:
    def test_haversine_and_radius_clamp(self):
        # Indiranagar to MG Road in Bengaluru (~3.7 km)
        dist = haversine_km(12.9784, 77.6408, 12.9756, 77.6066)
        assert 3.0 < dist < 4.5
        assert clamp_radius_km(0.1) == 1.0
        assert clamp_radius_km(50.0) == 20.0
        assert clamp_radius_km(None) == 5.0

    def test_nearby_search_sort_and_exclusions(self, api_client):
        med = MedicineFactory(name="Dolo 650", generic_name="Paracetamol", brand="Micro Labs")
        near_shop = ShopFactory(lat=12.9720, lng=77.5950, rating_avg=Decimal("4.20"), review_count=5)
        mid_shop = ShopFactory(lat=12.9900, lng=77.6100, rating_avg=Decimal("4.90"), review_count=20)
        far_shop = ShopFactory(lat=13.5000, lng=78.0000)  # > 50 km away
        pending_shop = ShopFactory(lat=12.9718, lng=77.5948, status=MedicalShop.Status.PENDING)
        oos_shop = ShopFactory(lat=12.9719, lng=77.5949)
        hidden_shop = ShopFactory(lat=12.9717, lng=77.5947)

        InventoryFactory(shop=near_shop, medicine=med, price=Decimal("32.00"), mrp=Decimal("34.00"))
        InventoryFactory(shop=mid_shop, medicine=med, price=Decimal("24.00"), mrp=Decimal("34.00"))
        InventoryFactory(shop=far_shop, medicine=med, price=Decimal("10.00"), mrp=Decimal("34.00"))
        InventoryFactory(shop=pending_shop, medicine=med, price=Decimal("15.00"), mrp=Decimal("34.00"))
        InventoryFactory(shop=oos_shop, medicine=med, price=Decimal("15.00"), mrp=Decimal("34.00"), stock_status="out")
        InventoryFactory(shop=hidden_shop, medicine=med, price=Decimal("15.00"), mrp=Decimal("34.00"), is_hidden_by_plan=True)

        # Give mid_shop a Premium priority boost
        prem_plan = PlanFactory(slug="prem-search", search_priority_boost=2, features=["basic_listing", "top_placement"])
        SubscriptionFactory(shop=mid_shop, plan=prem_plan)

        # Sort by price
        r_price = api_client.get(
            "/api/v1/medicines/search/?q=Dolo&lat=12.9716&lng=77.5946&radius=10&sort=price"
        )
        assert r_price.status_code == 200
        assert r_price.data["count"] == 2
        assert r_price.data["results"][0]["shop"]["id"] == mid_shop.id
        assert r_price.data["results"][0]["price"] == 24.0
        assert r_price.data["cached"] is False

        # Second identical call hits cache
        r_cached = api_client.get(
            "/api/v1/medicines/search/?q=Dolo&lat=12.9716&lng=77.5946&radius=10&sort=price"
        )
        assert r_cached.data["cached"] is True

        # Sort by discount (mid_shop has ~29.41% vs near_shop ~5.88%)
        r_disc = api_client.get(
            "/api/v1/medicines/search/?q=Paracetamol&lat=12.9716&lng=77.5946&radius=10&sort=discount"
        )
        assert r_disc.data["results"][0]["shop"]["id"] == mid_shop.id

        # Sort by rating
        r_rating = api_client.get(
            "/api/v1/medicines/search/?q=Dolo&lat=12.9716&lng=77.5946&radius=10&sort=rating"
        )
        assert r_rating.data["results"][0]["shop"]["id"] == mid_shop.id

        # SearchLog recorded
        assert SearchLog.objects.filter(query="Dolo").exists()

    def test_compare_medicine_prices(self, api_client):
        med = MedicineFactory(name="Augmentin 625")
        s1 = ShopFactory(lat=12.9720, lng=77.5950)
        s2 = ShopFactory(lat=12.9740, lng=77.5980)
        InventoryFactory(shop=s1, medicine=med, price=Decimal("180.00"), mrp=Decimal("220.00"))
        InventoryFactory(shop=s2, medicine=med, price=Decimal("210.00"), mrp=Decimal("220.00"))

        resp = api_client.get(f"/api/v1/medicines/{med.id}/compare/?lat=12.9716&lng=77.5946&radius=5")
        assert resp.status_code == 200
        assert resp.data["shop_count"] == 2
        assert resp.data["lowest_price"] == 180.0
        assert resp.data["highest_price"] == 210.0
        assert resp.data["max_savings"] == 30.0
        assert resp.data["shops"][0]["shop"]["id"] == s1.id

    def test_suggestions_and_medicine_detail(self, api_client):
        med = MedicineFactory(name="Azithral 500", schedule_type="H")
        assert med.prescription_required is True
        s = api_client.get("/api/v1/medicines/suggestions/?q=azi")
        assert s.status_code == 200
        assert len(s.data["suggestions"]) == 1

        d = api_client.get(f"/api/v1/medicines/{med.id}/")
        assert d.status_code == 200
        assert d.data["prescription_required"] is True
