from django.urls import path

from .views import (
    notification_mark_all_read,
    notification_mark_read,
    notifications_list,
)

urlpatterns = [
    path('notifications/', notifications_list, name='notifications-list'),
    path('notifications/mark-all-read/', notification_mark_all_read,
         name='notifications-mark-all-read'),
    path('notifications/<uuid:pk>/mark-read/', notification_mark_read,
         name='notifications-mark-read'),
]
