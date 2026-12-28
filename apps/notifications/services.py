import structlog
from django.conf import settings

from apps.notifications.models import Notification

logger = structlog.get_logger(__name__)

_fcm_initialized = False


def _ensure_fcm_initialized() -> bool:
    global _fcm_initialized
    if not getattr(settings, "FCM_ENABLED", False):
        return False
    if _fcm_initialized:
        return True
    cred_path = getattr(settings, "FCM_CREDENTIALS_FILE", "")
    if not cred_path:
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(cred_path))
        _fcm_initialized = True
        return True
    except Exception as exc:
        logger.warning("fcm_init_failed", error=str(exc))
        return False


def send_fcm_push(token: str, title: str, body: str, data: dict | None = None) -> bool:
    """Send push notification via Firebase Cloud Messaging if configured."""
    if not token:
        return False
    if not _ensure_fcm_initialized():
        logger.info("fcm_push_skipped", title=title)
        return False
    try:
        from firebase_admin import messaging

        msg = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data={str(k): str(v) for k, v in (data or {}).items()},
            token=token,
        )
        messaging.send(msg)
        return True
    except Exception as exc:
        logger.warning("fcm_push_failed", error=str(exc))
        return False


def notify_user(
    user,
    title: str,
    body: str,
    notification_type: str = Notification.NotificationType.SYSTEM,
    data: dict | None = None,
    send_push: bool = True,
) -> Notification:
    """Persist an in-app notification and optionally dispatch an FCM push."""
    push_sent = False
    if send_push and getattr(user, "fcm_token", ""):
        push_sent = send_fcm_push(user.fcm_token, title, body, data=data)
    return Notification.objects.create(
        user=user,
        title=title,
        body=body,
        notification_type=notification_type,
        data=data or {},
        push_sent=push_sent,
    )


def notify_price_drop(inventory_item, old_price, new_price):
    """Alert nearby users who favorited this medicine when its price drops."""
    from apps.favorites.models import FavoriteMedicine

    favs = FavoriteMedicine.objects.filter(medicine=inventory_item.medicine).select_related("user")
    title = f"Price drop: {inventory_item.medicine.name}"
    body = (
        f"Now ₹{new_price} (down from ₹{old_price}) at {inventory_item.shop.name}."
    )
    payload = {
        "shop_id": inventory_item.shop_id,
        "medicine_id": inventory_item.medicine_id,
        "old_price": str(old_price),
        "new_price": str(new_price),
    }
    count = 0
    for fav in favs:
        notify_user(
            fav.user,
            title=title,
            body=body,
            notification_type=Notification.NotificationType.PRICE_DROP,
            data=payload,
        )
        count += 1
    return count


def notify_new_shop_offer(shop_offer):
    """Alert users who favorited this shop when a new offer goes live."""
    from apps.favorites.models import FavoriteShop

    favs = FavoriteShop.objects.filter(shop=shop_offer.shop).select_related("user")
    title = f"New offer at {shop_offer.shop.name}"
    body = shop_offer.title
    payload = {"shop_id": shop_offer.shop_id, "offer_id": shop_offer.id}
    for fav in favs:
        notify_user(
            fav.user,
            title=title,
            body=body,
            notification_type=Notification.NotificationType.NEW_OFFER,
            data=payload,
        )
