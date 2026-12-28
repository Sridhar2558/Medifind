from decimal import Decimal

from django.db import models

from apps.core.models import TimeStampedModel


class PaymentTransaction(TimeStampedModel):
    """Subscription payment transactions ONLY (Razorpay / Stripe / Manual override)."""

    class Gateway(models.TextChoices):
        RAZORPAY = "razorpay", "Razorpay"
        STRIPE = "stripe", "Stripe"
        MANUAL = "manual", "Manual / Admin Override"

    class Status(models.TextChoices):
        CREATED = "created", "Created"
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    subscription = models.ForeignKey(
        "subscriptions.ShopSubscription",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="payment_transactions",
    )
    plan = models.ForeignKey(
        "subscriptions.SubscriptionPlan",
        on_delete=models.PROTECT,
        related_name="payment_transactions",
    )
    gateway = models.CharField(
        max_length=20,
        choices=Gateway.choices,
        default=Gateway.RAZORPAY,
    )
    gateway_order_id = models.CharField(max_length=150, blank=True, db_index=True)
    txn_id = models.CharField(max_length=150, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=10, default="INR")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CREATED,
        db_index=True,
    )
    invoice_number = models.CharField(max_length=60, unique=True, null=True, blank=True)
    invoice_pdf = models.FileField(upload_to="invoices/%Y/%m/", null=True, blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Payment Transaction"
        verbose_name_plural = "Payment Transactions"
        indexes = [
            models.Index(fields=["status", "paid_at"]),
            models.Index(fields=["shop", "status"]),
        ]

    def save(self, *args, **kwargs):
        if not self.total_amount:
            self.total_amount = (self.amount or Decimal("0.00")) + (self.tax_amount or Decimal("0.00"))
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.txn_id} — {self.shop.name} — ₹{self.total_amount} ({self.status})"
