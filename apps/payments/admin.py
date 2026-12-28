from django.contrib import admin
from django.utils.html import format_html

from apps.payments.models import PaymentTransaction


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("txn_id", "shop", "plan", "gateway", "total_amount", "currency", "status", "invoice_link", "paid_at")
    list_filter = ("status", "gateway", "plan", "created_at")
    search_fields = ("txn_id", "gateway_order_id", "invoice_number", "shop__name")
    readonly_fields = ("invoice_link", "created_at", "updated_at")
    raw_id_fields = ("shop", "subscription")

    @admin.display(description="Invoice PDF")
    def invoice_link(self, obj):
        if obj.invoice_pdf:
            return format_html('<a href="{}" target="_blank">Download PDF</a>', obj.invoice_pdf.url)
        return "—"
