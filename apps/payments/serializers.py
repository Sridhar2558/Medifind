from rest_framework import serializers

from apps.payments.models import PaymentTransaction


class PaymentTransactionSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    shop_name = serializers.CharField(source="shop.name", read_only=True)

    class Meta:
        model = PaymentTransaction
        fields = (
            "id",
            "txn_id",
            "gateway",
            "gateway_order_id",
            "shop",
            "shop_name",
            "plan",
            "plan_name",
            "subscription",
            "amount",
            "tax_amount",
            "total_amount",
            "currency",
            "status",
            "invoice_number",
            "invoice_pdf",
            "paid_at",
            "created_at",
        )
        read_only_fields = fields
