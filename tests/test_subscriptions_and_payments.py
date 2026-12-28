from datetime import timedelta
from decimal import Decimal
import pytest
from django.utils import timezone

from apps.notifications.models import Notification
from apps.payments.models import PaymentTransaction
from apps.subscriptions.models import ShopSubscription
from apps.subscriptions.services import (
    enforce_plan_product_limit,
    process_expiry_transitions,
    send_expiry_reminder_notifications,
)
from tests.conftest import auth_client
from tests.factories import (
    InventoryFactory,
    PlanFactory,
    ShopFactory,
    SubscriptionFactory,
)


@pytest.mark.django_db
class TestSubscriptionsAndPayments:
    def test_upgrade_webhook_activation_and_pdf_invoice(self, api_client, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        plan = PlanFactory(slug="standard", name="Standard", price=Decimal("999.00"))

        client = auth_client(shopkeeper)
        init = client.post(
            "/api/v1/shop/subscription/upgrade/",
            {"plan_slug": "standard", "gateway": "razorpay"},
            format="json",
        )
        assert init.status_code == 201
        txn_id = init.data["txn_id"]
        order_id = init.data["gateway_order_id"]

        # Simulate Razorpay webhook
        wh = api_client.post(
            "/api/v1/payments/webhooks/razorpay/",
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "order_id": order_id,
                            "notes": {"txn_id": txn_id},
                        }
                    }
                },
            },
            format="json",
        )
        assert wh.status_code == 200
        assert wh.data["status"] == "succeeded"
        assert wh.data["invoice_number"].startswith("MF-INV-")

        txn = PaymentTransaction.objects.get(txn_id=txn_id)
        assert bool(txn.invoice_pdf) is True
        assert shop.active_subscription.plan == plan

        # Download PDF invoice
        inv = client.get(f"/api/v1/shop/payments/{txn_id}/invoice/")
        assert inv.status_code == 200
        assert inv["Content-Type"] == "application/pdf"

    def test_grace_period_expiry_and_downgrade_hides_extra_products(self, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        plan = PlanFactory(slug="cap-plan", max_products=2)
        for _ in range(4):
            InventoryFactory(shop=shop)

        enforce_plan_product_limit(shop, plan)
        assert shop.inventory_items.filter(is_hidden_by_plan=False).count() == 2
        assert shop.inventory_items.filter(is_hidden_by_plan=True).count() == 2

        # Grace period transition
        now = timezone.now()
        sub = SubscriptionFactory(
            shop=shop,
            plan=plan,
            end_date=now - timedelta(hours=1),
            grace_until=now + timedelta(days=2),
            status=ShopSubscription.Status.ACTIVE,
        )
        res1 = process_expiry_transitions(now=now)
        assert res1["moved_to_grace"] == 1
        sub.refresh_from_db()
        assert sub.status == ShopSubscription.Status.GRACE
        assert sub.is_effective is True

        # Past grace -> expired, all items hidden (data preserved!)
        sub.grace_until = now - timedelta(minutes=1)
        sub.save()
        res2 = process_expiry_transitions(now=now)
        assert res2["moved_to_expired"] == 1
        assert shop.inventory_items.count() == 4
        assert shop.inventory_items.filter(is_hidden_by_plan=True).count() == 4

    def test_expiry_reminders_7_3_1_days(self, shopkeeper):
        shop = ShopFactory(owner=shopkeeper)
        now = timezone.now()
        sub = SubscriptionFactory(
            shop=shop,
            end_date=now + timedelta(days=3, hours=2),
            status=ShopSubscription.Status.ACTIVE,
        )
        sent = send_expiry_reminder_notifications(now=now)
        assert sent == 1
        sub.refresh_from_db()
        assert sub.last_reminder_stage == 3
        assert Notification.objects.filter(user=shopkeeper, notification_type="subscription").exists()
