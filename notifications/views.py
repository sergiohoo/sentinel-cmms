"""Notification list + mark-read endpoints (Sub-A4).

  GET   /api/v1/notifications/?unread=1
  POST  /api/v1/notifications/<id>/mark-read/
  POST  /api/v1/notifications/mark-all-read/
"""
from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess

from .models import Notification
from .serializers import NotificationReadSerializer


def _user_qs(user):
    return Notification.objects.filter(recipient=user, company=user.company)


@extend_schema(
    description='List notifications for the authenticated user (newest first).',
    responses={200: dict},
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def notifications_list(request):
    qs = _user_qs(request.user)
    unread_only = request.query_params.get('unread') in ('1', 'true', 'True')
    if unread_only:
        qs = qs.filter(is_read=False)
    limit = int(request.query_params.get('limit') or 50)
    limit = max(1, min(limit, 200))
    rows = list(qs[:limit])
    return Response(
        {
            'results': NotificationReadSerializer(rows, many=True).data,
            'unread_count': _user_qs(request.user).filter(is_read=False).count(),
        },
        status=http_status.HTTP_200_OK,
    )


@extend_schema(
    description='Mark a single notification as read.',
    responses={200: dict, 404: dict},
)
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def notification_mark_read(request, pk):
    notif = _user_qs(request.user).filter(pk=pk).first()
    if not notif:
        return Response({'detail': 'Not found.'}, status=http_status.HTTP_404_NOT_FOUND)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=['is_read', 'read_at'])
    return Response(NotificationReadSerializer(notif).data, status=http_status.HTTP_200_OK)


@extend_schema(
    description='Mark all notifications of the authenticated user as read.',
    responses={200: dict},
)
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def notification_mark_all_read(request):
    now = timezone.now()
    updated = _user_qs(request.user).filter(is_read=False).update(
        is_read=True, read_at=now,
    )
    return Response({'updated': updated}, status=http_status.HTTP_200_OK)
