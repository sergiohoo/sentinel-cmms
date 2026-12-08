import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class MaintenanceType(models.TextChoices):
    PM_TIME = 'PM_TIME', 'Preventive - Time-based'
    PM_USAGE = 'PM_USAGE', 'Preventive - Usage-based'
    PM_CONDITION = 'PM_CONDITION', 'Preventive - Condition-based'
    CM_PLANNED = 'CM_PLANNED', 'Corrective - Planned'
    CM_EMERGENCY = 'CM_EMERGENCY', 'Corrective - Emergency'
    PDM = 'PDM', 'Predictive'
    IMPROVEMENT = 'IMPROVEMENT', 'Improvement'


# ---------------------------------------------------------------------------
# Failure / Cause / Remedy codes
# ---------------------------------------------------------------------------

class FailureCode(models.Model):
    class Category(models.TextChoices):
        MECHANICAL = 'MECHANICAL', 'Mechanical'
        ELECTRICAL = 'ELECTRICAL', 'Electrical'
        INSTRUMENTATION = 'INSTRUMENTATION', 'Instrumentation'
        STRUCTURAL = 'STRUCTURAL', 'Structural'
        PROCESS = 'PROCESS', 'Process'
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='failure_codes')
    code = models.CharField(max_length=20)
    description = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_failure_code'
        unique_together = [('company', 'code')]

    def __str__(self):
        return f'{self.code} - {self.description}'


class CauseCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='cause_codes')
    code = models.CharField(max_length=20)
    description = models.CharField(max_length=200)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_cause_code'
        unique_together = [('company', 'code')]

    def __str__(self):
        return f'{self.code} - {self.description}'


class RemedyCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='remedy_codes')
    code = models.CharField(max_length=20)
    description = models.CharField(max_length=200)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_remedy_code'
        unique_together = [('company', 'code')]

    def __str__(self):
        return f'{self.code} - {self.description}'


# ---------------------------------------------------------------------------
# Maintenance Plans, Triggers, Procedures, Checklists
# ---------------------------------------------------------------------------

