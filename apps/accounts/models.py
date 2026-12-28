import re
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

phone_validator = RegexValidator(
    regex=r"^\+?[1-9]\d{9,14}$",
    message="Enter a valid phone number with 10 to 15 digits (optional leading +).",
)


class UserManager(BaseUserManager):
    """Custom manager using email as primary identifier."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email).lower()
        phone = extra_fields.get("phone")
        if phone:
            extra_fields["phone"] = re.sub(r"[\s\-()]", "", phone)
        extra_fields.setdefault("role", User.Role.USER)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_verified", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom User model supporting 3 platform roles (no delivery partner role)."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Super Admin"
        SHOPKEEPER = "shopkeeper", "Medical Shopkeeper"
        USER = "user", "Customer"

    email = models.EmailField(unique=True, db_index=True)
    phone = models.CharField(
        max_length=16,
        unique=True,
        null=True,
        blank=True,
        validators=[phone_validator],
        db_index=True,
    )
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.USER,
        db_index=True,
    )
    avatar = models.ImageField(upload_to="avatars/%Y/%m/", null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    fcm_token = models.CharField(max_length=512, blank=True, default="")

    # Optional saved default location for customer searches
    city = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=12, blank=True, db_index=True)
    last_lat = models.FloatField(null=True, blank=True)
    last_lng = models.FloatField(null=True, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["-date_joined"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_shopkeeper(self) -> bool:
        return self.role == self.Role.SHOPKEEPER

    def __str__(self) -> str:
        return f"{self.email} ({self.get_role_display()})"


class OTPVerification(models.Model):
    """One-time password codes for email/phone verification and login."""

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        PHONE = "phone", "Phone"

    class Purpose(models.TextChoices):
        VERIFY = "verify", "Account Verification"
        LOGIN = "login", "OTP Login"
        RESET = "reset", "Password Reset"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="otp_codes",
        null=True,
        blank=True,
    )
    destination = models.CharField(max_length=255, db_index=True)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.PHONE)
    purpose = models.CharField(max_length=15, choices=Purpose.choices, default=Purpose.VERIFY)
    code = models.CharField(max_length=10)
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "OTP Verification"
        verbose_name_plural = "OTP Verifications"
        indexes = [
            models.Index(fields=["destination", "purpose", "is_used"]),
        ]

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    def __str__(self) -> str:
        return f"OTP({self.destination}, {self.purpose}, used={self.is_used})"
