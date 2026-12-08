import django_filters
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.models import User
from core.audit import log_change
from core.permissions import HasCompanyAccess, IsPlannerOrAbove

from .models import (
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenanceProcedure,
    PlanProcedure,
    RemedyCode,
    WorkOrder,
    WorkOrderProcedureSnapshot,
    WorkOrderStatusLog,
)
from .serializers import (
    AttachProcedureToPlanSerializer,
    CauseCodeSerializer,
    ChecklistResponseSerializer,
    ChecklistResponseWriteSerializer,
    ChecklistTemplateSerializer,
    DuplicateProcedureSerializer,
    FailureCodeSerializer,
    MaintenancePlanDetailSerializer,
    MaintenancePlanListSerializer,
    MaintenancePlanWriteSerializer,
    MaintenanceProcedureDetailSerializer,
    MaintenanceProcedureListSerializer,
    MaintenanceProcedureWriteSerializer,
    RegenerateSnapshotSerializer,
    RemedyCodeSerializer,
    WorkOrderAssignSerializer,
    WorkOrderCompleteSerializer,
    WorkOrderCreateSerializer,
    WorkOrderDetailSerializer,
    WorkOrderListSerializer,
    WorkOrderPauseSerializer,
    WorkOrderRescheduleSerializer,
    WorkOrderStatusLogSerializer,
    WorkOrderUpdateSerializer,
)
from .services import (
    REGENERATABLE_STATUSES,
    WorkOrderStatusConflict,
    create_or_replace_procedure_snapshot,
    duplicate_procedure as duplicate_procedure_service,
    ensure_checklist_response_not_stale,
    ensure_work_order_not_stale,
    submit_checklist_responses,
    transition_work_order,
)


def _log_transition(work_order, from_status, to_status, user, reason=None):
    WorkOrderStatusLog.objects.create(
        work_order=work_order,
        from_status=from_status,
        to_status=to_status,
        changed_by=user,
        reason=reason,
    )


def _extract_sync_metadata(payload):
    if not isinstance(payload, dict):
        return None, False

    nested = payload.get('data', {})
    if not isinstance(nested, dict):
        nested = {}

    client_updated_at = payload.get('client_updated_at') or nested.get('client_updated_at')
    force_override = bool(payload.get('force_override') or nested.get('force_override'))
    return client_updated_at, force_override


class WorkOrderFilter(django_filters.FilterSet):
    status = django_filters.BaseInFilter(field_name='status')
    priority = django_filters.BaseInFilter(field_name='priority')
    maintenance_type = django_filters.BaseInFilter(field_name='maintenance_type')
    assigned_to = django_filters.UUIDFilter(field_name='assigned_to')
    equipment = django_filters.UUIDFilter(field_name='equipment')
    division = django_filters.UUIDFilter(field_name='division')
    requires_oem = django_filters.BooleanFilter(field_name='requires_oem')

    class Meta:
        model = WorkOrder
        fields = ['status', 'priority', 'maintenance_type', 'assigned_to', 'equipment', 'division', 'requires_oem']


class WorkOrderViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = WorkOrder.objects.none()
    filterset_class = WorkOrderFilter
    search_fields = ['number', 'title', 'description', 'equipment__code', 'equipment__name']
    ordering_fields = ['created_at', 'window_ideal', 'priority', 'status']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return WorkOrderDetailSerializer
        if self.action == 'create':
            return WorkOrderCreateSerializer
        if self.action in ('update', 'partial_update'):
            return WorkOrderUpdateSerializer
        if self.action == 'regenerate_snapshot':
            return RegenerateSnapshotSerializer
        return WorkOrderListSerializer

    def get_permissions(self):
        # Bloque 2.A.4 — regenerate-snapshot exige PLANNER+ (un técnico no
        # puede invalidar el snapshot que su supervisor congeló para él).
        # El resto del viewset mantiene HasCompanyAccess: las transiciones
        # ya tienen sus propios chequeos de rol en transition_work_order /
        # los serializers de update.
        if self.action == 'regenerate_snapshot':
            return [HasCompanyAccess(), IsPlannerOrAbove()]
        return super().get_permissions()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return WorkOrder.objects.none()
        qs = WorkOrder.objects.filter(
            company=self.request.user.company_id,
        ).select_related('equipment', 'assigned_to', 'division')

        user = self.request.user
        if not user.has_effective_role('SUPERINTENDENT'):
            authorized = user.authorized_division_ids
            if authorized:
                qs = qs.filter(division_id__in=authorized)

        # Date range filter
        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            qs = qs.filter(window_start__gte=date_from)
        if date_to:
            qs = qs.filter(window_end__lte=date_to)

        return qs

    def perform_create(self, serializer):
        wo = serializer.save()
        if wo.procedure_id:
            create_or_replace_procedure_snapshot(
                wo,
                procedure=wo.procedure,
                regenerated_by=self.request.user,
                reason='Initial snapshot at WO creation',
            )

    def perform_update(self, serializer):
        had_procedure = bool(serializer.instance.procedure_id)
        wo = serializer.save()
        # First-time procedure assignment (e.g. PLANNER assigning a procedure
        # to a corrective WO that was created without one) creates the
        # initial snapshot. Changing an already-assigned procedure does NOT
        # regenerate here — that's the explicit job of the regenerate-
        # snapshot endpoint (Bloque 2.A.4) which requires a motivation.
        if not had_procedure and wo.procedure_id:
            create_or_replace_procedure_snapshot(
                wo,
                procedure=wo.procedure,
                regenerated_by=self.request.user,
                reason='Initial snapshot on first procedure assignment',
            )

    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        wo = self.get_object()
        client_updated_at, force_override = _extract_sync_metadata(request.data)
        ensure_work_order_not_stale(wo, client_updated_at=client_updated_at, force_override=force_override)

        wo = transition_work_order(
            wo,
            WorkOrder.Status.IN_PROGRESS,
            request.user,
        )
        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'])
    def pause(self, request, pk=None):
        serializer = WorkOrderPauseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        wo = self.get_object()
        client_updated_at, force_override = _extract_sync_metadata(request.data)
        ensure_work_order_not_stale(wo, client_updated_at=client_updated_at, force_override=force_override)

        wo = transition_work_order(
            wo,
            WorkOrder.Status.ON_HOLD,
            request.user,
            reason=serializer.validated_data['reason'],
        )
        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        wo = self.get_object()
        client_updated_at, force_override = _extract_sync_metadata(request.data)
        ensure_work_order_not_stale(wo, client_updated_at=client_updated_at, force_override=force_override)

        payload = request.data if isinstance(request.data, dict) else {}
        classification_data = {
            k: v for k, v in payload.items()
            if k in ('failure_code', 'cause_code', 'remedy_code')
        }
        serializer = WorkOrderCompleteSerializer(
            data=classification_data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        is_corrective = wo.maintenance_type.startswith('CM_')
        failure_code = validated.get('failure_code', None) if 'failure_code' in validated else None
        if is_corrective and failure_code is None and wo.failure_code_id is None:
            return Response(
                {'failure_code': [
                    'Las OTs correctivas requieren clasificar el modo de falla antes de cerrarse.',
                ]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        update_fields = []
        for field in ('failure_code', 'cause_code', 'remedy_code'):
            if field in validated:
                setattr(wo, field, validated[field])
                update_fields.append(field)
        if update_fields:
            update_fields.append('updated_at')
            wo.save(update_fields=update_fields)

        wo = transition_work_order(
            wo,
            WorkOrder.Status.COMPLETED,
            request.user,
        )
        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        wo = self.get_object()
        client_updated_at, force_override = _extract_sync_metadata(request.data)
        ensure_work_order_not_stale(wo, client_updated_at=client_updated_at, force_override=force_override)

        wo = transition_work_order(
            wo,
            WorkOrder.Status.CLOSED,
            request.user,
        )
        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'])
    def reschedule(self, request, pk=None):
        wo = self.get_object()
        if not wo.can_transition_to('RESCHEDULED'):
            return Response(
                {'detail': f'Cannot reschedule from status {wo.status}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = WorkOrderRescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        old_status = wo.status
        if wo.original_window_end is None:
            wo.original_window_end = wo.window_end
        wo.window_start = data['window_start']
        wo.window_ideal = data['window_ideal']
        wo.window_end = data['window_end']
        wo.reschedule_reason = data['reason']
        wo.rescheduled_by = request.user
        wo.reschedule_count += 1
        wo.status = WorkOrder.Status.RESCHEDULED
        wo.save()
        _log_transition(wo, old_status, wo.status, request.user, data['reason'])
        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        wo = self.get_object()
        serializer = WorkOrderAssignSerializer(
            data=request.data,
            context={'request': request, 'work_order': wo},
        )
        serializer.is_valid(raise_exception=True)

        wo.assigned_to = User.objects.get(
            id=serializer.validated_data['assigned_to'],
            company=request.user.company_id,
        )
        crew_ids = serializer.validated_data.get('crew', [])
        wo.save(update_fields=['assigned_to', 'updated_at'])
        if crew_ids:
            wo.assigned_crew.set(
                User.objects.filter(id__in=crew_ids, company=request.user.company_id),
            )

        # Auto-transition to SCHEDULED if PLANNED
        if wo.status == WorkOrder.Status.PLANNED:
            old_status = wo.status
            wo.status = WorkOrder.Status.SCHEDULED
            wo.save(update_fields=['status', 'updated_at'])
            _log_transition(wo, old_status, wo.status, request.user)

        return Response(WorkOrderDetailSerializer(wo).data)

    @action(detail=True, methods=['post'], url_path='checklist')
    def submit_checklist(self, request, pk=None):
        wo = self.get_object()
        items = request.data if isinstance(request.data, list) else [request.data]
        validated_items = []
        for item_data in items:
            serializer = ChecklistResponseWriteSerializer(
                data=item_data,
                context={'request': request, 'work_order': wo},
            )
            serializer.is_valid(raise_exception=True)

            client_updated_at, force_override = _extract_sync_metadata(item_data if isinstance(item_data, dict) else {})
            ensure_checklist_response_not_stale(
                wo,
                serializer.validated_data['_template'],
                client_updated_at=client_updated_at,
                force_override=force_override,
            )
            validated_items.append(serializer.validated_data)

        responses = submit_checklist_responses(wo, validated_items, request.user)

        from .serializers import ChecklistResponseSerializer
        return Response(
            ChecklistResponseSerializer(responses, many=True).data,
            status=status.HTTP_201_CREATED,
        )


    @action(
        detail=True,
        methods=['post'],
        url_path='regenerate-snapshot',
    )
    def regenerate_snapshot(self, request, pk=None):
        """Regenerate the OT's procedure snapshot against the live procedure.

        Phase 2 Bloque 2.A.4 — symmetric to the implicit snapshot creation in
        ``perform_create`` / ``perform_update``: when a planner detects an
        error in the procedure between OT emission and execution (typo, bad
        torque value, missing step), this endpoint re-serializes the live
        procedure into the immutable payload and stamps who/when/why on the
        snapshot row, with the motivation surfaced in the audit changes dict.

        Restrictions:
        - Only PLANNER+ (technicians can't invalidate their own checklist).
        - Only WOs that have not yet started: REQUESTED, PLANNED, SCHEDULED,
          RESCHEDULED. After IN_PROGRESS the technician is already executing
          against the snapshot — silently swapping it would corrupt the
          execution context (409 instead of 400 because the request itself
          is well-formed).
        - WO must already have a procedure linked (400 — pre-condition on
          the data, not on the status).
        """
        wo = self.get_object()

        if wo.procedure_id is None:
            # Direct Response (not raise ValidationError) to keep the body
            # as `{'detail': '<str>'}` — DRF's ValidationError wraps dict
            # values in lists, breaking the documented shape.
            return Response(
                {
                    'detail': (
                        'Esta OT no tiene procedimiento asociado. Asígnalo '
                        'primero antes de regenerar el snapshot.'
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if wo.status not in REGENERATABLE_STATUSES:
            allowed = ', '.join(sorted(s.value for s in REGENERATABLE_STATUSES))
            raise WorkOrderStatusConflict(detail=(
                f'No se puede regenerar el snapshot en estado {wo.status}. '
                f'Estados permitidos: {allowed}.'
            ))

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data['reason']

        try:
            previous_snapshot = wo.procedure_snapshot
        except WorkOrderProcedureSnapshot.DoesNotExist:
            previous_snapshot = None
        previous_version = (
            previous_snapshot.snapshot_data.get('procedure_version')
            if previous_snapshot is not None else None
        )

        with transaction.atomic():
            snapshot = create_or_replace_procedure_snapshot(
                wo,
                procedure=wo.procedure,
                regenerated_by=request.user,
                reason=reason,
            )
            log_change(
                snapshot,
                action='UPDATE',
                changes={
                    'regeneration_reason': reason,
                    'work_order_id': str(wo.id),
                    'previous_procedure_version': previous_version,
                    'new_procedure_version': snapshot.snapshot_data.get(
                        'procedure_version',
                    ),
                },
            )

        return Response({
            'snapshot_id': str(snapshot.id),
            'regenerated_at': snapshot.regenerated_at.isoformat(),
            'regenerated_by': {
                'id': str(request.user.id),
                'name': request.user.get_full_name() or request.user.username,
            },
            'regeneration_reason': reason,
            'procedure_version': snapshot.snapshot_data.get('procedure_version'),
            'previous_procedure_version': previous_version,
        })

    @action(detail=True, methods=['get'], url_path='export/pdf')
    def export_pdf(self, request, pk=None):
        """Return a PDF closure report for the work order."""
        from django.http import HttpResponse
        from .export import render_work_order_pdf

        wo = (
            self.get_queryset()
            .select_related(
                'company', 'division', 'equipment', 'assigned_to',
                'failure_code', 'cause_code', 'remedy_code',
            )
            .prefetch_related('checklist_responses__template')
            .get(pk=pk)
        )
        pdf = render_work_order_pdf(wo)
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{wo.number}.pdf"'
        return response

    @action(detail=True, methods=['post'], url_path='checklist/(?P<template_id>[^/.]+)/generate-wo')
    def generate_wo_from_step(self, request, pk=None, template_id=None):
        """Manually generate a WO from a checklist step."""
        wo = self.get_object()
        try:
            template = ChecklistTemplate.objects.get(id=template_id)
            response = ChecklistResponse.objects.get(work_order=wo, template=template)
        except (ChecklistTemplate.DoesNotExist, ChecklistResponse.DoesNotExist):
            return Response({'detail': 'Step or response not found.'}, status=status.HTTP_404_NOT_FOUND)

        if response.generated_work_order:
            return Response({'detail': 'WO already generated for this step.'}, status=status.HTTP_400_BAD_REQUEST)

        from .services import generate_wo_from_checklist
        new_wo = generate_wo_from_checklist(wo, template, response, request.user)
        return Response({
            'generated_wo_id': str(new_wo.id),
            'generated_wo_number': new_wo.number,
        }, status=status.HTTP_201_CREATED)


class MaintenancePlanViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = MaintenancePlan.objects.none()
    search_fields = ['code', 'name']
    filterset_fields = ['maintenance_type', 'is_active']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return MaintenancePlanDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return MaintenancePlanWriteSerializer
        if self.action == 'attach_procedure':
            return AttachProcedureToPlanSerializer
        return MaintenancePlanListSerializer

    def get_permissions(self):
        # Bloque 2.A.7 — attach/detach son CUD sobre la M2M y exigen
        # PLANNER+ (mismo nivel que crear el plan o el procedure).
        # list/retrieve siguen bajo HasCompanyAccess (lectura).
        if self.action in ('attach_procedure', 'detach_procedure'):
            return [HasCompanyAccess(), IsPlannerOrAbove()]
        return super().get_permissions()

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return MaintenancePlan.objects.none()
        return MaintenancePlan.objects.filter(
            company=self.request.user.company_id,
        ).prefetch_related('plan_equipment', 'triggers', 'procedures')

    @action(detail=True, methods=['post'], url_path='procedures')
    def attach_procedure(self, request, pk=None):
        """Bloque 2.A.7 — POST /maintenance-plans/<id>/procedures/.

        Idempotent attach of a procedure to a plan via the
        ``PlanProcedure`` through model. Body:
        ``{procedure_id, order?, frequency_override?}``.

        - 201 if the link was created, 200 if it already existed (the
          existing row is returned without overwriting order /
          frequency_override).
        - 400 if the procedure belongs to another tenant.
        - 404 if the plan is not visible to the requester (cross-tenant
          plan id falls through ``get_object`` to 404, no leak).
        - Default ``order``: ``MAX(plan_procedures.order) + 1`` if not
          provided in body.
        - Audit log entry is emitted automatically because
          ``PlanProcedure`` is registered in ``maintenance/apps.py``.
        """
        plan = self.get_object()  # company-scoped via get_queryset
        serializer = self.get_serializer(
            data=request.data,
            context={'company_id': request.user.company_id},
        )
        serializer.is_valid(raise_exception=True)

        procedure_id = serializer.validated_data['procedure_id']
        explicit_order = serializer.validated_data.get('order')
        frequency_override = serializer.validated_data.get('frequency_override')

        with transaction.atomic():
            if explicit_order is None:
                last = PlanProcedure.objects.filter(plan=plan).aggregate(
                    Max('order'),
                )['order__max']
                effective_order = (last or 0) + 1
            else:
                effective_order = explicit_order

            link, created = PlanProcedure.objects.get_or_create(
                plan=plan,
                procedure_id=procedure_id,
                defaults={
                    'order': effective_order,
                    'frequency_override': frequency_override,
                },
            )

        return Response(
            {
                'id': str(link.id),
                'plan_id': str(plan.id),
                'procedure_id': str(link.procedure_id),
                'order': link.order,
                'frequency_override': link.frequency_override,
                'created': created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(
        detail=True, methods=['delete'],
        url_path=r'procedures/(?P<procedure_id>[^/.]+)',
    )
    def detach_procedure(self, request, pk=None, procedure_id=None):
        """Bloque 2.A.7 — DELETE /maintenance-plans/<id>/procedures/<procedure_id>/.

        Removes the ``PlanProcedure`` row linking a procedure to a
        plan. Returns 204 on success, 404 if no such link exists (or
        if either plan or procedure are out of tenant scope — we do
        not leak existence). Audit log entry is emitted automatically
        on delete via the post_delete signal of ``PlanProcedure``.
        """
        plan = self.get_object()  # company-scoped (404 if cross-tenant)
        try:
            link = PlanProcedure.objects.get(
                plan=plan, procedure_id=procedure_id,
            )
        except PlanProcedure.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        link.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MaintenanceProcedureViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = MaintenanceProcedure.objects.none()
    search_fields = ['name']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return MaintenanceProcedureDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return MaintenanceProcedureWriteSerializer
        if self.action == 'duplicate':
            return DuplicateProcedureSerializer
        return MaintenanceProcedureListSerializer

    def get_permissions(self):
        # Bloque 2.A.5 — duplicar exige PLANNER+ (mismo nivel que crear
        # un procedimiento desde cero). El resto del viewset mantiene
        # HasCompanyAccess; CUD sobre el procedure ya está cubierto por
        # el endpoint estándar.
        if self.action == 'duplicate':
            return [HasCompanyAccess(), IsPlannerOrAbove()]
        return super().get_permissions()

    def get_queryset(self):
        # Phase 2 Bloque 2.A.6.b — scope por ``company`` directo.
        # Antes era ``plan__company`` (legacy FK 1:1); procedures
        # huérfanos sin plan (creados via POST sin plan a partir
        # de 2.A.6.b) ahora son visibles vía company directo.
        if getattr(self, 'swagger_fake_view', False):
            return MaintenanceProcedure.objects.none()
        return MaintenanceProcedure.objects.filter(
            company=self.request.user.company_id,
        ).prefetch_related(
            'checklist_items',
            'required_specialties',
            'plan_procedures__plan',
        )

    def perform_create(self, serializer):
        # Phase 2 Bloque 2.A.6.b — la company se inyecta en el save
        # desde el request user. El WriteSerializer ya rechaza
        # ``plan`` en body con 400; el procedure recién creado nace
        # huérfano (sin plan, sin PlanProcedure) — la asociación a
        # un plan se hace via el endpoint dedicado en 2.A.7.
        serializer.save(company=self.request.user.company)

    @action(detail=True, methods=['post'], url_path='duplicate')
    def duplicate(self, request, pk=None):
        """Bloque 2.A.5 — atomic copy of a procedure under a new name.

        The duplicate inherits the legacy ``plan`` FK from the source
        (still nullable from 2.A.6.b but typically populated for rows
        created before that block) but is NOT linked into any
        ``PlanProcedure`` row — the planner must explicitly add it
        to plans afterwards. version starts at 1; checklist_items
        keep their order, types, and depends_on graph (remapped to
        the new UUIDs). See ``services.duplicate_procedure``.
        """
        source = self.get_object()  # company-scoped via get_queryset

        serializer = self.get_serializer(
            data=request.data,
            context={'company_id': request.user.company_id},
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            new_procedure = duplicate_procedure_service(
                source=source,
                new_name=serializer.validated_data['name'],
                duplicated_by=request.user,
            )

        return Response(
            {
                'id': str(new_procedure.id),
                'name': new_procedure.name,
                'version': new_procedure.version,
                'estimated_duration_minutes': new_procedure.estimated_duration_minutes,
                'required_specialties': [
                    {'id': str(s.id), 'code': s.code, 'name': s.name}
                    for s in new_procedure.required_specialties.all()
                ],
                'checklist_items_count': new_procedure.checklist_items.count(),
                'source_procedure_id': str(source.id),
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'], url_path='checklist-items')
    def add_checklist_item(self, request, pk=None):
        procedure = self.get_object()
        payload = dict(request.data)
        payload['procedure'] = str(procedure.id)
        if 'order' not in payload or payload['order'] in (None, ''):
            from django.db.models import Max
            last = procedure.checklist_items.aggregate(Max('order'))['order__max']
            payload['order'] = (last or 0) + 1
        serializer = ChecklistTemplateSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='reorder')
    def reorder_checklist(self, request, pk=None):
        """Reorder checklist items. Expects {"items": [<id1>, <id2>, ...]}."""
        procedure = self.get_object()
        item_ids = request.data.get('items') or []
        if not isinstance(item_ids, list):
            return Response(
                {'detail': 'items must be a list of template ids.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Validate ownership
        owned = set(
            str(pk) for pk in procedure.checklist_items.values_list('id', flat=True)
        )
        for tid in item_ids:
            if str(tid) not in owned:
                return Response(
                    {'detail': f'Item {tid} does not belong to this procedure.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        for idx, tid in enumerate(item_ids, start=1):
            ChecklistTemplate.objects.filter(id=tid).update(order=idx)
        return Response({'status': 'ok', 'reordered': len(item_ids)})


class ChecklistTemplateViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = ChecklistTemplate.objects.none()
    serializer_class = ChecklistTemplateSerializer
    filterset_fields = ['procedure']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ChecklistTemplate.objects.none()
        return ChecklistTemplate.objects.filter(
            procedure__company=self.request.user.company_id,
        ).select_related('procedure')

    def perform_create(self, serializer):
        procedure = serializer.validated_data['procedure']
        if procedure.company_id != self.request.user.company_id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('El procedimiento no pertenece a tu empresa.')
        serializer.save()


class _CompanyScopedTaxonomyMixin:
    """Shared CRUD behavior for company-scoped taxonomy codes."""
    permission_classes = [HasCompanyAccess]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return self.queryset.model.objects.none()
        return self.queryset.model.objects.filter(company=self.request.user.company_id)

    def perform_create(self, serializer):
        code = serializer.validated_data.get('code')
        model = self.queryset.model
        if model.objects.filter(company=self.request.user.company_id, code=code).exists():
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'code': 'Ya existe un código con este valor.'})
        serializer.save(company=self.request.user.company)

    def perform_update(self, serializer):
        code = serializer.validated_data.get('code')
        if code:
            model = self.queryset.model
            qs = model.objects.filter(company=self.request.user.company_id, code=code).exclude(pk=serializer.instance.pk)
            if qs.exists():
                from rest_framework.exceptions import ValidationError
                raise ValidationError({'code': 'Ya existe un código con este valor.'})
        serializer.save()


class FailureCodeViewSet(_CompanyScopedTaxonomyMixin, viewsets.ModelViewSet):
    serializer_class = FailureCodeSerializer
    queryset = FailureCode.objects.all()
    filterset_fields = ['category']
    search_fields = ['code', 'description']


class CauseCodeViewSet(_CompanyScopedTaxonomyMixin, viewsets.ModelViewSet):
    serializer_class = CauseCodeSerializer
    queryset = CauseCode.objects.all()
    search_fields = ['code', 'description']


class RemedyCodeViewSet(_CompanyScopedTaxonomyMixin, viewsets.ModelViewSet):
    serializer_class = RemedyCodeSerializer
    queryset = RemedyCode.objects.all()
    search_fields = ['code', 'description']


# ---------------------------------------------------------------------------
# Stage 8 — browsable history
# ---------------------------------------------------------------------------

class ChecklistResponseHistoryFilter(django_filters.FilterSet):
    work_order = django_filters.UUIDFilter(field_name='work_order_id')
    equipment = django_filters.UUIDFilter(field_name='work_order__equipment_id')
    completed_by = django_filters.UUIDFilter(field_name='completed_by_id')
    date_from = django_filters.IsoDateTimeFilter(field_name='completed_at', lookup_expr='gte')
    date_to = django_filters.IsoDateTimeFilter(field_name='completed_at', lookup_expr='lte')
    is_within_spec = django_filters.BooleanFilter(field_name='is_within_spec')

    class Meta:
        model = ChecklistResponse
        fields = ['work_order', 'equipment', 'completed_by', 'date_from', 'date_to', 'is_within_spec']


class ChecklistResponseHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Stage 8 — browsable checklist history across work orders."""

    permission_classes = [HasCompanyAccess]
    serializer_class = ChecklistResponseSerializer
    queryset = ChecklistResponse.objects.none()
    filterset_class = ChecklistResponseHistoryFilter
    ordering_fields = ['completed_at', 'work_order__number']
    ordering = ['-completed_at']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ChecklistResponse.objects.none()
        qs = ChecklistResponse.objects.filter(
            work_order__company=self.request.user.company_id,
        ).select_related(
            'work_order', 'work_order__equipment', 'template', 'completed_by', 'generated_work_order',
        )
        user = self.request.user
        if not user.has_effective_role('SUPERINTENDENT'):
            authorized = user.authorized_division_ids
            if authorized:
                qs = qs.filter(work_order__division_id__in=authorized)
        return qs


class WorkOrderStatusLogHistoryFilter(django_filters.FilterSet):
    work_order = django_filters.UUIDFilter(field_name='work_order_id')
    changed_by = django_filters.UUIDFilter(field_name='changed_by_id')
    date_from = django_filters.IsoDateTimeFilter(field_name='changed_at', lookup_expr='gte')
    date_to = django_filters.IsoDateTimeFilter(field_name='changed_at', lookup_expr='lte')

    class Meta:
        model = WorkOrderStatusLog
        fields = ['work_order', 'changed_by', 'date_from', 'date_to']


class WorkOrderStatusLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Stage 8 — browsable cross-WO status log."""

    permission_classes = [HasCompanyAccess]
    serializer_class = WorkOrderStatusLogSerializer
    queryset = WorkOrderStatusLog.objects.none()
    filterset_class = WorkOrderStatusLogHistoryFilter
    ordering_fields = ['changed_at']
    ordering = ['-changed_at']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return WorkOrderStatusLog.objects.none()
        qs = WorkOrderStatusLog.objects.filter(
            work_order__company=self.request.user.company_id,
        ).select_related('work_order', 'work_order__equipment', 'changed_by')
        user = self.request.user
        if not user.has_effective_role('SUPERINTENDENT'):
            authorized = user.authorized_division_ids
            if authorized:
                qs = qs.filter(work_order__division_id__in=authorized)
        return qs
