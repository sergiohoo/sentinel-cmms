"""Etapa PLAN — pure-Python helpers for the planning endpoints.

Reusable logic split out of planning_views.py:
- compute_calendar(): row-per-person/crew week view with daily load.
- score_candidate(): availability ranking with a transparent formula.
- list_assignable_tasks(): unassigned WOs ready to be picked up.

All functions return plain Python dicts; serialization happens in
planning_views.py with the response payload assembled there.

Multi-tenant scoping is the caller's responsibility via the `company`
parameter — these helpers never read request.user.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable

from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import Shift, User
from core.models import Company, Division

from .models import WorkOrder

# Day capacity in hours when no shift-aware computation is in scope.
# Sub-A keeps this fixed; Shift.start_time/end_time integration is deferred (§13).
DEFAULT_DAILY_CAPACITY_HOURS = 8.0
HOURS_PER_DAY = 24.0
ROW_LIMIT = 200
ACTIVE_STATUSES = (
    WorkOrder.Status.PLANNED,
    WorkOrder.Status.SCHEDULED,
    WorkOrder.Status.IN_PROGRESS,
    WorkOrder.Status.ON_HOLD,
    WorkOrder.Status.RESCHEDULED,
)


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def monday_of_week(value: date | datetime | None = None) -> date:
    """Return the Monday of the week containing `value` (today by default)."""
    if value is None:
        value = timezone.localdate()
    elif isinstance(value, datetime):
        value = timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    return value - timedelta(days=value.weekday())


def _aware_start_of(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def _aware_end_of(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.max))


def _hours_in_window(window_start: datetime, window_end: datetime,
                     bound_start: datetime, bound_end: datetime) -> float:
    """Hours of the WO window that fall inside [bound_start, bound_end]."""
    overlap_start = max(window_start, bound_start)
    overlap_end = min(window_end, bound_end)
    if overlap_end <= overlap_start:
        return 0.0
    return (overlap_end - overlap_start).total_seconds() / 3600.0


# ---------------------------------------------------------------------------
# Calendar — rows × tasks
# ---------------------------------------------------------------------------

def _serialize_task(wo: WorkOrder, *, assigned_via: str) -> dict:
    return {
        'id': str(wo.id),
        'number': wo.number,
        'title': wo.title,
        'status': wo.status,
        'priority': wo.priority,
        'maintenance_type': wo.maintenance_type,
        'equipment_id': str(wo.equipment_id),
        'equipment_code': wo.equipment.code,
        'equipment_name': wo.equipment.name,
        'division_id': str(wo.division_id),
        'window_start': wo.window_start.isoformat(),
        'window_end': wo.window_end.isoformat(),
        'window_ideal': wo.window_ideal.isoformat(),
        'estimated_hours': float(wo.estimated_hours) if wo.estimated_hours is not None else None,
        'assigned_to_id': str(wo.assigned_to_id) if wo.assigned_to_id else None,
        'assigned_via': assigned_via,
        # Used by the frontend as the If-Match ETag for PATCH /schedule/.
        'updated_at': wo.updated_at.isoformat(),
    }


def _wo_active_window(week_start: date, week_end: date) -> Q:
    """WO has a window that intersects [week_start, week_end+1)."""
    bound_start = _aware_start_of(week_start)
    bound_end = _aware_start_of(week_end + timedelta(days=1))
    return Q(window_start__lt=bound_end, window_end__gt=bound_start)


def _serialize_division(division: Division | None) -> dict | None:
    if division is None:
        return None
    return {'id': str(division.id), 'name': division.name, 'code': division.code}


def compute_calendar(*, company: Company, week_start: date, dimension: str,
                     division_id: str | None = None,
                     user_id: str | None = None) -> dict:
    """Build the calendar payload for one week.

    Dimension:
      - 'people' → rows are User (field workers + supervisors with active assignments).
      - 'crews' → rows are Shift (cuadrillas). Tasks listed are those whose
        assigned_to is one of the shift's active crew members.

    `assigned_crew` is M2M to User in this repo (not Shift). For the 'people'
    dimension we therefore have a direct user→tasks mapping with no crew→user
    propagation needed.
    """
    if dimension not in ('people', 'crews'):
        raise ValueError(f'invalid dimension: {dimension!r}')
    week_end = week_start + timedelta(days=6)
    days = [week_start + timedelta(days=i) for i in range(7)]

    wo_qs = (
        WorkOrder.objects
        .filter(company=company)
        .filter(_wo_active_window(week_start, week_end))
        .select_related('equipment', 'division', 'assigned_to')
        .prefetch_related('assigned_crew')
    )
    if division_id:
        wo_qs = wo_qs.filter(division_id=division_id)

    wos = list(wo_qs)

    # --- People dimension -------------------------------------------------
    if dimension == 'people':
        # Only roles that can be assigned to a WO appear as rows. PLANNER,
        # SUPERINTENDENT, VIEWER and PLATFORM_ADMIN don't receive direct
        # assignments (see WorkOrderCreateSerializer.validate_assigned_to)
        # so showing them in the grid would be misleading.
        users_qs = (
            User.objects
            .filter(company=company, is_active=True)
            .filter(role__in=[User.Role.TECHNICIAN, User.Role.SUPERVISOR])
            .select_related('division')
            .order_by('first_name', 'username')
        )
        if division_id:
            users_qs = users_qs.filter(division_id=division_id)
        if user_id:
            users_qs = users_qs.filter(id=user_id)

        users = list(users_qs[:ROW_LIMIT + 1])
        truncated = len(users) > ROW_LIMIT
        users = users[:ROW_LIMIT]

        rows = []
        unassigned: list[dict] = []
        seen_ids: set[str] = set()

        # Index WOs per user (assigned_to OR member of assigned_crew M2M)
        per_user: dict[str, list[tuple[WorkOrder, str]]] = {}
        for wo in wos:
            attached = False
            if wo.assigned_to_id:
                per_user.setdefault(str(wo.assigned_to_id), []).append((wo, 'direct'))
                attached = True
            for member in wo.assigned_crew.all():
                key = str(member.id)
                # Avoid double-counting if user is BOTH assigned_to and crew member
                if wo.assigned_to_id and key == str(wo.assigned_to_id):
                    continue
                per_user.setdefault(key, []).append((wo, 'crew'))
                attached = True
            if not attached and str(wo.id) not in seen_ids:
                unassigned.append(_serialize_task(wo, assigned_via='unassigned'))
                seen_ids.add(str(wo.id))

        for u in users:
            user_tasks = per_user.get(str(u.id), [])
            tasks_payload = [_serialize_task(wo, assigned_via=via) for wo, via in user_tasks]
            daily_load = _build_daily_load(user_tasks, days)
            rows.append({
                'id': str(u.id),
                'kind': 'user',
                'label': (u.get_full_name() or u.username).strip(),
                'sublabel': f'{u.role} · {u.division.name if u.division_id else ""}'.strip(' ·'),
                'role': u.role,
                'division': _serialize_division(u.division),
                'daily_load': daily_load,
                'tasks': tasks_payload,
            })

        return {
            'week_start': week_start.isoformat(),
            'week_end': week_end.isoformat(),
            'dimension': 'people',
            'rows': rows,
            'unassigned_tasks': unassigned,
            'truncated': truncated,
        }

    # --- Crews dimension --------------------------------------------------
    shifts_qs = (
        Shift.objects
        .filter(division__company=company, is_active=True)
        .select_related('division')
        .order_by('division__name', 'name')
    )
    if division_id:
        shifts_qs = shifts_qs.filter(division_id=division_id)
    shifts = list(shifts_qs[:ROW_LIMIT + 1])
    truncated = len(shifts) > ROW_LIMIT
    shifts = shifts[:ROW_LIMIT]

    # For each shift, the active crew members (CrewAssignment.is_active is a property
    # — no end_date — so we filter on end_date__isnull).
    rows = []
    unassigned_for_crews: list[dict] = []
    seen_ids: set[str] = set()

    for shift in shifts:
        member_ids = list(
            shift.crew_assignments.filter(end_date__isnull=True).values_list('user_id', flat=True)
        )
        member_set = {str(m) for m in member_ids}
        crew_tasks: list[tuple[WorkOrder, str]] = []
        for wo in wos:
            if wo.assigned_to_id and str(wo.assigned_to_id) in member_set:
                crew_tasks.append((wo, 'direct'))
                continue
            crew_member_ids = {str(m.id) for m in wo.assigned_crew.all()}
            if crew_member_ids & member_set:
                crew_tasks.append((wo, 'crew'))

        capacity_hours = DEFAULT_DAILY_CAPACITY_HOURS * max(len(member_set), 1)
        daily_load = _build_daily_load(crew_tasks, days, capacity_per_day=capacity_hours)
        rows.append({
            'id': str(shift.id),
            'kind': 'shift',
            'label': shift.name,
            'sublabel': f'{shift.division.name} · {shift.days_on}x{shift.days_off}',
            'division': _serialize_division(shift.division),
            'member_count': len(member_set),
            'daily_load': daily_load,
            'tasks': [_serialize_task(wo, assigned_via=via) for wo, via in crew_tasks],
        })

    # Unassigned (no assigned_to AND empty assigned_crew)
    for wo in wos:
        if wo.assigned_to_id:
            continue
        if wo.assigned_crew.exists():
            continue
        if str(wo.id) in seen_ids:
            continue
        unassigned_for_crews.append(_serialize_task(wo, assigned_via='unassigned'))
        seen_ids.add(str(wo.id))

    return {
        'week_start': week_start.isoformat(),
        'week_end': week_end.isoformat(),
        'dimension': 'crews',
        'rows': rows,
        'unassigned_tasks': unassigned_for_crews,
        'truncated': truncated,
    }


def _build_daily_load(tasks: Iterable[tuple[WorkOrder, str]], days: list[date],
                      *, capacity_per_day: float = DEFAULT_DAILY_CAPACITY_HOURS) -> list[dict]:
    daily: list[dict] = []
    materialized = list(tasks)
    for d in days:
        bound_start = _aware_start_of(d)
        bound_end = _aware_start_of(d + timedelta(days=1))
        assigned = 0.0
        for wo, _via in materialized:
            assigned += _hours_in_window(wo.window_start, wo.window_end, bound_start, bound_end)
        load_pct = int(round(min(100.0, (assigned / capacity_per_day) * 100.0))) if capacity_per_day else 0
        daily.append({
            'date': d.isoformat(),
            'assigned_hours': round(assigned, 2),
            'capacity_hours': round(capacity_per_day, 2),
            'load_pct': load_pct,
        })
    return daily


# ---------------------------------------------------------------------------
# Availability — score candidates for an OT
# ---------------------------------------------------------------------------

@dataclass
class AvailabilityCandidate:
    user: User
    next_available: datetime
    free_until: datetime
    free_window_hours: float
    load_today_pct: int
    load_week_pct: int
    same_division: bool
    score: float
    reasons: list[str]


def _user_active_window_qs(user: User, t_min: datetime, t_max: datetime) -> QuerySet:
    return (
        WorkOrder.objects
        .filter(company_id=user.company_id, status__in=ACTIVE_STATUSES)
        .filter(Q(assigned_to=user) | Q(assigned_crew=user))
        .filter(window_start__lt=t_max, window_end__gt=t_min)
        .order_by('window_start')
        .distinct()
    )


def _free_window_after(user: User, at: datetime, end_of_day: datetime) -> tuple[datetime, datetime, float]:
    """Return (next_available, free_until, hours).

    next_available: when the user becomes free (= at if free now, else end of
    the currently overlapping WO).
    free_until: end of free block — start of next conflicting WO, or end_of_day.
    """
    qs = _user_active_window_qs(user, at, end_of_day)
    next_available = at
    overlapping_now = [wo for wo in qs if wo.window_start <= at < wo.window_end]
    if overlapping_now:
        next_available = max(wo.window_end for wo in overlapping_now)
        if next_available >= end_of_day:
            return next_available, end_of_day, 0.0

    next_busy = next(
        (wo for wo in qs if wo.window_start > next_available),
        None,
    )
    free_until = next_busy.window_start if next_busy else end_of_day
    free_until = min(free_until, end_of_day)
    if free_until <= next_available:
        return next_available, next_available, 0.0
    hours = (free_until - next_available).total_seconds() / 3600.0
    return next_available, free_until, round(hours, 2)


def _load_pct_for(user: User, day_start: datetime, day_end: datetime,
                  capacity_hours: float) -> int:
    qs = _user_active_window_qs(user, day_start, day_end)
    assigned = 0.0
    for wo in qs:
        assigned += _hours_in_window(wo.window_start, wo.window_end, day_start, day_end)
    if capacity_hours <= 0:
        return 0
    return int(round(min(100.0, (assigned / capacity_hours) * 100.0)))


def _role_match_score(role: str) -> float:
    # Execution tasks: TECHNICIAN > SUPERVISOR > others.
    if role == User.Role.TECHNICIAN:
        return 1.0
    if role == User.Role.SUPERVISOR:
        return 0.5
    return 0.2


def _build_reasons(*, free_window_hours: float, duration_hours: float,
                   load_today_pct: int, same_division: bool, role: str,
                   immediate: bool) -> list[str]:
    reasons: list[str] = []
    if immediate:
        reasons.append('Disponible inmediatamente')
    elif free_window_hours >= duration_hours:
        reasons.append(f'Libre por {free_window_hours:g}h continuas')
    else:
        reasons.append(f'Libre por {free_window_hours:g}h (menor a la duración pedida)')
    if load_today_pct < 60:
        reasons.append(f'Carga del día baja ({load_today_pct}%)')
    elif load_today_pct < 90:
        reasons.append(f'Carga del día media ({load_today_pct}%)')
    else:
        reasons.append(f'Carga del día alta ({load_today_pct}%)')
    if same_division:
        reasons.append('Misma división que el equipo afectado')
    if role == User.Role.TECHNICIAN:
        reasons.append('Rol técnico (ejecución directa)')
    return reasons


def score_candidates(*, company: Company, at: datetime, duration_hours: float,
                     division_id: str | None = None,
                     exclude_user_ids: set[str] | None = None,
                     limit: int = 10) -> tuple[list[AvailabilityCandidate], int]:
    """Rank candidates for an OT scheduled at `at` with `duration_hours`.

    Score formula (transparent, mirrors §5.2.2 of the spec):
      score = 0.4 * min(1, free_window_hours / duration_hours)
            + 0.3 * (1 - load_today_pct / 100)
            + 0.2 * (same_division ? 1 : 0)
            + 0.1 * role_match
    """
    exclude_user_ids = exclude_user_ids or set()
    if not timezone.is_aware(at):
        at = timezone.make_aware(at)

    day_start = _aware_start_of(at.date())
    day_end = _aware_start_of(at.date() + timedelta(days=1))
    week_start = day_start - timedelta(days=at.weekday())
    week_end = week_start + timedelta(days=7)

    users_qs = (
        User.objects
        .filter(company=company, is_active=True)
        .filter(role__in=[User.Role.TECHNICIAN, User.Role.SUPERVISOR])
        .exclude(id__in=exclude_user_ids)
        .select_related('division')
    )

    candidates: list[AvailabilityCandidate] = []
    for user in users_qs:
        next_available, free_until, free_hours = _free_window_after(user, at, day_end)
        load_today = _load_pct_for(user, day_start, day_end, DEFAULT_DAILY_CAPACITY_HOURS)
        load_week = _load_pct_for(user, week_start, week_end,
                                  DEFAULT_DAILY_CAPACITY_HOURS * 5)
        same_div = bool(division_id) and (str(user.division_id) == str(division_id))

        free_factor = min(1.0, free_hours / duration_hours) if duration_hours > 0 else 1.0
        score = (
            0.4 * free_factor
            + 0.3 * (1 - load_today / 100.0)
            + 0.2 * (1.0 if same_div else 0.0)
            + 0.1 * _role_match_score(user.role)
        )
        immediate = next_available <= at + timedelta(seconds=30)
        reasons = _build_reasons(
            free_window_hours=free_hours, duration_hours=duration_hours,
            load_today_pct=load_today, same_division=same_div, role=user.role,
            immediate=immediate,
        )
        candidates.append(AvailabilityCandidate(
            user=user,
            next_available=next_available,
            free_until=free_until,
            free_window_hours=free_hours,
            load_today_pct=load_today,
            load_week_pct=load_week,
            same_division=same_div,
            score=round(score, 3),
            reasons=reasons,
        ))

    total = len(candidates)
    candidates.sort(key=lambda c: (-c.score, c.user.username))
    return candidates[:limit], total


# ---------------------------------------------------------------------------
# Assignable tasks — unassigned + needs-planner work
# ---------------------------------------------------------------------------

PRIORITY_ORDER = {
    WorkOrder.Priority.CRITICAL: 0,
    WorkOrder.Priority.HIGH: 1,
    WorkOrder.Priority.MEDIUM: 2,
    WorkOrder.Priority.LOW: 3,
}


def list_assignable_tasks(*, company: Company,
                          division_id: str | None = None,
                          for_user_id: str | None = None,
                          limit: int = 100) -> list[dict]:
    qs = (
        WorkOrder.objects
        .filter(company=company)
        .filter(status__in=[
            WorkOrder.Status.REQUESTED,
            WorkOrder.Status.PLANNED,
            WorkOrder.Status.SCHEDULED,
            WorkOrder.Status.RESCHEDULED,
        ])
        .filter(assigned_to__isnull=True)
        .select_related('equipment', 'division')
        .prefetch_related('assigned_crew')
    )
    if division_id:
        qs = qs.filter(division_id=division_id)
    qs = qs.order_by('priority', 'window_ideal')

    tasks = [wo for wo in qs if not wo.assigned_crew.exists()][:limit * 2]

    target_user = None
    if for_user_id:
        target_user = User.objects.filter(id=for_user_id, company=company).first()

    def sort_key(wo: WorkOrder):
        same_div = 0
        if target_user and target_user.division_id and wo.division_id == target_user.division_id:
            same_div = -1  # prefer same-division
        return (same_div, PRIORITY_ORDER.get(wo.priority, 99), wo.window_ideal)

    tasks.sort(key=sort_key)
    return [_serialize_task(wo, assigned_via='unassigned') for wo in tasks[:limit]]


# ---------------------------------------------------------------------------
# Schedule mutation (Sub-A3)
# ---------------------------------------------------------------------------

def apply_schedule_change(*, work_order: WorkOrder, validated, request_user: User,
                           reason: str = '') -> tuple[WorkOrder, dict]:
    """Apply window/assignment changes to a WorkOrder in a transaction.

    Returns (work_order_refreshed, change_summary). The caller dispatches
    notifications; this function only persists data + audit-relevant fields.
    """
    from django.db import transaction

    summary = {
        'previous_assigned_to_id': str(work_order.assigned_to_id) if work_order.assigned_to_id else None,
        'new_assigned_to_id': None,
        'window_changed': False,
        'crew_changed': False,
    }

    with transaction.atomic():
        wo = WorkOrder.objects.select_for_update().get(pk=work_order.pk)

        if 'window_start' in validated:
            new_start = validated['window_start']
            if new_start != wo.window_start:
                wo.window_start = new_start
                summary['window_changed'] = True
        if 'window_end' in validated:
            new_end = validated['window_end']
            if new_end != wo.window_end:
                wo.window_end = new_end
                summary['window_changed'] = True

        if 'assigned_to' in validated:
            new_user = validated['assigned_to']  # already a User instance or None
            new_id = new_user.pk if new_user else None
            if new_id != wo.assigned_to_id:
                wo.assigned_to_id = new_id
                wo.rescheduled_by = request_user
                wo.reschedule_count = (wo.reschedule_count or 0) + 1
                if reason:
                    wo.reschedule_reason = reason
        summary['new_assigned_to_id'] = str(wo.assigned_to_id) if wo.assigned_to_id else None

        if summary['window_changed'] and reason:
            wo.reschedule_reason = reason

        wo.save()

        if 'assigned_crew' in validated:
            new_members = validated['assigned_crew']
            current_ids = set(wo.assigned_crew.values_list('id', flat=True))
            new_ids = {m.pk for m in new_members}
            if current_ids != new_ids:
                wo.assigned_crew.set(new_members)
                summary['crew_changed'] = True

    wo.refresh_from_db()
    return wo, summary


def dispatch_assignment_notifications(*, work_order: WorkOrder, summary: dict,
                                       actor: User, reason: str = '') -> int:
    """Create Notification rows in response to an assignment / reschedule.

    Returns the count of rows inserted. Push delivery is wired in Sub-B.
    """
    from notifications.models import Notification

    created = 0
    prev_id = summary.get('previous_assigned_to_id')
    new_id = summary.get('new_assigned_to_id')
    title_base = f'{work_order.number} · {work_order.title}'

    # New assignee gets WO_ASSIGNED whenever the assigned_to changed (or was added).
    if new_id and new_id != prev_id:
        Notification.objects.create(
            company_id=work_order.company_id,
            recipient_id=new_id,
            kind=Notification.Kind.WO_ASSIGNED,
            title=f'OT asignada: {title_base}',
            body=reason or f'{actor.get_full_name() or actor.username} te asignó esta OT.',
            link=f'/work-orders/{work_order.id}/',
            related_work_order=work_order,
        )
        created += 1

    # Previous assignee gets WO_RESCHEDULED if they lost the WO or its window changed.
    if prev_id and prev_id != new_id:
        Notification.objects.create(
            company_id=work_order.company_id,
            recipient_id=prev_id,
            kind=Notification.Kind.WO_RESCHEDULED,
            title=f'OT reasignada: {title_base}',
            body=reason or f'{actor.get_full_name() or actor.username} reasignó esta OT.',
            link=f'/work-orders/{work_order.id}/',
            related_work_order=work_order,
        )
        created += 1
    elif prev_id and prev_id == new_id and summary.get('window_changed'):
        Notification.objects.create(
            company_id=work_order.company_id,
            recipient_id=prev_id,
            kind=Notification.Kind.WO_RESCHEDULED,
            title=f'OT reagendada: {title_base}',
            body=reason or 'La ventana de ejecución cambió.',
            link=f'/work-orders/{work_order.id}/',
            related_work_order=work_order,
        )
        created += 1

    return created


# ---------------------------------------------------------------------------
# Proposal lifecycle (Sub-A4)
# ---------------------------------------------------------------------------

class ProposalRaceCondition(Exception):
    """Raised when an apply/reject sees the proposal already decided."""

    def __init__(self, proposal):
        super().__init__(f'Proposal {proposal.id} already {proposal.status}')
        self.proposal = proposal


def _proposal_divisions(proposal) -> set:
    """Set of division_ids touched by this proposal: WO + assignee + crew."""
    divs = {proposal.work_order.division_id}
    if proposal.proposed_assigned_to_id and proposal.proposed_assigned_to.division_id:
        divs.add(proposal.proposed_assigned_to.division_id)
    for member in proposal.proposed_assigned_crew.all():
        if member.division_id:
            divs.add(member.division_id)
    return divs


def notify_proposal_pending(proposal) -> int:
    """Create PROPOSAL_PENDING notifications according to the routing rule.

    - Single-division scope: notify SUPERVISORs of that division + all PLANNER+.
    - Cross-division scope: notify only PLANNER+ (supervisor cannot apply).
    - Skip the creator if it is the supervisor that would otherwise self-notify.
    """
    from notifications.models import Notification

    divisions = _proposal_divisions(proposal)
    creator_id = proposal.created_by_id

    planner_qs = User.objects.filter(
        company_id=proposal.company_id,
        is_active=True,
        role__in=[User.Role.PLANNER, User.Role.SUPERINTENDENT],
    )
    recipients = {u.id for u in planner_qs}

    if len(divisions) <= 1:
        # Intra-division: also notify SUPERVISORs of that division.
        only_div = next(iter(divisions)) if divisions else None
        if only_div:
            sup_qs = User.objects.filter(
                company_id=proposal.company_id, is_active=True,
                role=User.Role.SUPERVISOR, division_id=only_div,
            )
            recipients.update(u.id for u in sup_qs)

    # Avoid self-notification loop.
    if creator_id in recipients:
        recipients.discard(creator_id)

    title = f'Propuesta pendiente: {proposal.work_order.number}'
    body = proposal.rationale or 'Esperando aprobación.'
    link = f'/planning?proposal={proposal.id}'

    rows = [
        Notification(
            company_id=proposal.company_id,
            recipient_id=rid,
            kind=Notification.Kind.PROPOSAL_PENDING,
            title=title, body=body, link=link,
            related_work_order=proposal.work_order,
            related_proposal=proposal,
        )
        for rid in recipients
    ]
    Notification.objects.bulk_create(rows)
    return len(rows)


def apply_proposal(*, proposal, decided_by: User, decision_notes: str = ''):
    """Approve and apply a proposal in a transaction.

    Raises ProposalRaceCondition if it has already been decided.
    Returns (proposal_refreshed, work_order_refreshed, notifications_count).
    """
    from django.db import transaction

    from .models import PlanningProposal as PP

    with transaction.atomic():
        proposal = PP.objects.select_for_update().get(pk=proposal.pk)
        if proposal.status != PP.Status.PENDING:
            raise ProposalRaceCondition(proposal)

        wo = WorkOrder.objects.select_for_update().get(pk=proposal.work_order_id)

        if proposal.proposed_cancellation:
            wo.status = WorkOrder.Status.CANCELLED
            wo.save()
        else:
            if proposal.proposed_window_start:
                wo.window_start = proposal.proposed_window_start
            if proposal.proposed_window_end:
                wo.window_end = proposal.proposed_window_end
            previous_assigned_to_id = wo.assigned_to_id
            if proposal.proposed_assigned_to_id is not None:
                wo.assigned_to_id = proposal.proposed_assigned_to_id
            wo.save()
            crew_members = list(proposal.proposed_assigned_crew.all())
            if crew_members:
                wo.assigned_crew.set(crew_members)
            # Notifications for assignee changes
            summary = {
                'previous_assigned_to_id': str(previous_assigned_to_id) if previous_assigned_to_id else None,
                'new_assigned_to_id': str(wo.assigned_to_id) if wo.assigned_to_id else None,
                'window_changed': bool(proposal.proposed_window_start or proposal.proposed_window_end),
                'crew_changed': bool(crew_members),
            }
            dispatch_assignment_notifications(
                work_order=wo, summary=summary, actor=decided_by,
                reason=proposal.rationale or decision_notes or '',
            )

        proposal.status = PP.Status.APPROVED
        proposal.decided_by = decided_by
        proposal.decided_at = timezone.now()
        proposal.decision_notes = decision_notes or ''
        proposal.save()

    proposal.refresh_from_db()
    wo.refresh_from_db()

    notifications_count = _notify_proposal_decision(
        proposal=proposal, decided_by=decided_by, kind='APPROVED',
    )
    return proposal, wo, notifications_count


def reject_proposal(*, proposal, decided_by: User, decision_notes: str = ''):
    from django.db import transaction
    from .models import PlanningProposal as PP

    with transaction.atomic():
        proposal = PP.objects.select_for_update().get(pk=proposal.pk)
        if proposal.status != PP.Status.PENDING:
            raise ProposalRaceCondition(proposal)
        proposal.status = PP.Status.REJECTED
        proposal.decided_by = decided_by
        proposal.decided_at = timezone.now()
        proposal.decision_notes = decision_notes or ''
        proposal.save()

    proposal.refresh_from_db()
    notifications_count = _notify_proposal_decision(
        proposal=proposal, decided_by=decided_by, kind='REJECTED',
    )
    return proposal, notifications_count


def _notify_proposal_decision(*, proposal, decided_by: User, kind: str) -> int:
    """Notify the original creator (if not the same as decided_by) when AI/AUTO."""
    if not proposal.created_by_id or proposal.created_by_id == decided_by.id:
        return 0
    from notifications.models import Notification
    Notification.objects.create(
        company_id=proposal.company_id,
        recipient_id=proposal.created_by_id,
        kind=(
            Notification.Kind.PROPOSAL_APPROVED if kind == 'APPROVED'
            else Notification.Kind.PROPOSAL_REJECTED
        ),
        title=f'Propuesta {kind.lower()}: {proposal.work_order.number}',
        body=proposal.decision_notes or '',
        link=f'/planning?proposal={proposal.id}',
        related_work_order=proposal.work_order,
        related_proposal=proposal,
    )
    return 1
