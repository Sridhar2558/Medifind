from celery import shared_task

from apps.analytics.services import get_demand_insights
from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.shops.models import MedicalShop


@shared_task
def send_weekly_demand_reports() -> int:
    """Send weekly top-searched medicines insight to shops with demand_insights feature."""
    sent = 0
    shops = MedicalShop.objects.filter(status=MedicalShop.Status.APPROVED).select_related("owner")
    for shop in shops:
        sub = shop.active_subscription
        if not sub or not sub.has_feature("demand_insights"):
            continue
        top = get_demand_insights(shop, days=7, limit=5)
        if not top:
            continue
        summary = ", ".join(f"{item['query']} ({item['search_count']})" for item in top)
        notify_user(
            shop.owner,
            title=f"Weekly Demand Report: {shop.name}",
            body=f"Top searched medicines near you this week: {summary}",
            notification_type=Notification.NotificationType.SYSTEM,
            data={"shop_id": shop.id, "top_searches": top},
        )
        sent += 1
    return sent
