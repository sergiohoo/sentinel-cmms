"""
Business logic services for maintenance operations.
"""
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from assets.models import EquipmentMeter
from inventory.models import SparePartUsage

from core.audit import log_change

from .models import (
    ChecklistResponse,
    ChecklistTemplate,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    WorkOrder,
    WorkOrderProcedureSnapshot,
    WorkOrderStatusLog,
)

OPEN_WORK_ORDER_STATUSES = [
    WorkOrder.Status.REQUESTED,
    WorkOrder.Status.PLANNED,
    WorkOrder.Status.SCHEDULED,
    WorkOrder.Status.IN_PROGRESS,
    WorkOrder.Status.ON_HOLD,
    WorkOrder.Status.RESCHEDULED,
]


class SyncConflictError(APIException):
    status_code = 409
    default_detail = 'The server has newer data for this record.'
    default_code = 'sync_conflict'


class WorkOrderStatusConflict(APIException):
    """Raised when an action is rejected because the OT is in a status that
    forbids it (e.g. regenerate-snapshot on an already-running WO). Returns
    409 because the request itself is well-formed; the resource just isn't
    in a state that permits the operation."""
    status_code = 409
    default_detail = 'Work order status does not allow this operation.'
    default_code = 'wo_status_conflict'


REGENERATABLE_STATUSES = frozenset({
    WorkOrder.Status.REQUESTED,
    WorkOrder.Status.PLANNED,
    WorkOrder.Status.SCHEDULED,
    WorkOrder.Status.RESCHEDULED,
})


def _parse_client_updated_at(client_updated_at):
    if not client_updated_at:
        return None

    parsed = parse_datetime(str(client_updated_at))
    if parsed is None:
        raise ValidationError('Invalid client_updated_at value.')
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def ensure_work_order_not_stale(work_order, client_updated_at=None, force_override=False):
    if force_override or not client_updated_at or not work_order.updated_at:
        return work_order

    client_dt = _parse_client_updated_at(client_updated_at)
    if work_order.updated_at > client_dt + timedelta(seconds=1):
        raise SyncConflictError({
            'detail': 'This work order changed on the server after the offline copy was saved.',
            'conflict_type': 'work_order',
            'entity_id': str(work_order.id),
            'current_status': work_order.status,
            'server_updated_at': work_order.updated_at.isoformat(),
        })

    return work_order


def ensure_checklist_response_not_stale(work_order, template, client_updated_at=None, force_override=False):
    if force_override or not client_updated_at:
        return template

    client_dt = _parse_client_updated_at(client_updated_at)
    latest_response = (
        ChecklistResponse.objects.filter(work_order=work_order, template=template)
        .order_by('-completed_at')
        .first()
    )
    if latest_response and latest_response.completed_at and latest_response.completed_at > client_dt + timedelta(seconds=1):
        raise SyncConflictError({
            'detail': 'This checklist step was already updated on the server.',
            'conflict_type': 'checklist_response',
            'entity_id': str(work_order.id),
            'template_id': str(template.id),
            'server_updated_at': latest_response.completed_at.isoformat(),
        })

    return template


def generate_work_order_number(now=None):
    """Return the next work-order number for the given year.

    The seed command (`seed_chancado_demo`) inserts WOs with non-standard
    suffixes (`WO-YYYY-S####` for shutdowns, `WO-YYYY-O####` for others) and
    a 5-digit width, while production writes 6 digits. A lexicographic
    `Max('number')` therefore picks seeded rows that are neither the true
    maximum nor parseable as int. We filter to strictly-numeric suffixes and
    parse the max in Python to stay correct under any mix.
    """
    now = now or timezone.now()
    prefix = f'WO-{now.year}-'

    with transaction.atomic():
        numeric_suffix_regex = rf'^WO-{now.year}-\d+$'
        candidates = (
            WorkOrder.objects.select_for_update()
            .filter(number__startswith=prefix, number__regex=numeric_suffix_regex)
            .values_list('number', flat=True)
        )

        max_seq = 0
        for number in candidates:
            try:
                value = int(str(number).rsplit('-', 1)[-1])
            except (TypeError, ValueError):
                continue
            if value > max_seq:
                max_seq = value

        return f'{prefix}{max_seq + 1:06d}'


def create_work_order_with_generated_number(now=None, **kwargs):
    """Create a work order with a retry loop to avoid duplicate-number races."""
    now = now or timezone.now()

    for _ in range(5):
        try:
            with transaction.atomic():
                number = generate_work_order_number(now)
                return WorkOrder.objects.create(number=number, **kwargs)
        except IntegrityError:
            continue

    raise ValidationError('Could not allocate a unique work order number. Please retry.')


# ---------------------------------------------------------------------------
# Auto-generation of Work Orders from Maintenance Plans
# ---------------------------------------------------------------------------

