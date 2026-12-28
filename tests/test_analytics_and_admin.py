import pytest
from apps.analytics.models import SearchLog, ShopViewLog
from apps.core.models import ContentPage
from apps.notifications.models import Notification
from tests.conftest import auth_client
from tests.factories import PlanFactory, ShopFactory, SubscriptionFactory


@pytest.mark.django_db
class TestAnalyticsAdminAndCMS:
    def test_analytics_feature_gated_and_demand_insights(self, shopkeeper):
        shop = ShopFactory(owner=shopkeeper, lat=12.9716, lng=77.5946)
        basic_plan = PlanFactory(slug="no-analytics", features=["basic_listing"])
        SubscriptionFactory(shop=shop, plan=basic_plan)

        s_client = auth_client(shopkeeper)
        denied = s_client.get("/api/v1/shop/analytics/")
        assert denied.status_code == 403

        prem_plan = PlanFactory(
            slug="with-demand",
            features=["basic_listing", "analytics", "demand_insights"],
        )
        SubscriptionFactory(shop=shop, plan=prem_plan)
        ShopViewLog.objects.create(shop=shop, action_type="view")
        ShopViewLog.objects.create(shop=shop, action_type="call_click")
        SearchLog.objects.create(query="Dolo 650", lat=12.9720, lng=77.5950, result_count=2)

        ok = s_client.get("/api/v1/shop/analytics/?days=30")
        assert ok.status_code == 200
        assert ok.data["profile_views"] == 1
        assert ok.data["call_clicks"] == 1
        assert len(ok.data["demand_insights"]) == 1

    def test_admin_kpis_broadcast_and_csv_export(self, admin_user, customer, shopkeeper):
        ShopFactory(owner=shopkeeper)
        a_client = auth_client(admin_user)

        kpis = a_client.get("/api/v1/admin/dashboard/kpis/")
        assert kpis.status_code == 200
        assert kpis.data["active_shops"] >= 1

        # Broadcast notification runs eagerly in test settings
        bc = a_client.post(
            "/api/v1/admin/notifications/broadcast/",
            {"target_role": "user", "title": "Hello", "body": "Welcome!"},
            format="json",
        )
        assert bc.status_code == 202
        assert Notification.objects.filter(user=customer, notification_type="broadcast").exists()

        csv_resp = a_client.get("/api/v1/admin/exports/shops.csv")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp["Content-Type"]

        # Customer denied admin KPIs
        assert auth_client(customer).get("/api/v1/admin/dashboard/kpis/").status_code == 403

    def test_cms_health_and_openapi_schema(self, api_client):
        ContentPage.objects.create(page_type="faq", title="How it works?", body="Search & visit.")
        assert api_client.get("/health/").status_code == 200
        assert api_client.get("/api/v1/cms/?type=faq").status_code == 200
        schema = api_client.get("/api/schema/")
        assert schema.status_code == 200
        assert "MediFind API" in schema.content.decode("utf-8")
