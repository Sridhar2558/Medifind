"""Payment gateway adapters (Razorpay / Stripe) + PDF invoice generator (ONLY for subscriptions)."""
import hashlib
import hmac
import io
import uuid
from decimal import Decimal

import structlog
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.payments.models import PaymentTransaction
from apps.subscriptions.services import activate_subscription

logger = structlog.get_logger(__name__)

GST_RATE = Decimal("0.18")  # 18% GST on SaaS subscription invoices


def generate_invoice_number() -> str:
    now = timezone.now()
    short = uuid.uuid4().hex[:6].upper()
    return f"MF-INV-{now:%Y%m}-{short}"


def generate_invoice_pdf(txn: PaymentTransaction) -> ContentFile:
    """Generate a clean tax invoice PDF for a succeeded subscription payment."""
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 60
    p.setFont("Helvetica-Bold", 20)
    p.drawString(50, y, "MediFind")
    p.setFont("Helvetica", 10)
    p.drawString(50, y - 18, "Subscription Tax Invoice (NOT a medicine sale)")

    p.setFont("Helvetica-Bold", 12)
    p.drawRightString(width - 50, y, f"Invoice #: {txn.invoice_number or 'PENDING'}")
    p.setFont("Helvetica", 10)
    paid_str = txn.paid_at.strftime("%d %b %Y %H:%M") if txn.paid_at else "Unpaid"
    p.drawRightString(width - 50, y - 16, f"Date: {paid_str}")
    p.drawRightString(width - 50, y - 32, f"Status: {txn.status.upper()}")

    y -= 70
    p.line(50, y, width - 50, y)
    y -= 24

    p.setFont("Helvetica-Bold", 11)
    p.drawString(50, y, "Billed To:")
    p.setFont("Helvetica", 10)
    p.drawString(50, y - 16, txn.shop.name)
    p.drawString(50, y - 30, f"License: {txn.shop.license_no}")
    if txn.shop.gst_no:
        p.drawString(50, y - 44, f"GSTIN: {txn.shop.gst_no}")
    p.drawString(50, y - 58, txn.shop.address[:90])

    y -= 95
    p.setFont("Helvetica-Bold", 11)
    p.drawString(50, y, "Description")
    p.drawRightString(width - 50, y, f"Amount ({txn.currency})")
    p.line(50, y - 6, width - 50, y - 6)

    y -= 26
    p.setFont("Helvetica", 10)
    p.drawString(50, y, f"MediFind {txn.plan.name} Subscription ({txn.plan.duration_days} days)")
    p.drawRightString(width - 50, y, f"{txn.amount:.2f}")

    y -= 20
    p.drawString(50, y, "GST (18%)")
    p.drawRightString(width - 50, y, f"{txn.tax_amount:.2f}")

    y -= 10
    p.line(50, y, width - 50, y)
    y -= 20
    p.setFont("Helvetica-Bold", 11)
    p.drawString(50, y, "Total Paid")
    p.drawRightString(width - 50, y, f"{txn.currency} {txn.total_amount:.2f}")

    y -= 45
    p.setFont("Helvetica", 9)
    p.drawString(50, y, f"Transaction ID: {txn.txn_id} | Gateway: {txn.gateway.upper()}")
    p.drawString(50, y - 14, "Note: MediFind is a medicine discovery platform. This invoice covers software subscription only.")

    p.showPage()
    p.save()
    buffer.seek(0)
    filename = f"{txn.invoice_number or txn.txn_id}.pdf"
    return ContentFile(buffer.read(), name=filename)


def initiate_subscription_payment(shop, plan, gateway: str = "razorpay") -> dict:
    """Create a PaymentTransaction and corresponding Razorpay/Stripe order (or simulated order)."""
    amount = Decimal(plan.price)
    tax = round(amount * GST_RATE, 2)
    total = amount + tax
    txn_id = f"txn_{uuid.uuid4().hex[:16]}"
    gateway_order_id = f"order_{uuid.uuid4().hex[:14]}"

    if not getattr(settings, "SIMULATE_PAYMENTS", True):
        if gateway == "razorpay" and settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
            import razorpay

            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            order = client.order.create(
                {
                    "amount": int(total * 100),  # paise
                    "currency": plan.currency,
                    "receipt": txn_id,
                    "notes": {"shop_id": str(shop.id), "plan_slug": plan.slug},
                }
            )
            gateway_order_id = order["id"]
        elif gateway == "stripe" and settings.STRIPE_SECRET_KEY:
            import stripe

            stripe.api_key = settings.STRIPE_SECRET_KEY
            intent = stripe.PaymentIntent.create(
                amount=int(total * 100),
                currency=plan.currency.lower(),
                metadata={"shop_id": str(shop.id), "plan_slug": plan.slug, "txn_id": txn_id},
            )
            gateway_order_id = intent["id"]

    txn = PaymentTransaction.objects.create(
        shop=shop,
        plan=plan,
        gateway=gateway,
        gateway_order_id=gateway_order_id,
        txn_id=txn_id,
        amount=amount,
        tax_amount=tax,
        total_amount=total,
        currency=plan.currency,
        status=PaymentTransaction.Status.CREATED,
    )

    return {
        "txn_id": txn.txn_id,
        "gateway": gateway,
        "gateway_order_id": gateway_order_id,
        "amount": str(txn.amount),
        "tax_amount": str(txn.tax_amount),
        "total_amount": str(txn.total_amount),
        "currency": txn.currency,
        "plan": plan.slug,
        "simulated": bool(getattr(settings, "SIMULATE_PAYMENTS", True)),
        "razorpay_key_id": settings.RAZORPAY_KEY_ID if gateway == "razorpay" else None,
    }


def verify_razorpay_signature(body: bytes, signature: str) -> bool:
    secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
    if not secret:
        return bool(getattr(settings, "SIMULATE_PAYMENTS", False))
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


@transaction.atomic
def mark_payment_succeeded(txn: PaymentTransaction, raw_payload: dict | None = None) -> PaymentTransaction:
    """Idempotently finalize a succeeded payment, activate subscription, and generate PDF invoice."""
    if txn.status == PaymentTransaction.Status.SUCCEEDED and txn.subscription_id:
        return txn

    txn.status = PaymentTransaction.Status.SUCCEEDED
    txn.paid_at = timezone.now()
    if not txn.invoice_number:
        txn.invoice_number = generate_invoice_number()
    if raw_payload:
        txn.raw_payload = raw_payload

    sub = activate_subscription(
        shop=txn.shop,
        plan=txn.plan,
        payment_id=txn.txn_id,
    )
    txn.subscription = sub
    pdf_file = generate_invoice_pdf(txn)
    txn.invoice_pdf.save(pdf_file.name, pdf_file, save=False)
    txn.save()

    notify_user(
        txn.shop.owner,
        title=f"Subscription Activated: {txn.plan.name}",
        body=(
            f"Payment of ₹{txn.total_amount} received for {txn.shop.name}. "
            f"Valid until {sub.end_date:%d %b %Y}. Invoice #{txn.invoice_number}."
        ),
        notification_type=Notification.NotificationType.SUBSCRIPTION,
        data={
            "shop_id": txn.shop_id,
            "subscription_id": sub.id,
            "txn_id": txn.txn_id,
            "invoice_number": txn.invoice_number,
        },
    )
    return txn
