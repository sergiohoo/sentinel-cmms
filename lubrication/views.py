from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess, IsPlannerOrAbove

from .models import (
    LubricantCatalog,
    LubricationExecution,
    LubricationPoint,
    LubricationRoute,
    LubricationRoutePoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)
from .serializers import (
    LubricantCatalogDetailSerializer,
    LubricantCatalogListSerializer,
    LubricantCatalogWriteSerializer,
    LubricationExecutionBatchSerializer,
    LubricationExecutionSerializer,
    LubricationExecutionWriteSerializer,
    LubricationPointDetailSerializer,
    LubricationPointListSerializer,
    LubricationPointWriteSerializer,
    LubricationRouteDetailSerializer,
    LubricationRouteListSerializer,
    LubricationRouteWriteSerializer,
    OilAnalysisResultsSerializer,
    OilAnalysisSampleDetailSerializer,
    OilAnalysisSampleListSerializer,
    OilAnalysisSampleWriteSerializer,
    OilAnalysisThresholdSerializer,
)
from .services import calculate_lubrication_compliance, evaluate_oil_sample, get_overdue_points


class LubricantCatalogViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = LubricantCatalog.objects.none()
    search_fields = ['name', 'brand', 'specification']
    filterset_fields = ['lubricant_type', 'base_type', 'is_active']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return LubricantCatalogDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return LubricantCatalogWriteSerializer
        return LubricantCatalogListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return LubricantCatalog.objects.none()
        return LubricantCatalog.objects.filter(company=self.request.user.company_id)

    @action(detail=True, methods=['get'], url_path='thresholds')
    def list_thresholds(self, request, pk=None):
        """List oil analysis thresholds for this lubricant."""
        lubricant = self.get_object()
        qs = OilAnalysisThreshold.objects.filter(lubricant=lubricant)
        serializer = OilAnalysisThresholdSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data)

    @list_thresholds.mapping.post
    def create_threshold(self, request, pk=None):
        """Create an oil analysis threshold bound to this lubricant."""
        if not IsPlannerOrAbove().has_permission(request, self):
            return Response(
                {'detail': 'Requires PLANNER role or higher.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        lubricant = self.get_object()
        data = {**request.data, 'lubricant': str(lubricant.id)}
        serializer = OilAnalysisThresholdSerializer(data=data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class OilAnalysisThresholdViewSet(viewsets.ModelViewSet):
    """Flat CRUD for oil analysis thresholds. Scoped by lubricant's company."""

    serializer_class = OilAnalysisThresholdSerializer
    queryset = OilAnalysisThreshold.objects.none()
    filterset_fields = ['lubricant', 'parameter']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return OilAnalysisThreshold.objects.none()
        return OilAnalysisThreshold.objects.filter(
            lubricant__company=self.request.user.company_id,
        ).select_related('lubricant').order_by('lubricant__name', 'parameter')


class LubricationRouteViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = LubricationRoute.objects.none()
    filterset_fields = ['division', 'frequency_type', 'is_active']
    search_fields = ['code', 'name']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return LubricationRouteDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return LubricationRouteWriteSerializer
        return LubricationRouteListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return LubricationRoute.objects.none()
        return LubricationRoute.objects.filter(
            division__company=self.request.user.company_id,
        ).select_related('division').prefetch_related('route_points', 'route_points__point')

    @action(detail=True, methods=['post'], url_path='reorder')
    def reorder_points(self, request, pk=None):
        """Reorder points in a route. Expects {"items": [<route_point_id>, ...]}."""
        route = self.get_object()
        item_ids = request.data.get('items') or []
        if not isinstance(item_ids, list):
            return Response({'detail': 'items must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
        owned = set(str(rp_id) for rp_id in route.route_points.values_list('id', flat=True))
        for rid in item_ids:
            if str(rid) not in owned:
                return Response(
                    {'detail': f'Route point {rid} does not belong to this route.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        for idx, rid in enumerate(item_ids, start=1):
            LubricationRoutePoint.objects.filter(id=rid).update(order=idx)
        return Response({'status': 'ok', 'reordered': len(item_ids)})


class LubricationPointViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = LubricationPoint.objects.none()
    filterset_fields = ['equipment', 'frequency_type', 'method', 'is_active']
    search_fields = ['code', 'name']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return LubricationPointDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return LubricationPointWriteSerializer
        return LubricationPointListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return LubricationPoint.objects.none()
        return LubricationPoint.objects.filter(
            equipment__area__division__company=self.request.user.company_id,
        ).select_related('equipment', 'lubricant').prefetch_related('executions')


class LubricationExecutionViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = LubricationExecution.objects.none()

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return LubricationExecutionWriteSerializer
        return LubricationExecutionSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return LubricationExecution.objects.none()
        return LubricationExecution.objects.filter(
            point__equipment__area__division__company=self.request.user.company_id,
        ).select_related('point', 'point__equipment', 'executed_by', 'lubricant_used')

    @action(detail=False, methods=['post'], url_path='batch')
    def batch_create(self, request):
        """Register a complete lubrication route execution at once."""
        items = request.data if isinstance(request.data, list) else request.data.get('executions', [])
        created = []
        for item_data in items:
            serializer = LubricationExecutionWriteSerializer(data=item_data, context={'request': request})
            serializer.is_valid(raise_exception=True)
            created.append(serializer.save())
        return Response(
            LubricationExecutionSerializer(created, many=True).data,
            status=status.HTTP_201_CREATED,
        )


class OilAnalysisSampleViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = OilAnalysisSample.objects.none()
    filterset_fields = ['status', 'overall_condition']
    search_fields = ['sample_number']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return OilAnalysisSampleDetailSerializer
        if self.action == 'create':
            return OilAnalysisSampleWriteSerializer
        if self.action in ('update', 'partial_update'):
            return OilAnalysisSampleWriteSerializer
        return OilAnalysisSampleListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return OilAnalysisSample.objects.none()
        return OilAnalysisSample.objects.filter(
            lubrication_point__equipment__area__division__company=self.request.user.company_id,
        ).select_related('lubrication_point', 'lubrication_point__equipment', 'sampled_by')


# ---------------------------------------------------------------------------
# Function-based views
# ---------------------------------------------------------------------------

@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def lubrication_compliance_view(request):
    """Lubrication compliance KPI."""
    from core.models import Division

    division_id = request.query_params.get('division')
    days = int(request.query_params.get('days', 30))

    if division_id:
        # Cross-tenant guard: la división debe pertenecer a la company del usuario.
        try:
            division = Division.objects.get(
                id=division_id, company_id=request.user.company_id,
            )
        except Division.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        result = calculate_lubrication_compliance(division=division, days=days)
    else:
        result = calculate_lubrication_compliance(company=request.user.company, days=days)

    return Response(result)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def lubrication_overdue_view(request):
    """Overdue lubrication points."""
    from core.models import Division

    division_id = request.query_params.get('division')

    if division_id:
        # Cross-tenant guard: la división debe pertenecer a la company del usuario.
        try:
            division = Division.objects.get(
                id=division_id, company_id=request.user.company_id,
            )
        except Division.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
        result = get_overdue_points(division=division)
    else:
        result = get_overdue_points(company=request.user.company)

    return Response(result)


@extend_schema(request=OilAnalysisResultsSerializer, responses={200: OilAnalysisSampleDetailSerializer})
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def oil_analysis_results_view(request, pk):
    """Load lab results and auto-evaluate against thresholds."""
    try:
        sample = OilAnalysisSample.objects.select_related(
            'lubrication_point', 'lubrication_point__lubricant',
        ).get(
            pk=pk,
            lubrication_point__equipment__area__division__company_id=request.user.company_id,
        )
    except OilAnalysisSample.DoesNotExist:
        return Response({'detail': 'Sample not found.'}, status=status.HTTP_404_NOT_FOUND)

    serializer = OilAnalysisResultsSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    # Update sample with results
    for field, value in serializer.validated_data.items():
        setattr(sample, field, value)
    sample.save()

    # Auto-evaluate
    condition = evaluate_oil_sample(sample)

    return Response(OilAnalysisSampleDetailSerializer(sample).data)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def oil_analysis_trends_view(request):
    """Oil analysis trends for a lubrication point."""
    point_id = request.query_params.get('point')
    if not point_id:
        return Response({'detail': 'point parameter required.'}, status=status.HTTP_400_BAD_REQUEST)

    # Cross-tenant guard: el lubrication point debe pertenecer a la company del usuario.
    if not LubricationPoint.objects.filter(
        id=point_id,
        equipment__area__division__company_id=request.user.company_id,
    ).exists():
        return Response(status=status.HTTP_404_NOT_FOUND)

    samples = OilAnalysisSample.objects.filter(
        lubrication_point_id=point_id,
        status__in=['ANALYZED', 'ACTION_REQUIRED', 'CLOSED'],
    ).order_by('sampled_at').values(
        'sample_number', 'sampled_at', 'oil_hours', 'overall_condition',
        'viscosity_40', 'tan_value', 'water_content_pct',
        'fe_ppm', 'cu_ppm', 'si_ppm',
    )

    return Response(list(samples))


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def oil_analysis_alerts_view(request):
    """Oil analysis samples with WATCH/ALERT/CRITICAL condition."""
    samples = OilAnalysisSample.objects.filter(
        lubrication_point__equipment__area__division__company=request.user.company_id,
        overall_condition__in=['WATCH', 'ALERT', 'CRITICAL'],
        status__in=['ANALYZED', 'ACTION_REQUIRED'],
    ).select_related(
        'lubrication_point', 'lubrication_point__equipment',
    ).order_by('-sampled_at')[:50]

    return Response(OilAnalysisSampleListSerializer(samples, many=True).data)
