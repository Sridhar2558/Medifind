from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.audit import log_audit
from apps.core.permissions import IsSuperAdmin
from apps.notifications.models import Notification
from apps.notifications.serializers import BroadcastNotificationSerializer, NotificationSerializer
from apps.notifications.tasks import broadcast_notification_task


@extend_schema(tags=["Notifications"])
class NotificationListView(generics.ListAPIView):
    """List notifications for the authenticated user."""

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


@extend_schema(tags=["Notifications"])
class NotificationMarkReadView(APIView):
    """Mark a single notification as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notif = Notification.objects.filter(pk=pk, user=request.user).first()
        if not notif:
            return Response({"detail": "Notification not found."}, status=status.HTTP_404_NOT_FOUND)
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at"])
        return Response(NotificationSerializer(notif).data)


@extend_schema(tags=["Notifications"])
class NotificationMarkAllReadView(APIView):
    """Mark all unread notifications as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(user=request.user, is_read=False).update(
            is_read=True, read_at=timezone.now()
        )
        return Response({"marked_read": updated})


@extend_schema(tags=["Admin"])
class AdminBroadcastNotificationView(APIView):
    """Super Admin endpoint to broadcast push + in-app notifications to users or shopkeepers."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(request=BroadcastNotificationSerializer)
    def post(self, request):
        serializer = BroadcastNotificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        result = broadcast_notification_task.delay(
            target_role=payload["target_role"],
            title=payload["title"],
            body=payload["body"],
            data=payload.get("data", {}),
        )
        log_audit(
            request.user,
            "notification.broadcast",
            description=f"Broadcast '{payload['title']}' to {payload['target_role']}",
            request=request,
        )
        qs = User.objects.filter(is_active=True)
        if payload["target_role"] != "all":
            qs = qs.filter(role=payload["target_role"])
        return Response(
            {
                "detail": "Broadcast queued.",
                "target_role": payload["target_role"],
                "recipient_count": qs.count(),
                "task_id": getattr(result, "id", None),
            },
            status=status.HTTP_202_ACCEPTED,
        )
