import json

from django.conf import settings
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsShopkeeper, IsSuperAdmin
from apps.payments.models import PaymentTransaction
from apps.payments.serializers import PaymentTransactionSerializer
from apps.payments.services import mark_payment_succeeded, verify_razorpay_signature


@extend_schema(tags=["Payments"])
class ShopPaymentHistoryView(generics.ListAPIView):
    """List subscription payment transactions for the authenticated shopkeeper."""

    serializer_class = PaymentTransactionSerializer
    permission_classes = [IsShopkeeper]

    def get_queryset(self):
        if self.request.user.role == "admin":
            return PaymentTransaction.objects.select_related("shop", "plan")
        return PaymentTransaction.objects.filter(
            shop__owner=self.request.user
        ).select_related("shop", "plan")


@extend_schema(tags=["Payments"])
class PaymentInvoiceDownloadView(APIView):
    """Download the PDF tax invoice for a succeeded subscription payment."""

    permission_classes = [IsShopkeeper]

    def get(self, request, txn_id):
        txn = PaymentTransaction.objects.select_related("shop", "plan").filter(txn_id=txn_id).first()
        if not txn:
            return Response({"detail": "Transaction not found."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.role != "admin" and txn.shop.owner_id != request.user.id:
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)
        if not txn.invoice_pdf:
            return Response({"detail": "Invoice not yet generated."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(
            txn.invoice_pdf.open("rb"),
            content_type="application/pdf",
            as_attachment=True,
            filename=f"{txn.invoice_number or txn.txn_id}.pdf",
        )


@extend_schema(tags=["Payments"])
class RazorpayWebhookView(APIView):
    """Webhook endpoint to verify and activate shopkeeper subscriptions via Razorpay."""

    permission_classes = [AllowAny]

    def post(self, request):
        sig = request.headers.get("X-Razorpay-Signature", "")
        if not verify_razorpay_signature(request.body, sig):
            return Response({"detail": "Invalid webhook signature."}, status=status.HTTP_400_BAD_REQUEST)

        payload = request.data if isinstance(request.data, dict) else json.loads(request.body or "{}")
        event = payload.get("event", "")
        entity = (
            payload.get("payload", {}).get("payment", {}).get("entity", {})
            if "payload" in payload
            else payload
        )
        order_id = entity.get("order_id") or payload.get("gateway_order_id")
        txn_id = entity.get("notes", {}).get("txn_id") or payload.get("txn_id")

        txn = None
        if txn_id:
            txn = PaymentTransaction.objects.filter(txn_id=txn_id).select_related("shop", "shop__owner", "plan").first()
        if not txn and order_id:
            txn = (
                PaymentTransaction.objects.filter(gateway_order_id=order_id)
                .select_related("shop", "shop__owner", "plan")
                .first()
            )
        if not txn:
            return Response({"detail": "Matching transaction not found."}, status=status.HTTP_404_NOT_FOUND)

        if event in ("payment.captured", "order.paid", "") or payload.get("status") == "succeeded":
            txn = mark_payment_succeeded(txn, raw_payload=payload)
            return Response(PaymentTransactionSerializer(txn).data)

        if event == "payment.failed":
            txn.status = PaymentTransaction.Status.FAILED
            txn.raw_payload = payload
            txn.save(update_fields=["status", "raw_payload", "updated_at"])
        return Response({"status": txn.status})


@extend_schema(tags=["Payments"])
class StripeWebhookView(APIView):
    """Webhook endpoint for Stripe subscription payments."""

    permission_classes = [AllowAny]

    def post(self, request):
        sig_header = request.headers.get("Stripe-Signature", "")
        secret = getattr(settings, "STRIPE_WEBHOOK_SECRET", "")
        if not getattr(settings, "SIMULATE_PAYMENTS", False) and secret:
            import stripe

            try:
                event = stripe.Webhook.construct_event(request.body, sig_header, secret)
            except Exception:
                return Response({"detail": "Invalid Stripe signature."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            event = request.data

        event_type = event.get("type", "")
        obj = event.get("data", {}).get("object", {})
        order_id = obj.get("id") or event.get("gateway_order_id")
        txn = (
            PaymentTransaction.objects.filter(gateway_order_id=order_id)
            .select_related("shop", "shop__owner", "plan")
            .first()
        )
        if not txn:
            return Response({"detail": "Matching transaction not found."}, status=status.HTTP_404_NOT_FOUND)

        if event_type in ("payment_intent.succeeded", "") or event.get("status") == "succeeded":
            txn = mark_payment_succeeded(txn, raw_payload=dict(event))
            return Response(PaymentTransactionSerializer(txn).data)
        if event_type == "payment_intent.payment_failed":
            txn.status = PaymentTransaction.Status.FAILED
            txn.save(update_fields=["status", "updated_at"])
        return Response({"status": txn.status})


@extend_schema(tags=["Admin"])
class AdminPaymentListView(generics.ListAPIView):
    """Super Admin view of all subscription payment transactions."""

    serializer_class = PaymentTransactionSerializer
    permission_classes = [IsSuperAdmin]
    queryset = PaymentTransaction.objects.select_related("shop", "plan")
