from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """AuditLog es read-only en admin: las entries las generan signals,
    nunca debe editarse a mano."""

    list_display = (
        'created_at', 'action', 'entity_type', 'entity_label',
        'user', 'company',
    )
    list_filter = ('action', 'entity_type', 'company', 'created_at')
    search_fields = ('entity_id', 'entity_label', 'user__username')
    readonly_fields = (
        'id', 'company', 'user', 'action', 'entity_type', 'entity_id',
        'entity_label', 'changes', 'ip_address', 'created_at',
    )
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
