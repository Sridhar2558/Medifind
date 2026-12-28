"""Development settings for MediFind."""
from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])  # noqa: F405
CORS_ALLOW_ALL_ORIGINS = True
SIMULATE_PAYMENTS = env.bool("SIMULATE_PAYMENTS", default=True)  # noqa: F405
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