def generate_work_orders_from_triggers():
    """
    Scan all active triggers and create work orders when due.
    Called periodically by Celery beat.
    Returns the count of WOs created.
    """
    now = timezone.now()
    created_count = 0

    active_triggers = MaintenanceTrigger.objects.filter(
        plan__is_active=True,
    ).select_related('plan', 'plan__company')

    for trigger in active_triggers:
        if trigger.trigger_type == 'CALENDAR':
            created_count += _process_calendar_trigger(trigger, now)
        elif trigger.trigger_type == 'METER':
            created_count += _process_meter_trigger(trigger, now)

    return created_count


def _process_calendar_trigger(trigger, now):
    """Generate WOs for calendar-based triggers that are due."""
    if not trigger.interval_days:
        return 0

    plan = trigger.plan
    equipment_links = MaintenancePlanEquipment.objects.filter(
        plan=plan,
    ).select_related('equipment', 'equipment__area', 'equipment__area__division')

    created = 0
    for link in equipment_links:
        equipment = link.equipment
        if not equipment.is_active:
            continue

        # Check if there's already an open WO for this plan+equipment
        open_wo = WorkOrder.objects.filter(
            plan=plan,
            equipment=equipment,
            status__in=OPEN_WORK_ORDER_STATUSES,
        ).exists()

        if open_wo:
            continue

        # Determine if it's time to create a new WO
        last_closed = WorkOrder.objects.filter(
            plan=plan,
            equipment=equipment,
            status='CLOSED',
        ).order_by('-closed_at').first()

        if last_closed and last_closed.closed_at:
            next_due = last_closed.closed_at + timedelta(days=trigger.interval_days)
        elif trigger.last_triggered:
            next_due = trigger.last_triggered + timedelta(days=trigger.interval_days)
        else:
            # First time: generate immediately
            next_due = now

        # Generate if within tolerance window
        window_start = next_due - timedelta(days=trigger.tolerance_before)
        if now >= window_start:
            _create_wo_from_trigger(plan, equipment, trigger, next_due, now)
            created += 1

    if created > 0:
        trigger.last_triggered = now
        trigger.next_due = now + timedelta(days=trigger.interval_days)
        trigger.save(update_fields=['last_triggered', 'next_due'])

    return created


def _process_meter_trigger(trigger, now):
    """Generate WOs for meter-based triggers that are due."""
    if not trigger.meter_type or not trigger.meter_interval:
        return 0

    plan = trigger.plan
    equipment_links = MaintenancePlanEquipment.objects.filter(
        plan=plan,
    ).select_related('equipment', 'equipment__area', 'equipment__area__division')

    created = 0
    for link in equipment_links:
        equipment = link.equipment
        if not equipment.is_active:
            continue

        meter = EquipmentMeter.objects.filter(
            equipment=equipment, unit=trigger.meter_type,
        ).first()
        if not meter:
            continue

        # Check for open WOs
        open_wo = WorkOrder.objects.filter(
            plan=plan,
            equipment=equipment,
            status__in=OPEN_WORK_ORDER_STATUSES,
        ).exists()
        if open_wo:
            continue

        # Find last closed WO meter reading at completion
        last_closed = WorkOrder.objects.filter(
            plan=plan, equipment=equipment, status='CLOSED',
        ).order_by('-closed_at').first()

        if last_closed:
            # Approximate: use the meter reading at last trigger time
            last_reading = trigger.last_triggered
            # Calculate based on interval
            readings_since = float(meter.current_reading) % float(trigger.meter_interval)
            due = readings_since >= float(trigger.meter_interval) * 0.9
        else:
            # First time: check if current reading exceeds interval
            due = float(meter.current_reading) >= float(trigger.meter_interval)

        if due:
            ideal = now + timedelta(days=trigger.tolerance_before)
            _create_wo_from_trigger(plan, equipment, trigger, ideal, now)
            trigger.last_triggered = now
            trigger.save(update_fields=['last_triggered'])
            created += 1

    return created


def _create_wo_from_trigger(plan, equipment, trigger, ideal_date, now):
    """Create a single WO from a plan trigger."""
    procedure = plan.procedures.first()
    window_start = ideal_date - timedelta(days=trigger.tolerance_before)
    window_end = ideal_date + timedelta(days=trigger.tolerance_after)

    wo = create_work_order_with_generated_number(
        now=now,
        company=plan.company,
        division=equipment.area.division,
        equipment=equipment,
        plan=plan,
        procedure=procedure,
        maintenance_type=plan.maintenance_type,
        priority=WorkOrder.Priority.MEDIUM if equipment.criticality != 'A_CRITICAL' else WorkOrder.Priority.HIGH,
        status=WorkOrder.Status.REQUESTED,
        title=f'{plan.name} - {equipment.name}',
        description=f'Auto-generated from plan {plan.code} for {equipment.code} - {equipment.name}',
        window_start=window_start,
        window_ideal=ideal_date,
        window_end=window_end,
        estimated_hours=Decimal(str((procedure.estimated_duration_minutes / 60) if procedure else 2)),
        requested_by=plan.created_by,
    )

    WorkOrderStatusLog.objects.create(
        work_order=wo,
        from_status='',
        to_status='REQUESTED',
        changed_by=plan.created_by,
        reason=f'Auto-generated from maintenance plan {plan.code}',
    )
    if procedure is not None:
        create_or_replace_procedure_snapshot(wo, procedure=procedure)
    return wo


