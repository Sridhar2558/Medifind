from django.urls import path

from apps.notifications.views import (
    AdminBroadcastNotificationView,
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
)

urlpatterns = [
    path("notifications/", NotificationListView.as_view(), name="notifications-list"),
    path("notifications/<int:pk>/read/", NotificationMarkReadView.as_view(), name="notifications-read"),
    path("notifications/read-all/", NotificationMarkAllReadView.as_view(), name="notifications-read-all"),
    path("admin/notifications/broadcast/", AdminBroadcastNotificationView.as_view(), name="admin-notifications-broadcast"),
]