class MaintenancePlan(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='maintenance_plans')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    description = models.TextField(null=True, blank=True)
    maintenance_type = models.CharField(max_length=20, choices=MaintenanceType.choices)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='created_plans',
    )
    # M2M reusable procedures via PlanProcedure (Phase 2 Bloque 2.A,
    # decisión 3). El related_name reverso ``plan_procedures`` en
    # ``PlanProcedure`` (no este M2M) sigue exponiendo las through-rows
    # con ``order`` y ``frequency_override``.
    procedures = models.ManyToManyField(
        'MaintenanceProcedure',
        through='PlanProcedure',
        related_name='plans',
        blank=True,
    )

    class Meta:
        db_table = 'maintenance_plan'
        ordering = ['code']
        unique_together = [('company', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class MaintenancePlanEquipment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(MaintenancePlan, on_delete=models.CASCADE, related_name='plan_equipment')
    equipment = models.ForeignKey(
        'assets.Equipment', on_delete=models.CASCADE, related_name='maintenance_plans',
    )

    class Meta:
        db_table = 'maintenance_plan_equipment'
        unique_together = [('plan', 'equipment')]

    def __str__(self):
        return f'{self.plan.code} → {self.equipment.code}'


class MaintenanceTrigger(models.Model):
    class TriggerType(models.TextChoices):
        CALENDAR = 'CALENDAR', 'Calendar'
        METER = 'METER', 'Meter'
        CONDITION = 'CONDITION', 'Condition'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(MaintenancePlan, on_delete=models.CASCADE, related_name='triggers')
    trigger_type = models.CharField(max_length=20, choices=TriggerType.choices)
    # Calendar-based
    interval_days = models.IntegerField(null=True, blank=True)
    cron_expression = models.CharField(max_length=100, null=True, blank=True)
    # Meter-based
    meter_type = models.CharField(max_length=50, null=True, blank=True)
    meter_interval = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Condition-based
    condition_parameter = models.CharField(max_length=100, null=True, blank=True)
    condition_operator = models.CharField(max_length=5, null=True, blank=True)
    condition_threshold = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Tolerance
    tolerance_before = models.IntegerField(default=3)
    tolerance_after = models.IntegerField(default=3)
    # Tracking
    last_triggered = models.DateTimeField(null=True, blank=True)
    next_due = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'maintenance_trigger'

    def __str__(self):
        return f'{self.plan.code} - {self.get_trigger_type_display()}'


class MaintenanceProcedure(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Phase 2 Bloque 2.A.6.a — direct company FK (multi-tenant scope).
    # The legacy ``plan`` FK was dropped in 2.A.6.c (migración 0016);
    # plan ↔ procedure association vive en ``PlanProcedure`` (M2M).
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE,
        related_name='maintenance_procedures',
    )
    name = models.CharField(max_length=200)
    estimated_duration_minutes = models.IntegerField()
    required_specialties = models.ManyToManyField(
        'accounts.Specialty', blank=True, related_name='procedures',
    )
    required_personnel_count = models.IntegerField(default=1)
    safety_permits = models.JSONField(default=list, blank=True)
    required_ppe = models.JSONField(default=list, blank=True)
    required_tools = models.TextField(null=True, blank=True)
    version = models.IntegerField(default=1)

    class Meta:
        db_table = 'maintenance_procedure'
        ordering = ['name']

    def __str__(self):
        return f'{self.name} (v{self.version})'


class PlanProcedure(models.Model):
    """Through model for the MaintenancePlan ↔ MaintenanceProcedure M2M.

    Lets the same procedure be reused across multiple plans with
    plan-specific ordering and an optional frequency override that
    deviates from the plan's trigger frequency. Decision 3 of
    docs/REFACTORING-PLAN.md (Bloque 2.A).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(
        MaintenancePlan, on_delete=models.CASCADE, related_name='plan_procedures',
    )
    procedure = models.ForeignKey(
        MaintenanceProcedure, on_delete=models.CASCADE, related_name='plan_procedures',
    )
    order = models.IntegerField(default=0)
    frequency_override = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_plan_procedure'
        unique_together = [('plan', 'procedure')]
        ordering = ['plan', 'order']

    def __str__(self):
        return f'{self.plan.code} ↔ {self.procedure.name} (order={self.order})'


class ChecklistTemplate(models.Model):
    class StepType(models.TextChoices):
        CHECK = 'CHECK', 'Check (Yes/No)'
        MEASUREMENT = 'MEASUREMENT', 'Measurement'
        PHOTO = 'PHOTO', 'Photo'
        TEXT = 'TEXT', 'Text'
        SELECTION = 'SELECTION', 'Selection'
        TORQUE = 'TORQUE', 'Torque'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    procedure = models.ForeignKey(
        MaintenanceProcedure, on_delete=models.CASCADE, related_name='checklist_items',
    )
    order = models.IntegerField()
    description = models.TextField()
    step_type = models.CharField(max_length=20, choices=StepType.choices)
    min_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=30, null=True, blank=True)
    options = models.JSONField(null=True, blank=True)
    is_required = models.BooleanField(default=True)
    safety_note = models.TextField(null=True, blank=True)
    reference_photo = models.ImageField(
        upload_to='checklists/reference/', null=True, blank=True,
    )
    # Module 4: Dependencies & Sub-tasks
    depends_on = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='dependents',
    )
    can_generate_work_order = models.BooleanField(default=False)
    wo_generation_condition = models.CharField(
        max_length=20, null=True, blank=True,
        choices=[('OUT_OF_SPEC', 'Out of spec'), ('FAILED_CHECK', 'Failed check'), ('ALWAYS', 'Always'), ('MANUAL', 'Manual')],
    )
    wo_template_title = models.CharField(max_length=200, null=True, blank=True)
    wo_template_priority = models.CharField(max_length=20, null=True, blank=True)
    wo_template_type = models.CharField(max_length=20, null=True, blank=True)
    estimated_duration_minutes = models.IntegerField(null=True, blank=True)
    group_name = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = 'maintenance_checklist_template'
        ordering = ['procedure', 'order']

    def __str__(self):
        return f'#{self.order} - {self.description[:60]}'


# ---------------------------------------------------------------------------
# Work Orders
# ---------------------------------------------------------------------------

class WorkOrder(models.Model):
    class Priority(models.TextChoices):
        CRITICAL = 'CRITICAL', 'Critical'
        HIGH = 'HIGH', 'High'
        MEDIUM = 'MEDIUM', 'Medium'
        LOW = 'LOW', 'Low'

    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        PLANNED = 'PLANNED', 'Planned'
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        ON_HOLD = 'ON_HOLD', 'On Hold'
        COMPLETED = 'COMPLETED', 'Completed'
        VERIFIED = 'VERIFIED', 'Verified'
        CLOSED = 'CLOSED', 'Closed'
        RESCHEDULED = 'RESCHEDULED', 'Rescheduled'
        CANCELLED = 'CANCELLED', 'Cancelled'

    VALID_TRANSITIONS = {
        'REQUESTED': ['PLANNED', 'CANCELLED'],
        'PLANNED': ['SCHEDULED', 'CANCELLED'],
        'SCHEDULED': ['IN_PROGRESS', 'RESCHEDULED', 'CANCELLED'],
        'IN_PROGRESS': ['ON_HOLD', 'COMPLETED'],
        'ON_HOLD': ['IN_PROGRESS', 'RESCHEDULED', 'CANCELLED'],
        'COMPLETED': ['VERIFIED', 'IN_PROGRESS'],
        'VERIFIED': ['CLOSED', 'IN_PROGRESS'],
        'RESCHEDULED': ['SCHEDULED', 'CANCELLED'],
        'CLOSED': [],
        'CANCELLED': [],
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=20, unique=True)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='work_orders')
    division = models.ForeignKey('core.Division', on_delete=models.CASCADE, related_name='work_orders')
    equipment = models.ForeignKey(
        'assets.Equipment', on_delete=models.CASCADE, related_name='work_orders',
    )
    component = models.ForeignKey(
        'assets.Component', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    plan = models.ForeignKey(
        MaintenancePlan, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    procedure = models.ForeignKey(
        MaintenanceProcedure, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    maintenance_type = models.CharField(max_length=20, choices=MaintenanceType.choices)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    title = models.CharField(max_length=300)
    description = models.TextField()
    # Execution window
    window_start = models.DateTimeField()
    window_ideal = models.DateTimeField()
    window_end = models.DateTimeField()
    # Assignment
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='assigned_work_orders',
    )
    assigned_crew = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='crew_work_orders',
    )
    # Execution tracking
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='closed_work_orders',
    )
    # Metrics
    estimated_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    actual_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    downtime_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    # Failure analysis (for corrective WOs)
    failure_code = models.ForeignKey(
        FailureCode, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    cause_code = models.ForeignKey(
        CauseCode, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    remedy_code = models.ForeignKey(
        RemedyCode, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    notes = models.TextField(null=True, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='requested_work_orders',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Rescheduling
    original_window_end = models.DateTimeField(null=True, blank=True)
    reschedule_reason = models.TextField(null=True, blank=True)
    rescheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='rescheduled_work_orders',
    )
    reschedule_count = models.IntegerField(default=0)
    # Module 5: External providers
    external_provider = models.ForeignKey(
        'shutdowns.ExternalProvider', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='work_orders',
    )
    requires_oem = models.BooleanField(default=False)
    external_reference = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = 'maintenance_work_order'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.number} - {self.title}'

    def can_transition_to(self, new_status):
        return new_status in self.VALID_TRANSITIONS.get(self.status, [])


class WorkOrderProcedureSnapshot(models.Model):
    """Immutable snapshot of the procedure (and its checklist steps) at the
    moment a WorkOrder is emitted.

    The OT's operational truth is read from this snapshot — editing the
    live procedure afterwards does not affect already-emitted OTs.
    Decision 3 of docs/REFACTORING-PLAN.md (ADR-007 will document the
    contract). Regeneration with motivation lives in the dedicated
    ``regenerate-snapshot`` endpoint (Bloque 2.A.3).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.OneToOneField(
        WorkOrder, on_delete=models.CASCADE, related_name='procedure_snapshot',
    )
    procedure_id = models.UUIDField()
    procedure_version = models.IntegerField()
    snapshot_data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    regenerated_at = models.DateTimeField(null=True, blank=True)
    regenerated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='regenerated_procedure_snapshots',
    )
    regeneration_reason = models.TextField(blank=True)

    class Meta:
        db_table = 'maintenance_wo_procedure_snapshot'
        ordering = ['-created_at']

    def __str__(self):
        return f'Snapshot for WO {self.work_order.number}'


class WorkOrderStatusLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name='status_logs')
    from_status = models.CharField(max_length=20)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='wo_status_changes',
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'maintenance_work_order_status_log'
        ordering = ['-changed_at']

    def __str__(self):
        return f'{self.work_order.number}: {self.from_status} → {self.to_status}'


