"""Etapa PLAN — read endpoints (Sub-A2).

Three read-only endpoints feeding the desktop calendar grid + the
"who's free now" mobile flow:

  GET /api/v1/planning/calendar/
  GET /api/v1/planning/availability/
  GET /api/v1/planning/assignable-tasks/

Mutation endpoints (PATCH .../schedule/, proposals/, bulk-reschedule/)
are introduced in A3 and A4.
"""
from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status as http_status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess, IsSupervisorOrAbove

from .models import PlanningProposal, WorkOrder
from .planning_serializers import (
    AssignableTasksQuerySerializer,
    AvailabilityQuerySerializer,
    CalendarQuerySerializer,
    PlanningProposalCreateSerializer,
    PlanningProposalReadSerializer,
    ProposalDecisionSerializer,
    ScheduleWorkOrderSerializer,
)
from .planning_services import (
    ProposalRaceCondition,
    apply_proposal,
    apply_schedule_change,
    compute_calendar,
    dispatch_assignment_notifications,
    list_assignable_tasks,
    notify_proposal_pending,
    reject_proposal,
    score_candidates,
)


@extend_schema(
    description='Weekly calendar grid for the planning view (rows=people|crews × 7 days).',
    responses={200: dict},
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def calendar_view(request):
    serializer = CalendarQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    params = serializer.validated_data

    payload = compute_calendar(
        company=request.user.company,
        week_start=params['week'],
        dimension=params['dimension'],
        division_id=str(params['division']) if params.get('division') else None,
        user_id=str(params['user']) if params.get('user') else None,
    )
    return Response(payload, status=http_status.HTTP_200_OK)


@extend_schema(
    description=(
        'Rank field workers by availability for a given moment + duration. '
        'Score = 0.4·free_window + 0.3·(1−load_today) + 0.2·same_division + '
        '0.1·role_match. Used by the F1 emergency flow.'
    ),
    responses={200: dict},
)
@api_view(['GET'])
@permission_classes([IsSupervisorOrAbove])
def availability_view(request):
    serializer = AvailabilityQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    params = serializer.validated_data

    candidates, total = score_candidates(
        company=request.user.company,
        at=params['at'],
        duration_hours=params['duration_hours'],
        division_id=str(params['division']) if params.get('division') else None,
        exclude_user_ids=params['exclude_user_ids'],
        limit=params['limit'],
    )
    return Response(
        {
            'at': params['at'].isoformat(),
            'duration_hours': params['duration_hours'],
            'candidates': [
                {
                    'user_id': str(c.user.id),
                    'name': (c.user.get_full_name() or c.user.username).strip(),
                    'role': c.user.role,
                    'division': (
                        {
                            'id': str(c.user.division_id),
                            'name': c.user.division.name,
                            'code': c.user.division.code,
                        } if c.user.division_id else None
                    ),
                    'next_available': c.next_available.isoformat(),
                    'free_until': c.free_until.isoformat(),
                    'free_window_hours': c.free_window_hours,
                    'load_today_pct': c.load_today_pct,
                    'load_week_pct': c.load_week_pct,
                    'same_division': c.same_division,
                    'score': c.score,
                    'reasons': c.reasons,
                }
                for c in candidates
            ],
            'total_evaluated': total,
        },
        status=http_status.HTTP_200_OK,
    )


@extend_schema(
    description='Unassigned WOs available to be picked up. With ?for_user, ranks same-division first.',
    responses={200: dict},
)
@api_view(['GET'])
@permission_classes([IsSupervisorOrAbove])
def assignable_tasks_view(request):
    serializer = AssignableTasksQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    params = serializer.validated_data

    tasks = list_assignable_tasks(
        company=request.user.company,
        division_id=str(params['division']) if params.get('division') else None,
        for_user_id=str(params['for_user']) if params.get('for_user') else None,
        limit=params['limit'],
    )
    return Response({'tasks': tasks}, status=http_status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Sub-A3 — schedule mutation
# ---------------------------------------------------------------------------

@extend_schema(
    description=(
        'Reschedule / reassign a WorkOrder. Body fields are all optional; only '
        'those present are applied. Header If-Match: <updated_at_iso> is required '
        'and rejects with 412 on mismatch (optimistic concurrency).'
    ),
    request=ScheduleWorkOrderSerializer,
    responses={200: dict, 400: dict, 403: dict, 404: dict, 412: dict},
)
@api_view(['PATCH'])
@permission_classes([IsSupervisorOrAbove])
def schedule_work_order(request, pk):
    user = request.user
    # Multi-tenant scoping: fetch only WOs of the actor's company.
    try:
        work_order = (
            WorkOrder.objects.select_related('division')
            .get(pk=pk, company=user.company)
        )
    except WorkOrder.DoesNotExist:
        return Response({'detail': 'Work order not found.'},
                        status=http_status.HTTP_404_NOT_FOUND)

    # Defense-in-depth: when SUPERVISOR is the user's only authorization tier
    # (no PLANNER/SUPERINTENDENT/PLATFORM_ADMIN in effective_roles), they can
    # only touch WOs of divisions they're authorized in.
    if (
        not user.has_effective_role('PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER')
        and user.has_effective_role('SUPERVISOR')
        and work_order.division_id not in user.authorized_division_ids
    ):
        return Response(
            {'detail': 'Supervisors can only reschedule work orders in divisions where they operate.'},
            status=http_status.HTTP_403_FORBIDDEN,
        )

    # Optimistic concurrency: If-Match must match current updated_at.
    if_match = request.headers.get('If-Match')
    if not if_match:
        return Response(
            {'detail': 'If-Match header required (use the work order updated_at).'},
            status=http_status.HTTP_428_PRECONDITION_REQUIRED,
        )
    current_etag = work_order.updated_at.isoformat()
    if if_match != current_etag:
        return Response(
            {
                'detail': 'Work order has been modified by another user; reload and retry.',
                'current_updated_at': current_etag,
            },
            status=http_status.HTTP_412_PRECONDITION_FAILED,
        )

    serializer = ScheduleWorkOrderSerializer(
        data=request.data, work_order=work_order, request_user=user,
    )
    serializer.is_valid(raise_exception=True)
    validated = dict(serializer.validated_data)
    reason = validated.pop('reason', '')

    work_order, summary = apply_schedule_change(
        work_order=work_order,
        validated=validated,
        request_user=user,
        reason=reason,
    )

    notifications_count = dispatch_assignment_notifications(
        work_order=work_order, summary=summary, actor=user, reason=reason,
    )

    return Response(
        {
            'id': str(work_order.id),
            'number': work_order.number,
            'window_start': work_order.window_start.isoformat(),
            'window_end': work_order.window_end.isoformat(),
            'assigned_to_id': (
                str(work_order.assigned_to_id) if work_order.assigned_to_id else None
            ),
            'assigned_crew_ids': [str(u_id) for u_id in
                                  work_order.assigned_crew.values_list('id', flat=True)],
            'updated_at': work_order.updated_at.isoformat(),
            'notifications_sent': notifications_count,
            'change_summary': summary,
        },
        status=http_status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Sub-A4 — Planning proposals (CRUD + apply + reject)
# ---------------------------------------------------------------------------

def _get_proposal_for_request(pk, user):
    return (
        PlanningProposal.objects.select_related(
            'work_order', 'work_order__division', 'proposed_assigned_to',
            'proposed_assigned_to__division', 'created_by', 'decided_by',
        )
        .prefetch_related('proposed_assigned_crew')
        .filter(pk=pk, company=user.company)
        .first()
    )


def _supervisor_scope_violation(proposal, user) -> str | None:
    """Return an error message if SUPERVISOR cannot act on this proposal, else None.

    Higher tiers (PLATFORM_ADMIN, SUPERINTENDENT, PLANNER) bypass the
    supervisor-scope restriction. The check only applies when SUPERVISOR is
    the user's ceiling role.
    """
    if user.has_effective_role('PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER'):
        return None
    if not user.has_effective_role('SUPERVISOR'):
        return None
    authorized = user.authorized_division_ids
    if proposal.work_order.division_id not in authorized:
        return 'Esta propuesta involucra recursos fuera de tus divisiones, debe aplicarla un PLANNER.'
    assignee = proposal.proposed_assigned_to
    if assignee and assignee.division_id not in authorized:
        return 'Esta propuesta involucra recursos fuera de tus divisiones, debe aplicarla un PLANNER.'
    for member in proposal.proposed_assigned_crew.all():
        if member.division_id not in authorized:
            return 'Esta propuesta involucra recursos fuera de tus divisiones, debe aplicarla un PLANNER.'
    return None


@extend_schema(
    description='List + create planning proposals. Filters: ?status, ?source, ?work_order.',
    responses={200: dict, 201: dict},
)
@api_view(['GET', 'POST'])
@permission_classes([IsSupervisorOrAbove])
def proposals_list_create_view(request):
    if request.method == 'GET':
        qs = (
            PlanningProposal.objects
            .filter(company=request.user.company)
            .select_related(
                'work_order', 'work_order__division',
                'proposed_assigned_to', 'created_by', 'decided_by',
            )
            .prefetch_related('proposed_assigned_crew')
        )
        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        source_param = request.query_params.get('source')
        if source_param:
            qs = qs.filter(source=source_param)
        wo_param = request.query_params.get('work_order')
        if wo_param:
            qs = qs.filter(work_order_id=wo_param)
        return Response(
            {'results': [PlanningProposalReadSerializer.to_dict(p) for p in qs[:200]]},
            status=http_status.HTTP_200_OK,
        )

    # POST
    serializer = PlanningProposalCreateSerializer(
        data=request.data, request_user=request.user,
    )
    serializer.is_valid(raise_exception=True)
    validated = serializer.validated_data

    from datetime import timedelta as _td
    from django.utils import timezone as _tz

    expires_in = validated.get('expires_in_hours')
    expires_at = _tz.now() + _td(hours=expires_in) if expires_in else None

    create_kwargs = dict(
        company=request.user.company,
        work_order=validated['work_order'],
        source=validated.get('source', 'USER'),
        proposed_window_start=validated.get('proposed_window_start'),
        proposed_window_end=validated.get('proposed_window_end'),
        proposed_assigned_to=validated.get('proposed_assigned_to'),
        proposed_cancellation=validated.get('proposed_cancellation', False),
        rationale=validated.get('rationale', '') or '',
        confidence=validated.get('confidence'),
        metadata=validated.get('metadata') or {},
        created_by=request.user,
    )
    if expires_at is not None:
        create_kwargs['expires_at'] = expires_at

    proposal = PlanningProposal.objects.create(**create_kwargs)
    crew = validated.get('proposed_assigned_crew') or []
    if crew:
        proposal.proposed_assigned_crew.set(crew)
    proposal.refresh_from_db()

    notify_proposal_pending(proposal)

    return Response(
        PlanningProposalReadSerializer.to_dict(proposal),
        status=http_status.HTTP_201_CREATED,
    )


@extend_schema(
    description='Retrieve a single planning proposal.',
    responses={200: dict, 404: dict},
)
@api_view(['GET'])
@permission_classes([IsSupervisorOrAbove])
def proposal_detail_view(request, pk):
    proposal = _get_proposal_for_request(pk, request.user)
    if proposal is None:
        return Response({'detail': 'Not found.'}, status=http_status.HTTP_404_NOT_FOUND)
    return Response(
        PlanningProposalReadSerializer.to_dict(proposal),
        status=http_status.HTTP_200_OK,
    )


@extend_schema(
    description='Approve and apply a pending proposal. Returns 409 on race conditions.',
    responses={200: dict, 403: dict, 404: dict, 409: dict},
)
@api_view(['POST'])
@permission_classes([IsSupervisorOrAbove])
def proposal_apply_view(request, pk):
    proposal = _get_proposal_for_request(pk, request.user)
    if proposal is None:
        return Response({'detail': 'Not found.'}, status=http_status.HTTP_404_NOT_FOUND)

    scope_error = _supervisor_scope_violation(proposal, request.user)
    if scope_error:
        return Response({'detail': scope_error},
                        status=http_status.HTTP_403_FORBIDDEN)

    body = ProposalDecisionSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    decision_notes = body.validated_data.get('decision_notes', '')

    try:
        proposal, wo, _ = apply_proposal(
            proposal=proposal, decided_by=request.user,
            decision_notes=decision_notes,
        )
    except ProposalRaceCondition as exc:
        decided = exc.proposal
        return Response(
            {
                'detail': f'Esta propuesta ya fue resuelta como {decided.status}.',
                'status': decided.status,
                'decided_by_id': str(decided.decided_by_id) if decided.decided_by_id else None,
                'decided_at': decided.decided_at.isoformat() if decided.decided_at else None,
            },
            status=http_status.HTTP_409_CONFLICT,
        )
    return Response(
        PlanningProposalReadSerializer.to_dict(proposal),
        status=http_status.HTTP_200_OK,
    )


@extend_schema(
    description='Reject a pending proposal.',
    responses={200: dict, 403: dict, 404: dict, 409: dict},
)
@api_view(['POST'])
@permission_classes([IsSupervisorOrAbove])
def proposal_reject_view(request, pk):
    proposal = _get_proposal_for_request(pk, request.user)
    if proposal is None:
        return Response({'detail': 'Not found.'}, status=http_status.HTTP_404_NOT_FOUND)

    scope_error = _supervisor_scope_violation(proposal, request.user)
    if scope_error:
        return Response({'detail': scope_error},
                        status=http_status.HTTP_403_FORBIDDEN)

    body = ProposalDecisionSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    decision_notes = body.validated_data.get('decision_notes', '')

    try:
        proposal, _ = reject_proposal(
            proposal=proposal, decided_by=request.user,
            decision_notes=decision_notes,
        )
    except ProposalRaceCondition as exc:
        decided = exc.proposal
        return Response(
            {
                'detail': f'Esta propuesta ya fue resuelta como {decided.status}.',
                'status': decided.status,
            },
            status=http_status.HTTP_409_CONFLICT,
        )
    return Response(
        PlanningProposalReadSerializer.to_dict(proposal),
        status=http_status.HTTP_200_OK,
    )
