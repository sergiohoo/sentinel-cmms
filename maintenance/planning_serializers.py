"""Etapa PLAN — request validators for the planning endpoints.

Output payloads are assembled as plain dicts in planning_services.py;
these serializers exist only to validate query params on the GETs and
the body on Sub-A3+ mutations.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from .planning_services import monday_of_week


class CalendarQuerySerializer(serializers.Serializer):
    week = serializers.DateField(required=False)
    dimension = serializers.ChoiceField(choices=['people', 'crews'], default='people')
    division = serializers.UUIDField(required=False)
    user = serializers.UUIDField(required=False)

    def validate(self, attrs):
        if 'week' not in attrs:
            attrs['week'] = monday_of_week()
        else:
            attrs['week'] = monday_of_week(attrs['week'])
        return attrs


class AvailabilityQuerySerializer(serializers.Serializer):
    at = serializers.DateTimeField(required=False)
    duration_hours = serializers.FloatField(required=False, default=2.0, min_value=0.25, max_value=24.0)
    division = serializers.UUIDField(required=False)
    priority = serializers.CharField(required=False)
    exclude_users = serializers.CharField(required=False)
    limit = serializers.IntegerField(required=False, default=10, min_value=1, max_value=50)

    def validate(self, attrs):
        if 'at' not in attrs:
            attrs['at'] = timezone.now()
        else:
            value = attrs['at']
            if not timezone.is_aware(value):
                attrs['at'] = timezone.make_aware(value)
        if 'exclude_users' in attrs:
            raw = attrs['exclude_users']
            attrs['exclude_user_ids'] = {p.strip() for p in raw.split(',') if p.strip()}
        else:
            attrs['exclude_user_ids'] = set()
        return attrs


class AssignableTasksQuerySerializer(serializers.Serializer):
    division = serializers.UUIDField(required=False)
    for_user = serializers.UUIDField(required=False)
    limit = serializers.IntegerField(required=False, default=100, min_value=1, max_value=500)


class ScheduleWorkOrderSerializer(serializers.Serializer):
    """A3 — body validator for PATCH /planning/work-orders/<id>/schedule/.

    All fields optional; only the ones present in the payload are applied.
    Cross-company FKs and SUPERVISOR cross-division assignments are rejected
    here (defense in depth).
    """
    window_start = serializers.DateTimeField(required=False)
    window_end = serializers.DateTimeField(required=False)
    assigned_to = serializers.UUIDField(required=False, allow_null=True)
    assigned_crew = serializers.ListField(
        child=serializers.UUIDField(), required=False,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def __init__(self, *args, work_order=None, request_user=None, **kwargs):
        self.work_order = work_order
        self.request_user = request_user
        super().__init__(*args, **kwargs)

    def _validate_user_division(self, user, *, label='assigned_to'):
        """Reject cross-company users; reject cross-division when actor is SUPERVISOR-only.

        SUPERINTENDENT/PLANNER (and PLATFORM_ADMIN) can assign across divisions;
        the constraint applies only when SUPERVISOR is the user's ceiling role.
        """
        from accounts.models import User as UserModel
        if user is None:
            return None
        try:
            target = UserModel.objects.select_related('division').get(pk=user)
        except UserModel.DoesNotExist:
            raise serializers.ValidationError({label: 'User does not exist.'})
        # Cross-company: hide existence with 'does not exist' to avoid leaking.
        if target.company_id != self.request_user.company_id:
            raise serializers.ValidationError({label: 'User does not exist.'})
        if (
            not self.request_user.has_effective_role(
                'PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER',
            )
            and self.request_user.has_effective_role('SUPERVISOR')
            and target.division_id not in self.request_user.authorized_division_ids
        ):
            raise serializers.ValidationError({
                label: 'Supervisors can only assign users from divisions where they operate.',
            })
        return target

    def validate_assigned_to(self, value):
        if value is None:
            return None
        return self._validate_user_division(value, label='assigned_to')

    def validate_assigned_crew(self, value):
        if not value:
            return []
        resolved = []
        for member_id in value:
            target = self._validate_user_division(member_id, label='assigned_crew')
            resolved.append(target)
        return resolved

    def validate(self, attrs):
        ws = attrs.get('window_start')
        we = attrs.get('window_end')
        # If only one is provided, hold the other from the existing WO.
        current_start = self.work_order.window_start if self.work_order else None
        current_end = self.work_order.window_end if self.work_order else None
        effective_start = ws or current_start
        effective_end = we or current_end
        if effective_start and effective_end and effective_end <= effective_start:
            raise serializers.ValidationError({
                'window_end': 'window_end must be strictly after window_start.',
            })
        return attrs


# ---------------------------------------------------------------------------
# Sub-A4 — PlanningProposal serializers
# ---------------------------------------------------------------------------

class PlanningProposalCreateSerializer(serializers.Serializer):
    """Body validator for POST /planning/proposals/.

    Accepts at least one proposed change (window/assignment/cancellation).
    Cross-company FKs and cross-division (for SUPERVISOR creators) are rejected.
    """
    work_order = serializers.UUIDField()
    source = serializers.ChoiceField(
        choices=['USER', 'AI_ASSISTANT', 'AUTOMATION'], default='USER',
    )
    proposed_window_start = serializers.DateTimeField(required=False, allow_null=True)
    proposed_window_end = serializers.DateTimeField(required=False, allow_null=True)
    proposed_assigned_to = serializers.UUIDField(required=False, allow_null=True)
    proposed_assigned_crew = serializers.ListField(
        child=serializers.UUIDField(), required=False,
    )
    proposed_cancellation = serializers.BooleanField(required=False, default=False)
    rationale = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    confidence = serializers.FloatField(required=False, min_value=0.0, max_value=1.0)
    metadata = serializers.JSONField(required=False)
    expires_in_hours = serializers.IntegerField(required=False, min_value=1, max_value=168)

    def __init__(self, *args, request_user=None, **kwargs):
        self.request_user = request_user
        super().__init__(*args, **kwargs)

    def validate_work_order(self, value):
        from .models import WorkOrder
        try:
            wo = WorkOrder.objects.select_related('division').get(pk=value)
        except WorkOrder.DoesNotExist:
            raise serializers.ValidationError('Work order does not exist.')
        if wo.company_id != self.request_user.company_id:
            raise serializers.ValidationError('Work order does not exist.')
        return wo

    def _resolve_user(self, value, *, label):
        if value is None:
            return None
        from accounts.models import User as UserModel
        try:
            target = UserModel.objects.select_related('division').get(pk=value)
        except UserModel.DoesNotExist:
            raise serializers.ValidationError({label: 'User does not exist.'})
        if target.company_id != self.request_user.company_id:
            raise serializers.ValidationError({label: 'User does not exist.'})
        return target

    def validate_proposed_assigned_to(self, value):
        return self._resolve_user(value, label='proposed_assigned_to')

    def validate_proposed_assigned_crew(self, value):
        if not value:
            return []
        return [self._resolve_user(v, label='proposed_assigned_crew') for v in value]

    def validate(self, attrs):
        # Must include at least one proposed change.
        change_keys = (
            'proposed_window_start', 'proposed_window_end',
            'proposed_assigned_to', 'proposed_assigned_crew',
            'proposed_cancellation',
        )
        present = [k for k in change_keys if attrs.get(k) not in (None, [], False)]
        if not present:
            raise serializers.ValidationError(
                'Proposal must include at least one proposed change.'
            )
        ws = attrs.get('proposed_window_start')
        we = attrs.get('proposed_window_end')
        if ws and we and we <= ws:
            raise serializers.ValidationError({
                'proposed_window_end': 'proposed_window_end must be after proposed_window_start.',
            })

        # SUPERVISOR-only creators (no PLANNER/SUPERINTENDENT in effective_roles)
        # can only propose changes inside divisions they're authorized to operate
        # in (primary + active additional memberships).
        if (
            not self.request_user.has_effective_role(
                'PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER',
            )
            and self.request_user.has_effective_role('SUPERVISOR')
        ):
            authorized = self.request_user.authorized_division_ids
            wo = attrs.get('work_order')
            if wo and wo.division_id not in authorized:
                raise serializers.ValidationError({
                    'work_order': 'Supervisors can only propose changes for WOs in divisions where they operate.',
                })
            assignee = attrs.get('proposed_assigned_to')
            if assignee and assignee.division_id not in authorized:
                raise serializers.ValidationError({
                    'proposed_assigned_to': 'Cross-division assignment is not allowed for supervisors.',
                })
            for member in attrs.get('proposed_assigned_crew') or []:
                if member.division_id not in authorized:
                    raise serializers.ValidationError({
                        'proposed_assigned_crew': 'Cross-division crew member.',
                    })
        return attrs


class PlanningProposalReadSerializer(serializers.Serializer):
    """Read-only payload for proposals list/detail responses."""

    @classmethod
    def to_dict(cls, proposal):
        wo = proposal.work_order
        assignee = proposal.proposed_assigned_to
        crew_ids = list(proposal.proposed_assigned_crew.values_list('id', flat=True))
        return {
            'id': str(proposal.id),
            'work_order': {
                'id': str(wo.id),
                'number': wo.number,
                'title': wo.title,
                'priority': wo.priority,
                'status': wo.status,
                'division_id': str(wo.division_id),
                'updated_at': wo.updated_at.isoformat(),
            },
            'source': proposal.source,
            'status': proposal.status,
            'proposed_window_start': (
                proposal.proposed_window_start.isoformat()
                if proposal.proposed_window_start else None
            ),
            'proposed_window_end': (
                proposal.proposed_window_end.isoformat()
                if proposal.proposed_window_end else None
            ),
            'proposed_assigned_to': (
                {
                    'id': str(assignee.id),
                    'name': (assignee.get_full_name() or assignee.username).strip(),
                    'role': assignee.role,
                    'division_id': str(assignee.division_id) if assignee.division_id else None,
                } if assignee else None
            ),
            'proposed_assigned_crew_ids': [str(cid) for cid in crew_ids],
            'proposed_cancellation': proposal.proposed_cancellation,
            'rationale': proposal.rationale,
            'confidence': proposal.confidence,
            'metadata': proposal.metadata,
            'created_by_id': str(proposal.created_by_id) if proposal.created_by_id else None,
            'created_at': proposal.created_at.isoformat(),
            'expires_at': proposal.expires_at.isoformat(),
            'decided_by_id': str(proposal.decided_by_id) if proposal.decided_by_id else None,
            'decided_at': proposal.decided_at.isoformat() if proposal.decided_at else None,
            'decision_notes': proposal.decision_notes,
        }


class ProposalDecisionSerializer(serializers.Serializer):
    """Body for apply/reject — both accept an optional decision_notes string."""
    decision_notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
