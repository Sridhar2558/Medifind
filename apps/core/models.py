from django.conf import settings
from django.db import models
from django.utils.text import slugify


class TimeStampedModel(models.Model):
    """Abstract base model providing created_at / updated_at timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ContentPage(TimeStampedModel):
    """CMS entries: FAQ, Terms & Conditions, Privacy Policy, Help Articles."""

    class PageType(models.TextChoices):
        FAQ = "faq", "FAQ"
        TERMS = "terms", "Terms & Conditions"
        PRIVACY = "privacy", "Privacy Policy"
        HELP = "help", "Help Article"

    page_type = models.CharField(max_length=20, choices=PageType.choices, db_index=True)
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    body = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["page_type", "sort_order", "title"]
        verbose_name = "Content Page"
        verbose_name_plural = "CMS Content Pages"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(f"{self.page_type}-{self.title}")[:240]
            slug = base_slug
            counter = 1
            while ContentPage.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"[{self.get_page_type_display()}] {self.title}"


class ReportIncorrectData(TimeStampedModel):
    """Crowdsourced data quality reports submitted by users."""

    class IssueType(models.TextChoices):
        WRONG_PRICE = "wrong_price", "Incorrect Price"
        OUT_OF_STOCK = "out_of_stock", "Actually Out of Stock"
        WRONG_LOCATION = "wrong_location", "Wrong Shop Location"
        WRONG_TIMINGS = "wrong_timings", "Wrong Shop Timings"
        CLOSED_PERMANENTLY = "closed_permanently", "Shop Closed Permanently"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWING = "reviewing", "Under Review"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="data_reports",
    )
    shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.CASCADE,
        related_name="data_reports",
    )
    medicine = models.ForeignKey(
        "medicines.MedicineMaster",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="data_reports",
    )
    issue_type = models.CharField(max_length=30, choices=IssueType.choices, db_index=True)
    reported_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    comment = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    admin_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_reports",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Data Quality Report"
        verbose_name_plural = "Data Quality Reports"
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["shop", "status"]),
        ]

    def __str__(self) -> str:
        med = f" - {self.medicine.name}" if self.medicine_id else ""
        return f"{self.get_issue_type_display()} @ {self.shop.name}{med} ({self.status})"


class AuditLog(models.Model):
    """Immutable audit log of sensitive platform actions."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_model = models.CharField(max_length=100, blank=True, db_index=True)
    target_id = models.CharField(max_length=64, blank=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Logs"

    def __str__(self) -> str:
        actor_label = self.actor.email if self.actor_id else "system"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {actor_label}: {self.action}"
