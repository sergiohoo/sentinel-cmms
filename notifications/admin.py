from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('kind', 'recipient', 'company', 'is_read', 'created_at')
    list_filter = ('kind', 'is_read', 'company')
    search_fields = ('title', 'body', 'recipient__username')
    readonly_fields = ('created_at', 'read_at')
    raw_id_fields = ('recipient', 'related_work_order', 'related_proposal')