# ---------------------------------------------------------------------------
# Procedure snapshotting (Phase 2 Bloque 2.A — decision 3)
# ---------------------------------------------------------------------------

# ╔═══════════════════════════════════════════════════════════════════╗
# ║ SINCRONIZACIÓN CON MIGRATION 0010                                  ║
# ║                                                                     ║
# ║ Si agregás un campo nuevo a MaintenanceProcedure o a               ║
# ║ ChecklistTemplate (p. ej. en 2.D FailureMode o 2.F verb catalog),  ║
# ║ DEBE replicarse acá Y en la copia que vive en                      ║
# ║ maintenance/migrations/0010_workorder_procedure_snapshot.py        ║
# ║ (función _build_payload).                                          ║
# ║                                                                     ║
# ║ La migration 0010 ya corrió en histórico — NO se modifica. Pero    ║
# ║ la firma del payload debe quedar idéntica entre las dos para que   ║
# ║ un consumer pueda leer indistintamente snapshots viejos (creados   ║
# ║ por el backfill de 0010) y nuevos (creados por este helper desde   ║
# ║ services o desde el viewset/seeds).                                ║
# ║                                                                     ║
# ║ Si un campo existe en el modelo pero NO debe ir al snapshot,       ║
# ║ documentá la razón en el bloque de campos omitidos al pie del      ║
# ║ payload.                                                            ║
# ╚═══════════════════════════════════════════════════════════════════╝
def build_procedure_snapshot_payload(procedure):
    """Serialize a live MaintenanceProcedure (and its checklist steps) into
    the immutable JSON value stored in
    ``WorkOrderProcedureSnapshot.snapshot_data``.

    Each step keeps its original UUID so existing ChecklistResponse rows
    (which FK to ChecklistTemplate) remain coherent. Decimal fields are
    serialized as strings to preserve precision in JSON.

    Campos del modelo OMITIDOS intencionalmente de ``snapshot_data``:
    - Asociación a planes (M2M ``PlanProcedure``): la WO ya tiene
      ``wo.plan`` FK directa para el plan que la generó.
    - MaintenanceProcedure.created_by, created_at, updated_at: meta de
      auditoría irrelevante para reproducir la ejecución.
    """
    specialties = [
        {'id': str(s.id), 'code': s.code, 'name': s.name}
        for s in procedure.required_specialties.all()
    ]
    steps = []
    for step in procedure.checklist_items.order_by('order'):
        steps.append({
            'id': str(step.id),
            'order': step.order,
            'description': step.description,
            'step_type': step.step_type,
            'min_value': str(step.min_value) if step.min_value is not None else None,
            'max_value': str(step.max_value) if step.max_value is not None else None,
            'unit': step.unit,
            'options': step.options,
            'is_required': step.is_required,
            'safety_note': step.safety_note,
            'depends_on': str(step.depends_on_id) if step.depends_on_id else None,
            'can_generate_work_order': step.can_generate_work_order,
            'wo_generation_condition': step.wo_generation_condition,
            'wo_template_title': step.wo_template_title,
            'wo_template_priority': step.wo_template_priority,
            'wo_template_type': step.wo_template_type,
            'estimated_duration_minutes': step.estimated_duration_minutes,
            'group_name': step.group_name,
        })
    return {
        'procedure_id': str(procedure.id),
        'procedure_version': procedure.version,
        'name': procedure.name,
        'estimated_duration_minutes': procedure.estimated_duration_minutes,
        'required_personnel_count': procedure.required_personnel_count,
        'safety_permits': procedure.safety_permits,
        'required_ppe': procedure.required_ppe,
        'required_tools': procedure.required_tools,
        'required_specialties': specialties,
        'steps': steps,
    }


