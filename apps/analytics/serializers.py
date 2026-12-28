from rest_framework import serializers

from apps.analytics.models import SearchLog


class SearchLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SearchLog
        fields = ("id", "query", "lat", "lng", "radius_km", "sort_by", "result_count", "created_at")
        read_only_fields = fields
