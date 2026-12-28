from django.db import models
from django.utils.text import slugify

from apps.core.models import TimeStampedModel
from config import settings

from django.conf import settings
class TherapeuticCategory(TimeStampedModel):
    """Therapeutic class / medicine category hierarchy."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subcategories",
    )
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Therapeutic Category"
        verbose_name_plural = "Therapeutic Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:135]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class MedicineMaster(TimeStampedModel):
    """Global master catalog of medicines managed by Super Admin."""

    class ScheduleType(models.TextChoices):
        OTC = "OTC", "Over the Counter"
        H = "H", "Schedule H"
        H1 = "H1", "Schedule H1"
        X = "X", "Schedule X"

    name = models.CharField(max_length=255, db_index=True)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    generic_name = models.CharField(max_length=255, blank=True, db_index=True)
    brand = models.CharField(max_length=150, blank=True, db_index=True)
    composition = models.CharField(max_length=500, blank=True, db_index=True)
    category = models.ForeignKey(
        TherapeuticCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medicines",
    )
    dosage_form = models.CharField(max_length=100, blank=True, help_text="e.g., Tablet, Syrup, Capsule")
    strength = models.CharField(max_length=100, blank=True, help_text="e.g., 500mg, 10ml")
    pack_size = models.CharField(max_length=100, blank=True, help_text="e.g., Strip of 10 tablets")
    manufacturer = models.CharField(max_length=200, blank=True)
    image = models.ImageField(upload_to="medicines/%Y/%m/", null=True, blank=True)
    prescription_required = models.BooleanField(default=False, db_index=True)
    schedule_type = models.CharField(
        max_length=5,
        choices=ScheduleType.choices,
        default=ScheduleType.OTC,
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medicines_added",
        help_text="Shopkeeper who added this medicine (null if seeded by admin).",
    )
    added_by_shop = models.ForeignKey(
        "shops.MedicalShop",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medicines_added",
        help_text="Shop through which this medicine was added.",
    )
    is_shopkeeper_added = models.BooleanField(default=False, db_index=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name", "brand"]
        verbose_name = "Medicine (Master)"
        verbose_name_plural = "Medicines Master Catalog"
        indexes = [
            models.Index(fields=["name", "is_active"]),
            models.Index(fields=["generic_name", "brand"]),
            models.Index(fields=["added_by_shop", "is_active"]),  # new
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.name}-{self.brand}-{self.strength}".strip("-"))[:265]
            if not base:
                base = "medicine"
            slug = base
            counter = 1
            while MedicineMaster.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        if self.schedule_type in (self.ScheduleType.H, self.ScheduleType.H1, self.ScheduleType.X):
            self.prescription_required = True
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        brand_part = f" ({self.brand})" if self.brand else ""
        return f"{self.name}{brand_part}"


class MedicineImage(TimeStampedModel):
    """Additional images for a medicine in the master catalog."""

    medicine = models.ForeignKey(
        MedicineMaster,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="medicines/gallery/%Y/%m/")
    alt_text = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "Medicine Image"
        verbose_name_plural = "Medicine Images"

    def __str__(self) -> str:
        return f"Image for {self.medicine.name}"
