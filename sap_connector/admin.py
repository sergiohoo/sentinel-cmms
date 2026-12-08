from django.contrib import admin

from .models import SapConfiguration, SapEntityMapping, SapSyncError, SapSyncRun


@admin.register(SapConfiguration)
class SapConfigurationAdmin(admin.ModelAdmin):
    list_display = ('company', 'auth_type', 'sap_client', 'enabled', 'dry_run', 'updated_at')
    list_filter = ('enabled', 'dry_run', 'auth_type', 'company')
    search_fields = ('company__code', 'company__name', 'base_url')
    readonly_fields = (
        'id', 'created_at', 'updated_at',
        'last_test_at', 'last_test_status',
        'password_encrypted', 'client_secret_encrypted',
    )
    fieldsets = (
        (None, {'fields': ('id', 'company', 'enabled', 'dry_run')}),
        ('Conexión', {'fields': ('base_url', 'auth_type', 'sap_client')}),
        ('Credenciales (cifradas)', {
            'fields': ('username', 'password_encrypted', 'client_id', 'client_secret_encrypted'),
            'classes': ('collapse',),
        }),
        ('Estado', {'fields': ('last_test_at', 'last_test_status', 'created_at', 'updated_at')}),
    )


@admin.register(SapEntityMapping)
class SapEntityMappingAdmin(admin.ModelAdmin):
    list_display = (
        'company', 'sentinel_entity_type', 'sentinel_id', 'sap_id', 'last_synced_at',
    )
    list_filter = ('sentinel_entity_type', 'company')
    search_fields = ('sentinel_id', 'sap_id')
    readonly_fields = ('id', 'last_synced_at', 'data_hash')


@admin.register(SapSyncRun)
class SapSyncRunAdmin(admin.ModelAdmin):
    list_display = (
        'started_at', 'company', 'entity_type', 'direction', 'status',
        'items_processed', 'items_failed',
    )
    list_filter = ('status', 'entity_type', 'direction', 'company')
    date_hierarchy = 'started_at'
    ordering = ('-started_at',)
    readonly_fields = (
        'id', 'company', 'entity_type', 'direction', 'status',
        'started_at', 'finished_at',
        'items_processed', 'items_created', 'items_updated', 'items_failed',
        'triggered_by', 'error_summary',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(SapSyncError)
class SapSyncErrorAdmin(admin.ModelAdmin):
    list_display = ('run', 'item_external_id', 'error_code', 'retry_count')
    search_fields = ('item_external_id', 'error_code', 'error_message')
    list_filter = ('error_code',)
    readonly_fields = (
        'id', 'run', 'item_external_id', 'item_payload',
        'error_code', 'error_message', 'retry_count',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
