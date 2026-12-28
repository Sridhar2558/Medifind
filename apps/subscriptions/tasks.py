from celery import shared_task

from apps.subscriptions.services import (
    process_expiry_transitions,
    send_expiry_reminder_notifications,
)


@shared_task
def process_subscription_expirations() -> dict:
    return process_expiry_transitions()


@shared_task
def send_expiry_reminders() -> int:
    return send_expiry_reminder_notifications()