class ChecklistResponse(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name='checklist_responses')
    template = models.ForeignKey(
        ChecklistTemplate, on_delete=models.CASCADE, related_name='responses',
    )
    value_check = models.BooleanField(null=True, blank=True)
    value_numeric = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    value_text = models.TextField(null=True, blank=True)
    value_photo = models.ImageField(upload_to='checklists/responses/', null=True, blank=True)
    is_within_spec = models.BooleanField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='checklist_responses',
    )
    completed_at = models.DateTimeField()
    notes = models.TextField(null=True, blank=True)
    synced = models.BooleanField(default=False)
    # Module 4: Dependencies & Sub-tasks
    generated_work_order = models.ForeignKey(
        'WorkOrder', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='generated_from_checklist',
    )
    started_at = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = 'maintenance_checklist_response'
        unique_together = [('work_order', 'template')]

    def __str__(self):
        return f'{self.work_order.number} - Step #{self.template.order}'


# ---------------------------------------------------------------------------
# Etapa PLAN (Sub-A) — Planning proposals + automation hooks
# ---------------------------------------------------------------------------

def _default_proposal_expiry():
    return timezone.now() + timedelta(hours=24)


def _generate_automation_token() -> str:
    return secrets.token_urlsafe(32)


class PlanningProposal(models.Model):
    """Proposed change to a WorkOrder's schedule / assignment / cancellation.

    Generated by a human supervisor (manual preview), the internal AI
    assistant, or external automation (n8n, etc.). Does NOT modify the
    WorkOrder until it is approved.

    Audited via register_audit_model — every CREATE/UPDATE leaves an entry
    in core.AuditLog so we can reconstruct who proposed/decided what.
    """

    class Source(models.TextChoices):
        USER = 'USER', 'User (manual preview)'
        AI_ASSISTANT = 'AI_ASSISTANT', 'Internal AI assistant'
        AUTOMATION = 'AUTOMATION', 'External automation'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending approval'
        APPROVED = 'APPROVED', 'Approved and applied'
        REJECTED = 'REJECTED', 'Rejected'
        EXPIRED = 'EXPIRED', 'Expired'
        SUPERSEDED = 'SUPERSEDED', 'Superseded by a newer proposal'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='planning_proposals',
    )
    work_order = models.ForeignKey(
        WorkOrder, on_delete=models.CASCADE, related_name='planning_proposals',
    )
    source = models.CharField(max_length=20, choices=Source.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    # Proposed deltas — only fields that come back populated will be applied.
    proposed_window_start = models.DateTimeField(null=True, blank=True)
    proposed_window_end = models.DateTimeField(null=True, blank=True)
    proposed_assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='proposals_as_assignee',
    )
    # NOTE: WorkOrder.assigned_crew is M2M to User in this repo, not to Shift.
    # We mirror that shape here so apply_proposal can swap the M2M directly.
    proposed_assigned_crew = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='proposals_as_crew',
    )
    proposed_cancellation = models.BooleanField(default=False)

    # Justification / context
    rationale = models.TextField(blank=True, default='')
    confidence = models.FloatField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    # Lifecycle
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='proposals_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_proposal_expiry)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='proposals_decided',
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_notes = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_planning_proposal'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['company', 'status', '-created_at']),
            models.Index(fields=['work_order', 'status']),
        ]

    def __str__(self):
        return f'PlanningProposal({self.work_order_id}, {self.source}, {self.status})'


class AutomationToken(models.Model):
    """API token used by external automation (n8n, etc.) to call /automation/*.

    Mirrors the predictive.ScadaIngestionToken pattern. Endpoints arrive in
    Sub-C; the model is created in Sub-A so the schema is stable before then.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='automation_tokens',
    )
    name = models.CharField(max_length=120)
    token = models.CharField(max_length=64, unique=True, default=_generate_automation_token)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='automation_tokens_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_automation_token'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.company.code} - {self.name}'


class AutomationWebhook(models.Model):
    """Outbound webhook fired when configured events occur for a tenant.

    Sub-A creates the model + admin only. Sub-C wires the Celery dispatch
    + signal handlers. The `secret` is a shared HMAC secret — Fernet-encrypted
    at rest will be added when endpoints are wired in Sub-C; for now plain text
    so admin can manage it.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='automation_webhooks',
    )
    name = models.CharField(max_length=200)
    url = models.URLField()
    secret = models.CharField(max_length=200)
    events = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'maintenance_automation_webhook'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.company.code} - {self.name}'
