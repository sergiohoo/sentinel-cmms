from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response

from core.permissions import (
    HasCompanyAccess,
    IsPlannerOrAbove,
    IsPlatformAdmin,
    IsPlatformAdminOrHasCompany,
)

from .models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRouteExecution,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaReading,
    ScadaSourceSystem,
    ScadaTag,
    UnitOfMeasure,
)
from .permissions import ScadaIngestionPermission, ScadaIngestionThrottle
from .serializers import (
    MeasurementPointDetailSerializer,
    MeasurementPointListSerializer,
    MeasurementPointWriteSerializer,
    PredictiveReadingSerializer,
    PredictiveReadingWriteSerializer,
    PredictiveRouteDetailSerializer,
    PredictiveRouteExecutionSerializer,
    PredictiveRouteListSerializer,
    PredictiveTechniqueSerializer,
    PredictiveTechniqueWriteSerializer,
    ScadaAlarmConfigSerializer,
    ScadaReadingSerializer,
    ScadaReadingWriteSerializer,
    ScadaSourceSystemSerializer,
    ScadaTagSerializer,
    UnitOfMeasureSerializer,
)
from .services import calculate_trend, get_equipment_health_summary


class PredictiveTechniqueViewSet(viewsets.ModelViewSet):
    queryset = PredictiveTechnique.objects.none()
    search_fields = ['code', 'name']
    filterset_fields = ['is_active']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return PredictiveTechniqueWriteSerializer
        return PredictiveTechniqueSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PredictiveTechnique.objects.none()
        qs = PredictiveTechnique.objects.filter(company=self.request.user.company_id)
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


class PredictiveRouteViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = PredictiveRoute.objects.none()

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return PredictiveRouteDetailSerializer
        return PredictiveRouteListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PredictiveRoute.objects.none()
        qs = PredictiveRoute.objects.filter(
            division__company=self.request.user.company_id, is_active=True,
        ).select_related('division', 'technique', 'assigned_to')
        technique = self.request.query_params.get('technique')
        if technique:
            qs = qs.filter(technique_id=technique)
        division = self.request.query_params.get('division')
        if division:
            qs = qs.filter(division_id=division)
        return qs

    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        """Start a route execution."""
        route = self.get_object()
        execution = PredictiveRouteExecution.objects.create(
            route=route,
            executed_by=request.user,
            started_at=timezone.now(),
            points_total=route.route_points.count(),
        )
        return Response(PredictiveRouteExecutionSerializer(execution).data, status=status.HTTP_201_CREATED)


class MeasurementPointViewSet(viewsets.ModelViewSet):
    queryset = MeasurementPoint.objects.none()
    filterset_fields = ['equipment', 'technique', 'alarm_type', 'is_active']
    search_fields = ['code', 'name']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return MeasurementPointDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return MeasurementPointWriteSerializer
        return MeasurementPointListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return MeasurementPoint.objects.none()
        qs = MeasurementPoint.objects.filter(
            equipment__area__division__company=self.request.user.company_id,
        ).select_related('equipment', 'technique').prefetch_related('readings')
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


class ScadaAlarmConfigViewSet(viewsets.ModelViewSet):
    serializer_class = ScadaAlarmConfigSerializer
    queryset = ScadaAlarmConfig.objects.none()
    filterset_fields = ['equipment', 'alarm_type', 'is_active', 'scada_tag']
    search_fields = ['parameter', 'description']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ScadaAlarmConfig.objects.none()
        qs = ScadaAlarmConfig.objects.filter(
            equipment__area__division__company=self.request.user.company_id,
        ).select_related(
            'equipment',
            'scada_tag',
            'scada_tag__source_system',
            'scada_tag__unit_of_measure',
            'unit_of_measure',
        )
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


