import random
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.accounts.models import OTPVerification


def generate_otp_code() -> str:
    if settings.DEBUG or getattr(settings, "OTP_STATIC_CODE_IN_DEBUG", None) == "123456":
        if getattr(settings, "SIMULATE_PAYMENTS", False):
            return getattr(settings, "OTP_STATIC_CODE_IN_DEBUG", "123456")
    length = getattr(settings, "OTP_LENGTH", 6)
    return "".join(str(random.randint(0, 9)) for _ in range(length))


def issue_otp(destination: str, channel: str = "phone", purpose: str = "verify", user=None) -> OTPVerification:
    """Create a fresh OTP and invalidate previous unused codes for the same destination+purpose."""
    OTPVerification.objects.filter(
        destination=destination,
        purpose=purpose,
        is_used=False,
    ).update(is_used=True)

    expiry_minutes = getattr(settings, "OTP_EXPIRY_MINUTES", 10)
    code = generate_otp_code()
    otp = OTPVerification.objects.create(
        user=user,
        destination=destination,
        channel=channel,
        purpose=purpose,
        code=code,
        expires_at=timezone.now() + timedelta(minutes=expiry_minutes),
    )

    if channel == OTPVerification.Channel.EMAIL:
        send_mail(
            subject="Your MediFind Verification Code",
            message=f"Your MediFind OTP code is {code}. It expires in {expiry_minutes} minutes.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destination],
            fail_silently=True,
        )
    # In production, integrate SMS provider (MSG91 / Twilio / SNS) here for phone OTPs.
    return otp


def verify_otp_code(destination: str, code: str, purpose: str = "verify") -> OTPVerification | None:
    """Verify an OTP code, enforcing expiry and max attempt count."""
    otp = (
        OTPVerification.objects.filter(
            destination=destination,
            purpose=purpose,
            is_used=False,
        )
        .order_by("-created_at")
        .first()
    )
    if not otp or otp.is_expired or otp.attempts >= 5:
        return None
    otp.attempts += 1
    if otp.code != code:
        otp.save(update_fields=["attempts"])
        return None
    otp.is_used = True
    otp.save(update_fields=["attempts", "is_used"])
    if otp.user and not otp.user.is_verified:
        otp.user.is_verified = True
        otp.user.save(update_fields=["is_verified"])
    return otp
