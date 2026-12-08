from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from core.audit import log_change
from core.permissions import HasCompanyAccess, IsPlannerOrAbove

from .models import SparePart, StockLevel, StockMovement, Warehouse
from .serializers import (
    SparePartDetailSerializer,
    SparePartListSerializer,
    SparePartWriteSerializer,
    StockAlertSerializer,
    StockLevelSerializer,
    StockMovementSerializer,
    StockMovementWriteSerializer,
    WarehouseSerializer,
)
from .services import build_cost_sync_payload, get_low_stock_alerts


class SparePartViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = SparePart.objects.none()
    filterset_fields = ['category', 'criticality', 'unit_of_measure']
    search_fields = ['sku', 'part_number', 'name', 'description', 'sku_erp', 'external_id']
    ordering_fields = ['sku', 'name', 'criticality', 'unit_cost']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return SparePartDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return SparePartWriteSerializer
        return SparePartListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return SparePart.objects.none()
        qs = SparePart.objects.filter(company=self.request.user.company_id)
        # Filtro opcional ?warehouse=<id> — devuelve solo los SKUs que
        # tienen StockLevel en esa bodega (defense in depth: la bodega
        # debe pertenecer a la company del usuario).
        warehouse_id = self.request.query_params.get('warehouse')
        if warehouse_id:
            warehouse_exists = Warehouse.objects.filter(
                pk=warehouse_id,
                division__company=self.request.user.company_id,
            ).exists()
            if warehouse_exists:
                qs = qs.filter(stock_levels__warehouse_id=warehouse_id).distinct()
            else:
                # Bodega ajena o inexistente → no se filtra silenciosamente,
                # devolver vacío para evitar leaks cross-tenant.
                qs = qs.none()
        return qs

    @action(detail=True, methods=['get'])
    def movements(self, request, pk=None):
        spare_part = self.get_object()
        movements = StockMovement.objects.filter(
            spare_part=spare_part,
        ).select_related('warehouse', 'performed_by', 'work_order')[:50]
        serializer = StockMovementSerializer(movements, many=True)
        return Response(serializer.data)


class WarehouseViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Warehouse.objects.none()
    serializer_class = WarehouseSerializer
    filterset_fields = ['division']
    search_fields = ['code', 'name']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Warehouse.objects.none()
        return Warehouse.objects.filter(
            division__company=self.request.user.company_id,
        ).select_related('division')


class StockLevelViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Stock levels are updated automatically by movements; this viewset
    exposes the overridable planning fields (min/max/reorder/bin). Writing
    to these fields requires PLANNER or above (Stage 7 — Sentinel TODO.md
    §8); the `reorder-config` detail action is the semantic endpoint the
    frontend should use."""
    serializer_class = StockLevelSerializer
    queryset = StockLevel.objects.none()
    filterset_fields = ['spare_part', 'warehouse']
    _REORDER_FIELDS = ('min_stock', 'max_stock', 'reorder_point', 'bin_location')

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return StockLevel.objects.none()
        return StockLevel.objects.filter(
            spare_part__company=self.request.user.company_id,
        ).select_related('spare_part', 'warehouse')

    @action(detail=True, methods=['patch'], url_path='reorder-config')
    def reorder_config(self, request, pk=None):
        level = self.get_object()
        payload = {k: v for k, v in request.data.items() if k in self._REORDER_FIELDS}
        before = {field: getattr(level, field) for field in self._REORDER_FIELDS}

        serializer = self.get_serializer(level, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        level.refresh_from_db()

        diff = {
            field: {'from': _serialize_audit(before[field]),
                    'to': _serialize_audit(getattr(level, field))}
            for field in self._REORDER_FIELDS
            if before[field] != getattr(level, field)
        }
        if diff:
            log_change(level, 'UPDATE', changes=diff)

        return Response(serializer.data, status=status.HTTP_200_OK)


def _serialize_audit(value):
    from decimal import Decimal
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)
    return value


class StockMovementViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [HasCompanyAccess]
    queryset = StockMovement.objects.none()
    filterset_fields = ['spare_part', 'warehouse', 'movement_type', 'work_order']
    ordering = ['-performed_at']

    def get_serializer_class(self):
        if self.action == 'create':
            return StockMovementWriteSerializer
        return StockMovementSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return StockMovement.objects.none()
        return StockMovement.objects.filter(
            spare_part__company=self.request.user.company_id,
        ).select_related('spare_part', 'warehouse', 'work_order', 'performed_by').order_by('-performed_at')


@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def stock_alerts_view(request):
    low_stock = get_low_stock_alerts(request.user.company)
    serializer = StockAlertSerializer(low_stock, many=True)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def cost_sync_view(request):
    payload = build_cost_sync_payload(
        request.user.company,
        date_from=request.query_params.get('date_from'),
        date_to=request.query_params.get('date_to'),
    )
    return Response(payload)
