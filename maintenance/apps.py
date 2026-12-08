from django.apps import AppConfig


class MaintenanceConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'maintenance'

    def ready(self):
        from core.audit import register_audit_model
        from core.sync_tombstones import register_tombstoned_model
        from .models import (
            AutomationToken,
            AutomationWebhook,
            CauseCode,
            FailureCode,
            PlanProcedure,
            PlanningProposal,
            RemedyCode,
            WorkOrderProcedureSnapshot,
        )
        register_tombstoned_model(FailureCode)
        register_tombstoned_model(CauseCode)
        register_tombstoned_model(RemedyCode)
        # Etapa PLAN — audit semantic mutations on proposals + automation
        # tokens/webhooks (rare, sensitive — same rationale as ScadaIngestionToken).
        # Notification is intentionally NOT audited (high frequency).
        register_audit_model(PlanningProposal)
        register_audit_model(AutomationToken)
        register_audit_model(AutomationWebhook)
        # Phase 2 Bloque 2.A — through model linking plans to reusable
        # procedures. Mutation rate is low (one row per (plan, procedure)
        # pair, edited by planners), so signal-based audit is fine.
        register_audit_model(PlanProcedure)
        # Phase 2 Bloque 2.A.2 — snapshot tied to OT emission and explicit
        # regeneration. Mutation rate matches WO emission (low) and the
        # regeneration_reason is the audit-relevant field on UPDATE.
        register_audit_model(WorkOrderProcedureSnapshot)