def create_or_replace_procedure_snapshot(work_order, *, procedure=None,
                                         regenerated_by=None, reason=''):
    """Create the OT's procedure snapshot, or replace it for regeneration.

    First call (initial snapshot at WO emission) leaves regenerated_at /
    regenerated_by / regeneration_reason empty. Subsequent calls (from
    the regenerate-snapshot endpoint) re-serialize from the live procedure
    and stamp who and why. ``procedure`` defaults to ``work_order.procedure``;
    callers can override it (e.g. when the live procedure was unlinked).
    """
    procedure = procedure or work_order.procedure
    if procedure is None:
        raise ValidationError(
            'Cannot snapshot a work order without an associated procedure.'
        )
    payload = build_procedure_snapshot_payload(procedure)
    snapshot, created = WorkOrderProcedureSnapshot.objects.update_or_create(
        work_order=work_order,
        defaults={
            'procedure_id': procedure.id,
            'procedure_version': procedure.version,
            'snapshot_data': payload,
        },
    )
    if not created:
        snapshot.regenerated_at = timezone.now()
        snapshot.regenerated_by = regenerated_by
        snapshot.regeneration_reason = reason or ''
        snapshot.save(update_fields=[
            'regenerated_at', 'regenerated_by', 'regeneration_reason',
        ])
    return snapshot


def get_snapshot_payload(work_order):
    """Return the immutable snapshot payload of the WO, or ``None`` if the
    OT was never snapshotted (legacy WOs prior to migration 0010 in dev DBs
    where the backfill could not run, or WOs without procedure).

    Consumers should prefer this helper over reading ``work_order.procedure``
    directly: editing the live procedure must NOT affect already-emitted
    OTs (decision 3 of REFACTORING-PLAN.md).
    """
    snapshot = getattr(work_order, 'procedure_snapshot', None)
    if snapshot is None:
        return None
    return snapshot.snapshot_data


# ---------------------------------------------------------------------------
# Procedure duplication (Phase 2 Bloque 2.A.5)
# ---------------------------------------------------------------------------

# ╔═══════════════════════════════════════════════════════════════════╗
# ║ SINCRONIZACIÓN CON build_procedure_snapshot_payload               ║
# ║                                                                     ║
# ║ Si agregás un campo nuevo a MaintenanceProcedure o a               ║
# ║ ChecklistTemplate (p. ej. en 2.D FailureMode o 2.F verb catalog), ║
# ║ replicalo acá para que un procedure duplicado conserve el campo.  ║
# ║ El payload del snapshot y la copia no son el mismo formato (uno   ║
# ║ es JSON inmutable, la otra son filas reales), pero el conjunto    ║
# ║ de campos a preservar debe estar alineado.                        ║
# ╚═══════════════════════════════════════════════════════════════════╝
def duplicate_procedure(source, new_name, duplicated_by=None):
    """Create an atomic copy of a MaintenanceProcedure including its
    checklist_items (with fresh UUIDs) and required_specialties M2M.

    The new procedure starts at version=1 and is NOT associated to any
    PlanProcedure entry — the M2M Plan↔Procedure link must be set
    explicitly afterwards by the planner via the dedicated endpoint
    (próximo bloque 2.A.7). The ``company`` FK is the only tenant
    scope; the legacy ``plan`` FK fue eliminado en 2.A.6.c (migración
    0016).

    The reference_photo on each checklist item is intentionally NOT
    copied — it would either alias the same file (delete-on-original
    breaks the duplicate) or require a deep filesystem copy that is
    out of scope for this helper. A planner can re-upload from the UI.

    The audit log entry is emitted explicitly here because
    ``MaintenanceProcedure`` is not registered for signal-based audit
    (low base mutation rate, but duplication is a semantic event worth
    recording with the source procedure id).
    """
    new_procedure = MaintenanceProcedure.objects.create(
        company=source.company,
        name=new_name,
        version=1,
        estimated_duration_minutes=source.estimated_duration_minutes,
        required_personnel_count=source.required_personnel_count,
        safety_permits=list(source.safety_permits or []),
        required_ppe=list(source.required_ppe or []),
        required_tools=source.required_tools,
    )

    new_procedure.required_specialties.set(
        list(source.required_specialties.all()),
    )

    source_steps = list(source.checklist_items.order_by('order'))
    new_steps = [
        ChecklistTemplate(
            procedure=new_procedure,
            order=step.order,
            description=step.description,
            step_type=step.step_type,
            min_value=step.min_value,
            max_value=step.max_value,
            unit=step.unit,
            options=step.options,
            is_required=step.is_required,
            safety_note=step.safety_note,
            depends_on=None,  # resolved in second pass below
            can_generate_work_order=step.can_generate_work_order,
            wo_generation_condition=step.wo_generation_condition,
            wo_template_title=step.wo_template_title,
            wo_template_priority=step.wo_template_priority,
            wo_template_type=step.wo_template_type,
            estimated_duration_minutes=step.estimated_duration_minutes,
            group_name=step.group_name,
        )
        for step in source_steps
    ]
    ChecklistTemplate.objects.bulk_create(new_steps)

    if any(s.depends_on_id for s in source_steps):
        # Map by `order` (stable across the copy) to translate old
        # depends_on FKs into pointers inside the new procedure.
        new_by_order = {
            s.order: s for s in new_procedure.checklist_items.all()
        }
        for old_step in source_steps:
            if not old_step.depends_on_id:
                continue
            old_dep_order = old_step.depends_on.order
            new_step = new_by_order.get(old_step.order)
            new_dep = new_by_order.get(old_dep_order)
            if new_step is not None and new_dep is not None:
                new_step.depends_on = new_dep
                new_step.save(update_fields=['depends_on'])

    log_change(
        new_procedure,
        action='CREATE',
        changes={
            'duplicated_from': str(source.id),
            'duplicated_from_name': source.name,
        },
    )

    return new_procedure


