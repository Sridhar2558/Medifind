from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import OTPVerification, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "full_name", "phone", "role", "is_verified", "is_active", "date_joined")
    list_filter = ("role", "is_verified", "is_active", "is_staff")
    search_fields = ("email", "phone", "full_name", "city", "pincode")
    ordering = ("-date_joined",)

    fieldsets = (
        ("Credentials", {"fields": ("email", "phone", "password")}),
        ("Profile", {"fields": ("full_name", "avatar", "role", "is_verified", "fcm_token")}),
        ("Location", {"fields": ("city", "pincode", "last_lat", "last_lng")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "phone", "full_name", "role", "password1", "password2", "is_verified"),
            },
        ),
    )


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ("destination", "channel", "purpose", "is_used", "attempts", "expires_at", "created_at")
    list_filter = ("channel", "purpose", "is_used")
    search_fields = ("destination",)
    readonly_fields = ("created_at",)
