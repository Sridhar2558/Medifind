from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_document_file, validate_image_file

WEEKDAY_NAMES = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


def default_weekly_timings():
    return {
        day: {"open": "08:00", "close": "22:00", "is_closed": False}
        for day in WEEKDAY_NAMES
    }


class MedicalShop(TimeStampedModel):
    """Registered physical medical shop. NOT an e-commerce store."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_shops",
    )
    name = models.CharField(max_length=255, db_index=True)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    license_no = models.CharField(max_length=100, unique=True, db_index=True)
    license_doc = models.FileField(
        upload_to="shops/licenses/%Y/%m/",
        null=True,
        blank=True,
        validators=[validate_document_file],
    )
    gst_no = models.CharField(max_length=30, blank=True)
    description = models.TextField(blank=True)

    # Location & address
    address = models.TextField()
    city = models.CharField(max_length=100, blank=True, db_index=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=12, blank=True, db_index=True)
    lat = models.FloatField(
        validators=[MinValueValidator(-90.0), MaxValueValidator(90.0)],
        db_index=True,
    )
    lng = models.FloatField(
        validators=[MinValueValidator(-180.0), MaxValueValidator(180.0)],
        db_index=True,
    )

    # Contact
    phone = models.CharField(max_length=20)
    whatsapp = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)

    # Timings
    opening_time = models.TimeField(default="08:00")
    closing_time = models.TimeField(default="22:00")
    weekly_timings = models.JSONField(default=default_weekly_timings, blank=True)
    is_manually_closed = models.BooleanField(
        default=False,
        help_text="Manual override by shopkeeper to mark shop closed immediately.",
    )

    # Visibility radius (NOT delivery; kept field name compatible with schema spec)
    delivery_radius_km = models.FloatField(
        default=5.0,
        validators=[MinValueValidator(1.0), MaxValueValidator(50.0)],
        help_text="Visibility radius in km (shop is not a delivery service).",
    )

    # Approval & trust
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    rejection_reason = models.TextField(blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_shops",
    )
    verified_at = models.DateTimeField(null=True, blank=True)

    # Cached rating aggregates
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("0.00"))
    review_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Medical Shop"
        verbose_name_plural = "Medical Shops"
        indexes = [
            models.Index(fields=["status", "lat", "lng"]),
            models.Index(fields=["city", "status"]),
            models.Index(fields=["pincode", "status"]),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.name}-{self.city}".strip("-"))[:265] or "shop"
            slug = base
            counter = 1
            while MedicalShop.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def visibility_radius_km(self) -> float:
        return self.delivery_radius_km

    @property
    def google_maps_url(self) -> str:
        return f"https://www.google.com/maps/dir/?api=1&destination={self.lat},{self.lng}"

    def is_open_now(self, at_dt=None) -> bool:
        """Compute live open/closed status respecting manual override & weekly timings."""
        if self.is_manually_closed:
            return False
        now = timezone.localtime(at_dt or timezone.now())
        day_key = WEEKDAY_NAMES[now.weekday()]
        schedule = (self.weekly_timings or {}).get(day_key)
        if schedule:
            if schedule.get("is_closed"):
                return False
            try:
                open_t = datetime.strptime(schedule["open"], "%H:%M").time()
                close_t = datetime.strptime(schedule["close"], "%H:%M").time()
            except (KeyError, ValueError, TypeError):
                open_t, close_t = self.opening_time, self.closing_time
        else:
            open_t, close_t = self.opening_time, self.closing_time

        current_t = now.time()
        if open_t <= close_t:
            return open_t <= current_t <= close_t
        # Overnight pharmacy (e.g., 20:00 to 06:00)
        return current_t >= open_t or current_t <= close_t

    @property
    def active_subscription(self):
        return (
            self.subscriptions.filter(status__in=["trial", "active", "grace"])
            .select_related("plan")
            .order_by("-end_date")
            .first()
        )

    @property
    def has_verified_badge(self) -> bool:
        sub = self.active_subscription
        if not sub or not sub.plan:
            return False
        return bool(sub.has_feature("verified_badge"))

    def __str__(self) -> str:
        return f"{self.name} ({self.get_status_display()})"


class ShopImage(TimeStampedModel):
    """Photos of a medical shop storefront/interior."""

    shop = models.ForeignKey(MedicalShop, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(
        upload_to="shops/photos/%Y/%m/",
        validators=[validate_image_file],
    )
    caption = models.CharField(max_length=200, blank=True)
    is_primary = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-is_primary", "sort_order", "id"]
        verbose_name = "Shop Image"
        verbose_name_plural = "Shop Images"

    def __str__(self) -> str:
        return f"Photo of {self.shop.name}"


class ShopStaff(TimeStampedModel):
    """Staff members granted access to a shop (plan-limited by max_staff)."""

    shop = models.ForeignKey(MedicalShop, on_delete=models.CASCADE, related_name="staff_members")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shop_memberships",
    )
    designation = models.CharField(max_length=100, default="Pharmacist")
    can_manage_inventory = models.BooleanField(default=True)
    can_manage_offers = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("shop", "user")
        verbose_name = "Shop Staff Member"
        verbose_name_plural = "Shop Staff Members"

    def __str__(self) -> str:
        return f"{self.user.email} @ {self.shop.name}"


class ShopOffer(TimeStampedModel):
    """Shop-level promotional offers (e.g., '5% off on all medicines above ₹500')."""

    shop = models.ForeignKey(MedicalShop, on_delete=models.CASCADE, related_name="offers")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    discount_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    min_order_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Minimum in-store purchase value to avail offer.",
    )
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_banner = models.BooleanField(
        default=False,
        help_text="Counted against subscription plan's max_offer_banners limit.",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Shop Offer"
        verbose_name_plural = "Shop Offers"

    @property
    def is_currently_valid(self) -> bool:
        if not self.is_active:
            return False
        now = timezone.now()
        if self.valid_from and now < self.valid_from:
            return False
        if self.valid_until and now > self.valid_until:
            return False
        return True

    def __str__(self) -> str:
        return f"{self.title} ({self.shop.name})"


class ShopInventory(TimeStampedModel):
    """Availability & pricing of a master medicine at a specific medical shop."""

    class StockStatus(models.TextChoices):
        IN_STOCK = "in", "In Stock"
        LOW_STOCK = "low", "Low Stock"
        OUT_OF_STOCK = "out", "Out of Stock"

    shop = models.ForeignKey(MedicalShop, on_delete=models.CASCADE, related_name="inventory_items")
    medicine = models.ForeignKey(
        "medicines.MedicineMaster",
        on_delete=models.CASCADE,
        related_name="shop_inventories",
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    mrp = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    discount_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    stock_status = models.CharField(
        max_length=10,
        choices=StockStatus.choices,
        default=StockStatus.IN_STOCK,
        db_index=True,
    )
    stock_qty = models.PositiveIntegerField(null=True, blank=True)
    offer_text = models.CharField(
        max_length=160,
        blank=True,
        help_text="Optional badge, e.g., 'Flat 10% off', 'Buy 2 Get 1 Free'.",
    )
    is_available = models.BooleanField(default=True, db_index=True)
    is_hidden_by_plan = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Hidden from search results when shop exceeds plan product limit.",
    )

    class Meta:
        unique_together = ("shop", "medicine")
        ordering = ["price", "id"]
        verbose_name = "Shop Inventory Item"
        verbose_name_plural = "Shop Inventory"
        indexes = [
            models.Index(fields=["medicine", "stock_status", "is_available", "is_hidden_by_plan"]),
            models.Index(fields=["shop", "is_available"]),
            models.Index(fields=["price"]),
            models.Index(fields=["-discount_pct"]),
        ]

    def save(self, *args, **kwargs):
        if self.mrp and self.price and self.mrp > 0:
            if self.price > self.mrp:
                self.mrp = self.price
            computed = ((self.mrp - self.price) / self.mrp) * Decimal("100")
            self.discount_pct = round(computed, 2)
        if self.stock_status == self.StockStatus.OUT_OF_STOCK:
            self.is_available = False
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.medicine.name} @ {self.shop.name} — ₹{self.price}"
