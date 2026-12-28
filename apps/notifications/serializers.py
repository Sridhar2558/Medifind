from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = (
            "id",
            "title",
            "body",
            "notification_type",
            "data",
            "is_read",
            "read_at",
            "push_sent",
            "created_at",
        )
        read_only_fields = fields


class BroadcastNotificationSerializer(serializers.Serializer):
    target_role = serializers.ChoiceField(
        choices=[("all", "All Users"), ("user", "Customers"), ("shopkeeper", "Shopkeepers")],
        default="all",
    )
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    data = serializers.JSONField(required=False, default=dict)
