from celery import shared_task

from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.notifications.services import notify_user


@shared_task
def broadcast_notification_task(target_role: str, title: str, body: str, data: dict | None = None) -> int:
    """Send a broadcast notification to users, shopkeepers, or everyone."""
    qs = User.objects.filter(is_active=True)
    if target_role in ("user", "shopkeeper"):
        qs = qs.filter(role=target_role)
    sent = 0
    for user in qs.iterator(chunk_size=200):
        notify_user(
            user=user,
            title=title,
            body=body,
            notification_type=Notification.NotificationType.BROADCAST,
            data=data or {},
        )
        sent += 1
    return sent
