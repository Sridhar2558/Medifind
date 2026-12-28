import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("medifind")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "expire-subscriptions-hourly": {
        "task": "apps.subscriptions.tasks.process_subscription_expirations",
        "schedule": crontab(minute=0),
    },
    "send-subscription-expiry-reminders-daily": {
        "task": "apps.subscriptions.tasks.send_expiry_reminders",
        "schedule": crontab(hour=9, minute=0),
    },
    "send-weekly-demand-reports": {
        "task": "apps.analytics.tasks.send_weekly_demand_reports",
        "schedule": crontab(day_of_week="mon", hour=8, minute=0),
    },
    "cleanup-old-otps-daily": {
        "task": "apps.accounts.tasks.cleanup_expired_otps",
        "schedule": crontab(hour=2, minute=30),
    },
}
