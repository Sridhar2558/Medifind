from celery import shared_task
from django.utils import timezone

from apps.accounts.models import OTPVerification


@shared_task
def cleanup_expired_otps() -> int:
    """Remove expired or used OTP codes older than 24 hours."""
    cutoff = timezone.now() - timezone.timedelta(hours=24)
    deleted, _ = OTPVerification.objects.filter(expires_at__lt=cutoff).delete()
    return deleted
