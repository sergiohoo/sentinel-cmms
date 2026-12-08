from django.contrib import admin

from .models import AutomationToken, AutomationWebhook, PlanningProposal


@admin.register(PlanningProposal)
class PlanningProposalAdmin(admin.ModelAdmin):
    list_display = ('work_order', 'source', 'status', 'created_by', 'created_at', 'expires_at')
    list_filter = ('source', 'status', 'company')
    search_fields = ('work_order__number', 'rationale', 'decision_notes')
    readonly_fields = ('created_at', 'updated_at', 'decided_at')
    raw_id_fields = (
        'work_order', 'proposed_assigned_to', 'created_by', 'decided_by',
    )
    filter_horizontal = ('proposed_assigned_crew',)


@admin.register(AutomationToken)
class AutomationTokenAdmin(admin.ModelAdmin):
    list_display = ('name', 'company', 'is_active', 'created_at', 'last_used_at')
    list_filter = ('is_active', 'company')
    search_fields = ('name', 'company__code')
    readonly_fields = ('token', 'created_at', 'updated_at', 'last_used_at')


@admin.register(AutomationWebhook)
class AutomationWebhookAdmin(admin.ModelAdmin):
    list_display = ('name', 'company', 'url', 'is_active', 'created_at')
    list_filter = ('is_active', 'company')
    search_fields = ('name', 'url', 'company__code')
    readonly_fields = ('created_at', 'updated_at')