class UnitOfMeasureViewSet(viewsets.ModelViewSet):
    """Stage F — global catalog of engineering units of measure.

    Read access is open to any authenticated user (tenant or platform) so
    that forms can populate selectors. Write access is restricted to
    PLATFORM_ADMIN because the catalog is cross-tenant and changes affect
    every company.
    """

    queryset = UnitOfMeasure.objects.none()
    serializer_class = UnitOfMeasureSerializer
    filterset_fields = ['category', 'is_active']
    search_fields = ['code', 'symbol', 'name']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsPlatformAdminOrHasCompany()]
        return [IsPlatformAdmin()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return UnitOfMeasure.objects.none()
        qs = UnitOfMeasure.objects.all()
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


def _is_platform_admin(user) -> bool:
    return bool(user and user.is_authenticated and getattr(user, 'role', None) == 'PLATFORM_ADMIN')


def _scoped_company_id(request):
    """Resolve the company scope for a request.

    Tenant users always see their own company. PLATFORM_ADMIN must pass
    ``?company=<id>`` (or ``company=<id>`` in a write payload) to target a
    specific tenant; absent the hint, the queryset is empty (fail-safe
    — never leak cross-tenant data from an admin panel without an
    explicit scope). Always returns a UUID so serializer validators that
    compare against ``equipment.area.division.company_id`` (also UUID)
    don't miss due to a type mismatch with the query-string value.
    """
    import uuid as _uuid
    user = request.user
    if _is_platform_admin(user):
        raw = request.query_params.get('company') or request.data.get('company')
        if not raw:
            return None
        try:
            return _uuid.UUID(str(raw))
        except (ValueError, TypeError):
            return None
    return getattr(user, 'company_id', None)


class ScadaSourceSystemViewSet(viewsets.ModelViewSet):
    """Stage F — per-tenant catalog of SCADA / PLC source systems.

    Accessible from the tenant flow (`/settings/scada-sources/`) by
    SUPERINTENDENT/PLANNER, and from the platform admin flow
    (`/admin/tenants/<id>/` → SCADA tab) by PLATFORM_ADMIN with
    ``?company=<tenant id>``.
    """

    queryset = ScadaSourceSystem.objects.none()
    serializer_class = ScadaSourceSystemSerializer
    filterset_fields = ['protocol', 'is_active']
    search_fields = ['code', 'name', 'vendor', 'host']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsPlatformAdminOrHasCompany()]
        if _is_platform_admin(self.request.user):
            return [IsPlatformAdmin()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ScadaSourceSystem.objects.none()
        company_id = _scoped_company_id(self.request)
        if not company_id:
            return ScadaSourceSystem.objects.none()
        qs = ScadaSourceSystem.objects.filter(
            company_id=company_id,
        ).prefetch_related('tags')
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['scope_company_id'] = _scoped_company_id(self.request)
        return ctx

    def perform_create(self, serializer):
        from core.models import Company
        company_id = _scoped_company_id(self.request)
        if not company_id:
            raise DRFValidationError({'company': 'Required when posting from the admin panel.'})
        company = Company.objects.get(id=company_id)
        serializer.save(company=company)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


class ScadaTagViewSet(viewsets.ModelViewSet):
    """Stage F — per-tenant master of SCADA tags per equipment.

    SUPERINTENDENT/PLANNER CRUD from the tenant flow. PLATFORM_ADMIN has
    the same capabilities from the admin panel via ``?company=<id>``.
    Creating a tag here (or inline from the alarm dialog) is the
    precondition for configuring a ScadaAlarmConfig.
    """

    queryset = ScadaTag.objects.none()
    serializer_class = ScadaTagSerializer
    filterset_fields = ['equipment', 'source_system', 'measurement_type', 'is_active']
    search_fields = ['tag_name', 'description']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsPlatformAdminOrHasCompany()]
        if _is_platform_admin(self.request.user):
            return [IsPlatformAdmin()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ScadaTag.objects.none()
        company_id = _scoped_company_id(self.request)
        if not company_id:
            return ScadaTag.objects.none()
        qs = ScadaTag.objects.filter(
            company_id=company_id,
        ).select_related('equipment', 'source_system', 'unit_of_measure')
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['scope_company_id'] = _scoped_company_id(self.request)
        return ctx

    def perform_create(self, serializer):
        from core.models import Company
        company_id = _scoped_company_id(self.request)
        if not company_id:
            raise DRFValidationError({'company': 'Required when posting from the admin panel.'})
        company = Company.objects.get(id=company_id)
        serializer.save(company=company)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])


class PredictiveRouteExecutionViewSet(viewsets.ReadOnlyModelViewSet):
    """Stage 8 — browsable historical route executions."""

    permission_classes = [HasCompanyAccess]
    serializer_class = PredictiveRouteExecutionSerializer
    queryset = PredictiveRouteExecution.objects.none()
    filterset_fields = ['route', 'executed_by', 'status']
    ordering_fields = ['started_at', 'completed_at']
    ordering = ['-started_at']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PredictiveRouteExecution.objects.none()
        qs = PredictiveRouteExecution.objects.filter(
            route__division__company=self.request.user.company_id,
        ).select_related('route', 'route__division', 'executed_by').prefetch_related('readings__point')

        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            qs = qs.filter(started_at__gte=date_from)
        if date_to:
            qs = qs.filter(started_at__lte=date_to)
        return qs


class PredictiveReadingViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = PredictiveReading.objects.none()

    def get_serializer_class(self):
        if self.action in ('create',):
            return PredictiveReadingWriteSerializer
        return PredictiveReadingSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return PredictiveReading.objects.none()
        qs = PredictiveReading.objects.filter(
            point__equipment__area__division__company=self.request.user.company_id,
        ).select_related('point', 'point__equipment', 'recorded_by', 'generated_work_order')
        point = self.request.query_params.get('point')
        if point:
            qs = qs.filter(point_id=point)
        return qs

    @action(detail=False, methods=['post'], url_path='batch')
    def batch_create(self, request):
        """Register multiple readings from a route execution."""
        items = request.data if isinstance(request.data, list) else request.data.get('readings', [])
        created = []
        for item_data in items:
            serializer = PredictiveReadingWriteSerializer(data=item_data, context={'request': request})
            serializer.is_valid(raise_exception=True)
            created.append(serializer.save())

        # Update route execution if provided
        if created and created[0].route_execution:
            execution = created[0].route_execution
            execution.points_measured = execution.readings.count()
            if execution.points_measured >= execution.points_total:
                execution.status = 'COMPLETED'
                execution.completed_at = timezone.now()
            else:
                execution.status = 'PARTIAL'
            execution.save()

        return Response(PredictiveReadingSerializer(created, many=True).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Function-based views
# ---------------------------------------------------------------------------

class ScadaReadingViewSet(viewsets.GenericViewSet):
    """SCADA reading ingestion + recent-readings read-back.

    - POST uses X-Scada-Token header (ScadaIngestionPermission). The token
      resolves the company; the serializer validates the equipment scope.
    - GET uses JWT (HasCompanyAccess) and returns the last N readings for
      the requested equipment/tag, scoped to the user's company.
    """

    queryset = ScadaReading.objects.none()

    def get_permissions(self):
        if self.action == 'create':
            return [ScadaIngestionPermission()]
        return [HasCompanyAccess()]

    def get_throttles(self):
        if self.action == 'create':
            return [ScadaIngestionThrottle()]
        return super().get_throttles()

    def get_serializer_class(self):
        if self.action == 'create':
            return ScadaReadingWriteSerializer
        return ScadaReadingSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ScadaReading.objects.none()
        user = self.request.user
        company_id = getattr(user, 'company_id', None)
        if not company_id:
            return ScadaReading.objects.none()
        qs = ScadaReading.objects.filter(
            equipment__area__division__company_id=company_id,
        ).select_related('equipment', 'alarm_triggered')
        equipment = self.request.query_params.get('equipment')
        if equipment:
            qs = qs.filter(equipment_id=equipment)
        tag = self.request.query_params.get('tag')
        if tag:
            qs = qs.filter(tag_name=tag)
        return qs

    def list(self, request):
        qs = self.get_queryset()
        try:
            limit = int(request.query_params.get('limit', '100'))
        except (TypeError, ValueError):
            limit = 100
        limit = max(1, min(limit, 500))
        readings = qs[:limit]
        return Response(ScadaReadingSerializer(readings, many=True).data)

    def retrieve(self, request, pk=None):
        reading = self.get_queryset().filter(pk=pk).first()
        if not reading:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(ScadaReadingSerializer(reading).data)

    def create(self, request):
        serializer = ScadaReadingWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        reading = serializer.save()
        return Response(ScadaReadingSerializer(reading).data, status=status.HTTP_201_CREATED)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def predictive_trends_view(request):
    """Trend analysis for an equipment's measurement points."""
    from assets.models import Equipment

    equipment_id = request.query_params.get('equipment')
    if not equipment_id:
        return Response({'detail': 'equipment parameter required.'}, status=status.HTTP_400_BAD_REQUEST)

    # Cross-tenant guard: reject equipment from another company with 404.
    if not Equipment.objects.filter(
        id=equipment_id,
        area__division__company_id=request.user.company_id,
    ).exists():
        return Response(status=status.HTTP_404_NOT_FOUND)

    points = MeasurementPoint.objects.filter(
        equipment_id=equipment_id, is_active=True,
    ).select_related('technique')

    result = []
    for point in points:
        readings = list(
            PredictiveReading.objects.filter(point=point)
            .order_by('reading_date')
            .values('id', 'value', 'condition', 'reading_date')[:20]
        )
        trend = calculate_trend(point)
        result.append({
            'point_id': str(point.id),
            'point_code': point.code,
            'point_name': point.name,
            'technique': point.technique.code,
            'parameter': point.parameter,
            'unit': point.unit,
            'alarm_type': point.alarm_type,
            'normal_min': float(point.normal_min) if point.normal_min is not None else None,
            'normal_max': float(point.normal_max) if point.normal_max is not None else None,
            'warning_value': float(point.warning_value) if point.warning_value is not None else None,
            'critical_value': float(point.critical_value) if point.critical_value is not None else None,
            'warning_low': float(point.warning_low) if point.warning_low is not None else None,
            'warning_high': float(point.warning_high) if point.warning_high is not None else None,
            'critical_low': float(point.critical_low) if point.critical_low is not None else None,
            'critical_high': float(point.critical_high) if point.critical_high is not None else None,
            'trend': trend,
            'readings': [
                {
                    'value': float(r['value']),
                    'condition': r['condition'],
                    'date': r['reading_date'].isoformat(),
                }
                for r in readings
            ],
        })

    return Response(result)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def predictive_alerts_view(request):
    """Readings with WARNING/ALERT/CRITICAL condition (last 90 days)."""
    since = timezone.now() - timezone.timedelta(days=90)
    readings = PredictiveReading.objects.filter(
        point__equipment__area__division__company=request.user.company_id,
        condition__in=['WARNING', 'ALERT', 'CRITICAL'],
        reading_date__gte=since,
    ).select_related('point', 'point__equipment', 'point__technique', 'generated_work_order').order_by('-reading_date')[:50]

    return Response(PredictiveReadingSerializer(readings, many=True).data)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def predictive_dashboard_view(request):
    """Executive health summary — equipment x technique heatmap."""
    company = request.user.company
    health = get_equipment_health_summary(company)
    return Response(health)
