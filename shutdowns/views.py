from collections import defaultdict

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess, IsPlannerOrAbove
from maintenance.models import WorkOrder

from .models import (
    ExternalProvider,
    PlannedShutdown,
    ShutdownPhase,
    ShutdownWorkOrder,
)
from .serializers import (
    ExternalProviderSerializer,
    ExternalProviderWriteSerializer,
    PlannedShutdownDetailSerializer,
    PlannedShutdownListSerializer,
    PlannedShutdownWriteSerializer,
    ShutdownAddWorkOrderSerializer,
    ShutdownPhaseSerializer,
    ShutdownWorkOrderSerializer,
)
from .services import build_gantt_data, calculate_critical_path, check_readiness


def _would_create_cycle(new_swo_id: str, dep_ids: list, existing_deps: dict) -> bool:
    """DFS to detect if adding dep_ids to new_swo_id creates a cycle.

    existing_deps maps swo_id -> list[swo_id] already recorded. We simulate
    adding new_swo_id -> dep_ids and try to reach new_swo_id from any dep.
    """
    graph = defaultdict(list, {k: list(v) for k, v in existing_deps.items()})
    graph[new_swo_id].extend(dep_ids)

    visited = set()

    def dfs(node, target):
        if node == target:
            return True
        if node in visited:
            return False
        visited.add(node)
        for nxt in graph.get(node, []):
            if dfs(nxt, target):
                return True
        return False

    for dep in dep_ids:
        if dfs(dep, new_swo_id):
            return True
    return False


class PlannedShutdownViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = PlannedShutdown.objects.none()
    search_fields = ['code', 'name']
    filterset_fields = ['status', 'shutdown_type', 'division']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return PlannedShutdownDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return PlannedShutdownWriteSerializer
        return PlannedShutdownListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PlannedShutdown.objects.none()
        return PlannedShutdown.objects.filter(
            company=self.request.user.company_id,
        ).select_related('division', 'coordinator', 'approved_by').prefetch_related('equipment')

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        shutdown = self.get_object()
        if shutdown.status not in ('PLANNING', 'DRAFT'):
            return Response({'detail': 'Can only approve from DRAFT or PLANNING status.'}, status=status.HTTP_400_BAD_REQUEST)
        shutdown.status = PlannedShutdown.Status.APPROVED
        shutdown.approved_by = request.user
        shutdown.save(update_fields=['status', 'approved_by', 'updated_at'])
        return Response(PlannedShutdownDetailSerializer(shutdown).data)

    @action(detail=True, methods=['get'])
    def gantt(self, request, pk=None):
        shutdown = self.get_object()
        data = build_gantt_data(shutdown)
        return Response(data)

    @action(detail=True, methods=['get'], url_path='critical-path')
    def critical_path(self, request, pk=None):
        shutdown = self.get_object()
        data = calculate_critical_path(shutdown)
        return Response(data)

    @action(detail=True, methods=['get'])
    def readiness(self, request, pk=None):
        shutdown = self.get_object()
        data = check_readiness(shutdown)
        return Response(data)

    @action(detail=True, methods=['post'], url_path='work-orders')
    def add_work_order(self, request, pk=None):
        shutdown = self.get_object()
        serializer = ShutdownAddWorkOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        try:
            phase = ShutdownPhase.objects.get(id=d['phase'], shutdown=shutdown)
        except ShutdownPhase.DoesNotExist:
            return Response(
                {'phase': 'La fase no pertenece a este shutdown.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            wo = WorkOrder.objects.get(id=d['work_order'], company=request.user.company_id)
        except WorkOrder.DoesNotExist:
            return Response(
                {'work_order': 'La OT no existe o no pertenece a tu empresa.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dep_ids = d.get('depends_on') or []
        if dep_ids:
            valid_deps = set(
                str(swo_id) for swo_id in ShutdownWorkOrder.objects.filter(
                    id__in=dep_ids, shutdown=shutdown,
                ).values_list('id', flat=True)
            )
            for dep in dep_ids:
                if str(dep) not in valid_deps:
                    return Response(
                        {'depends_on': f'Dependencia {dep} no pertenece a este shutdown.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        swo = ShutdownWorkOrder.objects.create(
            shutdown=shutdown, phase=phase, work_order=wo,
            sequence=d['sequence'], notes=d.get('notes', ''),
        )
        if dep_ids:
            # cycle detection (deps already validated above)
            existing_deps = defaultdict(list)
            for s_id, d_id in ShutdownWorkOrder.depends_on.through.objects.filter(
                from_shutdownworkorder__shutdown=shutdown,
            ).values_list('from_shutdownworkorder_id', 'to_shutdownworkorder_id'):
                existing_deps[str(s_id)].append(str(d_id))
            if _would_create_cycle(str(swo.id), [str(x) for x in dep_ids], existing_deps):
                swo.delete()
                return Response(
                    {'depends_on': 'Las dependencias indicadas crean un ciclo.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            swo.depends_on.set(ShutdownWorkOrder.objects.filter(id__in=dep_ids))

        return Response(ShutdownWorkOrderSerializer(swo).data, status=status.HTTP_201_CREATED)


class ShutdownPhaseViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = ShutdownPhase.objects.none()
    serializer_class = ShutdownPhaseSerializer
    filterset_fields = ['shutdown']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ShutdownPhase.objects.none()
        return ShutdownPhase.objects.filter(
            shutdown__company=self.request.user.company_id,
        ).select_related('shutdown')

    def perform_create(self, serializer):
        shutdown = serializer.validated_data['shutdown']
        if shutdown.company_id != self.request.user.company_id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('El shutdown no pertenece a tu empresa.')
        serializer.save()


class ExternalProviderViewSet(viewsets.ModelViewSet):
    queryset = ExternalProvider.objects.none()
    search_fields = ['name', 'specialty']
    filterset_fields = ['is_active']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return ExternalProviderWriteSerializer
        return ExternalProviderSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ExternalProvider.objects.none()
        qs = ExternalProvider.objects.filter(company=self.request.user.company_id)
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])
