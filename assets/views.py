from decimal import Decimal

from django.db.models import Avg, Count, F, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import HasCompanyAccess, IsPlannerOrAbove

from maintenance.models import WorkOrder

from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from .models import Component, Equipment, EquipmentDocument, EquipmentMeter, MeterReading, SystemCategory
from .serializers import (
    ComponentSerializer,
    ComponentWriteSerializer,
    EquipmentDetailSerializer,
    EquipmentDocumentSerializer,
    EquipmentListSerializer,
    EquipmentMeterListSerializer,
    EquipmentWriteSerializer,
    MeterReadingSerializer,
    MeterReadingWriteSerializer,
    SystemCategorySerializer,
    SystemCategoryWriteSerializer,
)


class EquipmentViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Equipment.objects.none()
    filterset_fields = ['status', 'criticality', 'area', 'area__division', 'system_category']
    search_fields = ['code', 'name', 'brand', 'model', 'serial_number']
    ordering_fields = ['code', 'name', 'criticality', 'status']

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return EquipmentDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return EquipmentWriteSerializer
        return EquipmentListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Equipment.objects.none()
        qs = Equipment.objects.filter(
            area__division__company=self.request.user.company_id,
        ).select_related('area', 'area__division', 'system_category')

        division = self.request.query_params.get('division')
        if division:
            qs = qs.filter(area__division_id=division)
        return qs

    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        equipment = self.get_object()
        from maintenance.serializers import WorkOrderListSerializer
        work_orders = WorkOrder.objects.filter(
            equipment=equipment,
        ).select_related('equipment', 'assigned_to', 'division').order_by('-created_at')[:50]
        serializer = WorkOrderListSerializer(work_orders, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get', 'post'])
    def meters(self, request, pk=None):
        equipment = self.get_object()
        if request.method == 'GET':
            meters = EquipmentMeter.objects.filter(equipment=equipment)
            serializer = EquipmentMeterListSerializer(meters, many=True)
            return Response(serializer.data)

        # POST — new reading
        serializer = MeterReadingWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def kpis(self, request, pk=None):
        equipment = self.get_object()
        now = timezone.now()
        last_year = now - timezone.timedelta(days=365)

        # Work orders for this equipment in the last year
        wos = WorkOrder.objects.filter(equipment=equipment, created_at__gte=last_year)
        closed_wos = wos.filter(status='CLOSED')

        # Corrective WOs (failures)
        corrective = closed_wos.filter(maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'])
        failure_count = corrective.count()

        # MTTR
        mttr_data = corrective.exclude(actual_hours__isnull=True).aggregate(avg=Avg('actual_hours'))
        mttr = float(mttr_data['avg'] or 0)

        # MTBF (simplified): total operating hours / number of failures
        meter = EquipmentMeter.objects.filter(equipment=equipment, unit='hours').first()
        total_hours = float(meter.current_reading) if meter else 0
        mtbf = (total_hours / failure_count) if failure_count > 0 else total_hours

        # Availability
        availability = (mtbf / (mtbf + mttr) * 100) if (mtbf + mttr) > 0 else 100

        # PM compliance
        pm_wos = wos.filter(maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'])
        pm_total = pm_wos.count()
        pm_on_time = pm_wos.filter(
            Q(status='CLOSED') | Q(status='COMPLETED'),
            completed_at__lte=F('window_end'),
        ).count()
        pm_compliance = (pm_on_time / pm_total * 100) if pm_total > 0 else 100

        # Cost
        from inventory.models import SparePartUsage
        total_cost = sum(
            float(u.quantity_used * u.unit_cost_at_usage)
            for u in SparePartUsage.objects.filter(work_order__equipment=equipment, work_order__created_at__gte=last_year)
        )

        return Response({
            'mtbf_hours': round(mtbf, 1),
            'mttr_hours': round(mttr, 1),
            'availability_pct': round(availability, 1),
            'failure_count': failure_count,
            'pm_compliance_pct': round(pm_compliance, 1),
            'total_maintenance_cost': round(total_cost, 2),
            'operating_hours': total_hours,
        })

    @action(
        detail=True, methods=['get', 'post'],
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def documents(self, request, pk=None):
        equipment = self.get_object()
        if request.method == 'GET':
            docs = EquipmentDocument.objects.filter(
                equipment=equipment, is_active=True,
            ).select_related('uploaded_by')
            return Response(EquipmentDocumentSerializer(docs, many=True).data)

        # POST — upload new document (PLANNER+)
        if not request.user.has_effective_role('PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER'):
            return Response(
                {'detail': 'Solo PLANNER o superior puede subir documentos.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = EquipmentDocumentSerializer(
            data=request.data, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(equipment=equipment, uploaded_by=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'], url_path='by-qr/(?P<qr_code>[^/.]+)')
    def by_qr(self, request, qr_code=None):
        try:
            equipment = Equipment.objects.select_related(
                'area', 'area__division', 'system_category',
            ).get(qr_code=qr_code, area__division__company=request.user.company_id)
        except Equipment.DoesNotExist:
            return Response({'detail': 'Equipment not found.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = EquipmentDetailSerializer(equipment)
        return Response(serializer.data)


class ComponentViewSet(viewsets.ModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Component.objects.none()
    filterset_fields = ['equipment']

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return ComponentWriteSerializer
        return ComponentSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Component.objects.none()
        return Component.objects.filter(
            equipment__area__division__company=self.request.user.company_id,
        ).select_related('equipment')

    def perform_create(self, serializer):
        equipment = serializer.validated_data['equipment']
        if equipment.area.division.company_id != self.request.user.company_id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('El equipo no pertenece a tu empresa.')
        serializer.save()


class EquipmentDocumentViewSet(viewsets.GenericViewSet):
    """Stage 8 — retrieve/delete equipment documents (uploads go through
    EquipmentViewSet.documents action)."""

    serializer_class = EquipmentDocumentSerializer
    queryset = EquipmentDocument.objects.none()
    lookup_field = 'pk'

    def get_permissions(self):
        if self.action == 'destroy':
            return [IsPlannerOrAbove()]
        return [HasCompanyAccess()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return EquipmentDocument.objects.none()
        qs = EquipmentDocument.objects.filter(
            equipment__area__division__company=self.request.user.company_id,
        ).select_related('equipment', 'uploaded_by')
        if self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def retrieve(self, request, pk=None):
        doc = self.get_object()
        return Response(EquipmentDocumentSerializer(doc).data)

    def destroy(self, request, pk=None):
        doc = self.get_object()
        doc.is_active = False
        doc.save(update_fields=['is_active'])
        return Response(status=status.HTTP_204_NO_CONTENT)


class SystemCategoryViewSet(viewsets.ModelViewSet):
    """Stage 6 — system category catalog (per company)."""

    queryset = SystemCategory.objects.none()
    search_fields = ['code', 'name']
    filterset_fields = ['is_active']

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return SystemCategoryWriteSerializer
        return SystemCategorySerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return SystemCategory.objects.none()
        qs = SystemCategory.objects.filter(company=self.request.user.company_id)
        if self.action == 'list' and self.request.query_params.get('include_inactive') != 'true':
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])