# ---------------------------------------------------------------------------
# Work order transitions and checklist execution
# ---------------------------------------------------------------------------

def validate_work_order_access(work_order, user):
    """Ensure the user can operate only inside its company/division scope."""
    if not user.company_id or work_order.company_id != user.company_id:
        raise PermissionDenied('Work order does not belong to your company.')
    if not user.has_effective_role('SUPERINTENDENT'):
        authorized = user.authorized_division_ids
        if authorized and work_order.division_id not in authorized:
            raise PermissionDenied('Work order does not belong to your division.')
    return work_order


def validate_checklist_template_for_work_order(work_order, template):
    """Ensure the checklist step belongs to the same procedure/company as the WO.

    Reads the set of valid step UUIDs from the OT's procedure_snapshot — a
    step that exists in the live procedure but not in the snapshot is
    rejected (the OT was emitted against a different version). Falls back
    to the live procedure when the WO has no snapshot yet (defense for
    legacy WOs not covered by migration 0010 backfill).
    """
    if not work_order.procedure_id:
        raise ValidationError('This work order has no checklist procedure assigned.')
    if template.procedure.company_id != work_order.company_id:
        raise PermissionDenied('Checklist template does not belong to your company.')

    payload = get_snapshot_payload(work_order)
    if payload is not None:
        snapshot_step_ids = {s['id'] for s in payload.get('steps', [])}
        if str(template.id) not in snapshot_step_ids:
            raise ValidationError(
                'Checklist template does not belong to this work order procedure.',
            )
    else:
        if template.procedure_id != work_order.procedure_id:
            raise ValidationError(
                'Checklist template does not belong to this work order procedure.',
            )

    if template.depends_on_id and not ChecklistResponse.objects.filter(
        work_order=work_order,
        template_id=template.depends_on_id,
    ).exists():
        raise ValidationError('Dependency step must be completed before this step.')

    return template


def _validate_required_checklist_completion(work_order):
    """Raise when a WO is being completed without all required checklist steps.

    Reads the required step set from the OT's procedure_snapshot — editing
    the live procedure (e.g. a planner adding a new required step) must
    NOT block closure of OTs already emitted. Falls back to the live
    procedure only when no snapshot exists (legacy WOs).
    """
    if not work_order.procedure_id:
        return

    payload = get_snapshot_payload(work_order)
    if payload is not None:
        required_template_ids = {
            s['id'] for s in payload.get('steps', []) if s.get('is_required')
        }
    else:
        required_template_ids = {
            str(tid) for tid in ChecklistTemplate.objects.filter(
                procedure=work_order.procedure,
                is_required=True,
            ).values_list('id', flat=True)
        }

    if not required_template_ids:
        return

    completed_template_ids = {
        str(tid) for tid in ChecklistResponse.objects.filter(
            work_order=work_order,
            template_id__in=required_template_ids,
        ).values_list('template_id', flat=True)
    }
    missing = required_template_ids - completed_template_ids
    if missing:
        raise ValidationError(
            f'Cannot complete: {len(missing)} required checklist items not completed.',
        )


def transition_work_order(work_order, target_status, user, reason=None):
    """Centralized state machine for work order transitions."""
    validate_work_order_access(work_order, user)

    if not work_order.can_transition_to(target_status):
        raise ValidationError(f'Cannot transition from status {work_order.status} to {target_status}.')

    old_status = work_order.status
    update_fields = ['status', 'updated_at']
    work_order.status = target_status

    if target_status == WorkOrder.Status.IN_PROGRESS:
        if not work_order.assigned_to_id:
            raise ValidationError('Cannot start without an assigned technician.')
        if not work_order.started_at:
            work_order.started_at = timezone.now()
            update_fields.append('started_at')

    elif target_status == WorkOrder.Status.ON_HOLD:
        if not reason:
            raise ValidationError('Pause reason is required.')
        pause_note = f'[PAUSE] {reason}'
        existing_notes = (work_order.notes or '').strip()
        work_order.notes = f'{existing_notes}\n{pause_note}'.strip() if existing_notes else pause_note
        update_fields.append('notes')

    elif target_status == WorkOrder.Status.COMPLETED:
        _validate_required_checklist_completion(work_order)
        work_order.completed_at = timezone.now()
        update_fields.append('completed_at')
        if work_order.started_at:
            delta = work_order.completed_at - work_order.started_at
            work_order.actual_hours = round(delta.total_seconds() / 3600, 2)
            update_fields.append('actual_hours')

    elif target_status == WorkOrder.Status.VERIFIED:
        if not user.has_effective_role('SUPERVISOR', 'SUPERINTENDENT'):
            raise PermissionDenied('Solo supervisores pueden verificar trabajos.')

    elif target_status == WorkOrder.Status.CLOSED:
        if not user.has_effective_role('SUPERVISOR', 'SUPERINTENDENT', 'PLANNER'):
            raise PermissionDenied('No tiene permisos para el cierre administrativo de la OT.')
        work_order.closed_at = timezone.now()
        work_order.closed_by = user
        update_fields.extend(['closed_at', 'closed_by'])

    work_order.save(update_fields=update_fields)
    WorkOrderStatusLog.objects.create(
        work_order=work_order,
        from_status=old_status,
        to_status=work_order.status,
        changed_by=user,
        reason=reason,
    )
    return work_order


