from django.urls import path

from apps.payments.views import (
    AdminPaymentListView,
    PaymentInvoiceDownloadView,
    RazorpayWebhookView,
    ShopPaymentHistoryView,
    StripeWebhookView,
)

urlpatterns = [
    path("shop/payments/", ShopPaymentHistoryView.as_view(), name="shop-payments"),
    path("shop/payments/<str:txn_id>/invoice/", PaymentInvoiceDownloadView.as_view(), name="payment-invoice"),
    path("payments/webhooks/razorpay/", RazorpayWebhookView.as_view(), name="webhook-razorpay"),
    path("payments/webhooks/stripe/", StripeWebhookView.as_view(), name="webhook-stripe"),
    path("admin/payments/", AdminPaymentListView.as_view(), name="admin-payments"),
]
