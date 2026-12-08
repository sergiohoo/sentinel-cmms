"""Serializers for the notifications endpoints (Sub-A4)."""
from __future__ import annotations

from rest_framework import serializers

from .models import Notification


class NotificationReadSerializer(serializers.ModelSerializer):
    related_work_order_id = serializers.SerializerMethodField()
    related_proposal_id = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = (
            'id', 'kind', 'title', 'body', 'link',
            'is_read', 'created_at', 'read_at',
            'related_work_order_id', 'related_proposal_id',
        )

    def get_related_work_order_id(self, obj):
        return str(obj.related_work_order_id) if obj.related_work_order_id else None

    def get_related_proposal_id(self, obj):
        return str(obj.related_proposal_id) if obj.related_proposal_id else None