@transaction.atomic
def submit_checklist_responses(work_order, items, user):
    """Persist checklist responses with company scoping and auto-WO generation."""
    validate_work_order_access(work_order, user)

    if work_order.status not in (WorkOrder.Status.IN_PROGRESS, WorkOrder.Status.SCHEDULED):
        raise ValidationError(
            'Checklist can only be submitted for in-progress or scheduled work orders.',
        )

    responses = []
    for item_data in items:
        template = item_data.get('_template')
        if template is None:
            template = ChecklistTemplate.objects.select_related('procedure').get(
                id=item_data['template_id'],
            )

        validate_checklist_template_for_work_order(work_order, template)

        defaults = {
            **{
                key: value
                for key, value in item_data.items()
                if key not in {'template_id', '_template'}
            },
            'completed_by': user,
            'completed_at': timezone.now(),
        }

        response, _created = ChecklistResponse.objects.update_or_create(
            work_order=work_order,
            template=template,
            defaults=defaults,
        )

        if template.can_generate_work_order and should_generate_wo(template, item_data):
            generate_wo_from_checklist(work_order, template, response, user)

        responses.append(response)

    return responses


# ---------------------------------------------------------------------------
# KPI Calculations
# ---------------------------------------------------------------------------

def calculate_equipment_kpis(equipment, days=365):
    """Calculate KPIs for a single equipment."""
    now = timezone.now()
    since = now - timedelta(days=days)

    wos = WorkOrder.objects.filter(equipment=equipment, created_at__gte=since)
    closed_wos = wos.filter(status='CLOSED')

    # Corrective (failures)
    corrective = closed_wos.filter(maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'])
    failure_count = corrective.count()

    # MTTR
    mttr_agg = corrective.exclude(actual_hours__isnull=True).aggregate(avg=Avg('actual_hours'))
    mttr = float(mttr_agg['avg'] or 0)

    # MTBF
    meter = EquipmentMeter.objects.filter(equipment=equipment, unit='hours').first()
    total_hours = float(meter.current_reading) if meter else 0
    mtbf = (total_hours / failure_count) if failure_count > 0 else total_hours

    # Availability
    availability = (mtbf / (mtbf + mttr) * 100) if (mtbf + mttr) > 0 else 100.0

    # PM compliance
    pm_wos = wos.filter(maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'])
    pm_total = pm_wos.count()
    pm_on_time = pm_wos.filter(
        Q(status='CLOSED') | Q(status='COMPLETED'),
        completed_at__lte=F('window_end'),
    ).count()
    pm_compliance = (pm_on_time / pm_total * 100) if pm_total > 0 else 100.0

    # Maintenance cost
    cost_agg = SparePartUsage.objects.filter(
        work_order__equipment=equipment,
        work_order__created_at__gte=since,
    ).aggregate(total=Sum(F('quantity_used') * F('unit_cost_at_usage')))
    total_cost = float(cost_agg['total'] or 0)

    return {
        'mtbf_hours': round(mtbf, 1),
        'mttr_hours': round(mttr, 1),
        'availability_pct': round(availability, 1),
        'failure_count': failure_count,
        'pm_compliance_pct': round(pm_compliance, 1),
        'total_maintenance_cost': round(total_cost, 2),
        'operating_hours': total_hours,
    }


def calculate_division_kpis(division, days=365):
    """Calculate aggregate KPIs for a division."""
    now = timezone.now()
    since = now - timedelta(days=days)

    wos = WorkOrder.objects.filter(division=division, created_at__gte=since)
    closed_wos = wos.filter(status='CLOSED')
    total_wos = wos.count()

    # Corrective vs Preventive ratio
    corrective_count = wos.filter(maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY']).count()
    preventive_count = wos.filter(maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION']).count()
    corrective_ratio = (corrective_count / total_wos * 100) if total_wos > 0 else 0

    # PM compliance
    pm_wos = wos.filter(maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'])
    pm_total = pm_wos.count()
    pm_on_time = pm_wos.filter(
        Q(status='CLOSED') | Q(status='COMPLETED'),
        completed_at__lte=F('window_end'),
    ).count()
    pm_compliance = (pm_on_time / pm_total * 100) if pm_total > 0 else 100.0

    # Average availability across equipment
    from assets.models import Equipment
    equipment_list = Equipment.objects.filter(
        area__division=division, is_active=True,
    )
    availabilities = []
    for eq in equipment_list:
        kpis = calculate_equipment_kpis(eq, days)
        availabilities.append(kpis['availability_pct'])
    avg_availability = sum(availabilities) / len(availabilities) if availabilities else 100.0

    # Backlog: hours of pending work
    pending_statuses = ['REQUESTED', 'PLANNED', 'SCHEDULED', 'RESCHEDULED']
    backlog_agg = wos.filter(status__in=pending_statuses).aggregate(
        total_hours=Sum('estimated_hours'),
        count=Count('id'),
    )
    backlog_hours = float(backlog_agg['total_hours'] or 0)
    backlog_count = backlog_agg['count']

    # Overdue WOs
    overdue_count = wos.filter(
        status__in=pending_statuses + ['IN_PROGRESS', 'ON_HOLD'],
        window_end__lt=now,
    ).count()

    # Cost
    cost_agg = SparePartUsage.objects.filter(
        work_order__division=division,
        work_order__created_at__gte=since,
    ).aggregate(total=Sum(F('quantity_used') * F('unit_cost_at_usage')))
    total_cost = float(cost_agg['total'] or 0)

    # MTTR average
    mttr_agg = closed_wos.filter(
        maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'],
    ).exclude(actual_hours__isnull=True).aggregate(avg=Avg('actual_hours'))

    return {
        'total_work_orders': total_wos,
        'corrective_count': corrective_count,
        'preventive_count': preventive_count,
        'corrective_ratio_pct': round(corrective_ratio, 1),
        'pm_compliance_pct': round(pm_compliance, 1),
        'avg_availability_pct': round(avg_availability, 1),
        'backlog_hours': round(backlog_hours, 1),
        'backlog_count': backlog_count,
        'overdue_count': overdue_count,
        'total_maintenance_cost': round(total_cost, 2),
        'avg_mttr_hours': round(float(mttr_agg['avg'] or 0), 1),
        'equipment_count': equipment_list.count(),
    }


def calculate_company_kpis(company, days=365):
    """Calculate aggregate KPIs at company level."""
    from core.models import Division
    divisions = Division.objects.filter(company=company, is_active=True)

    division_kpis = []
    for div in divisions:
        kpis = calculate_division_kpis(div, days)
        kpis['division_id'] = str(div.id)
        kpis['division_name'] = div.name
        kpis['division_code'] = div.code
        division_kpis.append(kpis)

    # Aggregate
    now = timezone.now()
    since = now - timedelta(days=days)
    wos = WorkOrder.objects.filter(company=company, created_at__gte=since)
    total_wos = wos.count()

    corrective_count = wos.filter(maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY']).count()
    corrective_ratio = (corrective_count / total_wos * 100) if total_wos > 0 else 0

    pm_wos = wos.filter(maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'])
    pm_total = pm_wos.count()
    pm_on_time = pm_wos.filter(
        Q(status='CLOSED') | Q(status='COMPLETED'),
        completed_at__lte=F('window_end'),
    ).count()
    pm_compliance = (pm_on_time / pm_total * 100) if pm_total > 0 else 100.0

    avg_availability = (
        sum(d['avg_availability_pct'] for d in division_kpis) / len(division_kpis)
        if division_kpis else 100.0
    )

    pending_statuses = ['REQUESTED', 'PLANNED', 'SCHEDULED', 'RESCHEDULED']
    backlog_agg = wos.filter(status__in=pending_statuses).aggregate(
        total_hours=Sum('estimated_hours'),
    )

    overdue_count = wos.filter(
        status__in=pending_statuses + ['IN_PROGRESS', 'ON_HOLD'],
        window_end__lt=now,
    ).count()

    # Top 10 equipment by failure count
    top_failures = (
        wos.filter(maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'])
        .values('equipment__id', 'equipment__code', 'equipment__name')
        .annotate(failure_count=Count('id'))
        .order_by('-failure_count')[:10]
    )

    # ---- Mining-relevant KPIs (mirrors industry standard reports) ----
    # MTBF and MTTR aggregated at company level. MTBF is averaged across
    # critical equipment (those tracked by maintenance) using their total
    # operating hours / failures. MTTR is the mean of actual_hours on closed
    # corrective WOs - same definition as PDF section 9.
    closed_company_wos = wos.filter(status='CLOSED')
    company_mttr_agg = closed_company_wos.filter(
        maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'],
    ).exclude(actual_hours__isnull=True).aggregate(avg=Avg('actual_hours'))
    avg_mttr_hours = float(company_mttr_agg['avg'] or 0)

    # Aggregate MTBF: sum of operating hours / sum of failures across all
    # equipment that has a Hours meter. Avoids the per-equipment averaging
    # bias when one machine has very few failures.
    from assets.models import Equipment, EquipmentMeter
    company_equipment = Equipment.objects.filter(
        area__division__company=company, is_active=True,
    )
    operating_meters = EquipmentMeter.objects.filter(
        equipment__in=company_equipment,
        unit__in=['hours', 'h', 'horas'],
    )
    total_operating_hours = float(
        operating_meters.aggregate(s=Sum('current_reading'))['s'] or 0
    )
    total_failures = closed_company_wos.filter(
        maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'],
    ).count()
    avg_mtbf_hours = (
        (total_operating_hours / total_failures) if total_failures > 0 else total_operating_hours
    )

    # Index of unscheduled (corrective) maintenance vs. total maintenance
    # hours. PDF target: < 15%.
    cm_hours_agg = closed_company_wos.filter(
        maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'],
    ).aggregate(s=Sum('actual_hours'))
    pm_hours_agg = closed_company_wos.filter(
        maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'],
    ).aggregate(s=Sum('actual_hours'))
    cm_hours = float(cm_hours_agg['s'] or 0)
    pm_hours = float(pm_hours_agg['s'] or 0)
    total_maint_hours = cm_hours + pm_hours
    unscheduled_pct = (cm_hours / total_maint_hours * 100) if total_maint_hours > 0 else 0.0

    # Equipment count (used by mining dashboards)
    equipment_count = company_equipment.count()

    return {
        'total_work_orders': total_wos,
        'corrective_ratio_pct': round(corrective_ratio, 1),
        'pm_compliance_pct': round(pm_compliance, 1),
        'avg_availability_pct': round(avg_availability, 1),
        'backlog_hours': round(float(backlog_agg['total_hours'] or 0), 1),
        'overdue_count': overdue_count,
        'divisions': division_kpis,
        'top_failures': list(top_failures),
        # Mining KPIs
        'avg_mtbf_hours': round(avg_mtbf_hours, 1),
        'avg_mttr_hours': round(avg_mttr_hours, 1),
        'unscheduled_maintenance_pct': round(unscheduled_pct, 1),
        'equipment_count': equipment_count,
    }


# ---------------------------------------------------------------------------
# WO generation from checklist steps
# ---------------------------------------------------------------------------

def should_generate_wo(template, response_data):
    """
    Determine if a checklist step response should trigger a new WO.
    Returns True if generation condition is met.
    """
    if not template.can_generate_work_order:
        return False

    condition = template.wo_generation_condition
    if condition == 'ALWAYS':
        return True
    if condition == 'MANUAL':
        return False  # User decides in the frontend
    if condition == 'OUT_OF_SPEC':
        return response_data.get('is_within_spec') is False
    if condition == 'FAILED_CHECK':
        return response_data.get('value_check') is False
    return False


def generate_wo_from_checklist(work_order, template, response, user):
    """
    Create a corrective WO from a checklist step that triggered generation.
    Returns the created WorkOrder or None.
    """
    now = timezone.now()

    title = template.wo_template_title or f'Hallazgo en checklist: {template.description[:100]}'
    priority = template.wo_template_priority or 'HIGH'
    mtype = template.wo_template_type or 'CM_PLANNED'

    wo = create_work_order_with_generated_number(
        now=now,
        company=work_order.company,
        division=work_order.division,
        equipment=work_order.equipment,
        maintenance_type=mtype,
        priority=priority,
        status='REQUESTED',
        title=title,
        description=(
            f'Generada desde OT {work_order.number}, paso #{template.order}:\n'
            f'"{template.description}"\n\n'
            f'Valor registrado: {response.value_numeric or response.value_text or response.value_check}\n'
            f'Observaciones: {response.notes or "Sin observaciones"}'
        ),
        window_start=now,
        window_ideal=now + timedelta(days=2),
        window_end=now + timedelta(days=7),
        estimated_hours=Decimal(str(template.estimated_duration_minutes / 60)) if template.estimated_duration_minutes else Decimal('4'),
        requested_by=user,
    )

    WorkOrderStatusLog.objects.create(
        work_order=wo,
        from_status='',
        to_status='REQUESTED',
        changed_by=user,
        reason=f'Auto-generated from checklist step #{template.order} of {work_order.number}',
    )

    # Link response to the generated WO
    response.generated_work_order = wo
    response.save(update_fields=['generated_work_order'])

    return wo
