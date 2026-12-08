"""
SAP connector REST endpoints for configuration, testing and manual sync.
"""
import os
import uuid as uuid_mod

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.models import Company
from core.permissions import IsPlatformAdminOrHasCompany

from .encryption import encrypt_secret
from .models import SapConfiguration, SapEntityMapping, SapSyncRun


def _resolve_company(request):
    """Return the company the request targets.

    - PLATFORM_ADMIN must pass ?company=<id> or ?company=<code> (or use the
      first configured company as a fallback).
    - Tenant users default to their own company.
    """
    user = request.user
    if getattr(user, 'role', None) == 'PLATFORM_ADMIN':
        company_param = request.query_params.get('company') or request.data.get('company')
        if company_param:
            return (
                Company.objects.filter(id=company_param).first()
                or Company.objects.filter(code=company_param).first()
            )
        return Company.objects.order_by('name').first()
    return user.company


# ---------------------------------------------------------------------------
# Serializers (inline — small module, no separate file needed)
# ---------------------------------------------------------------------------

class SapConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SapConfiguration
        fields = [
            'id', 'base_url', 'auth_type', 'username', 'sap_client',
            'enabled', 'dry_run', 'last_test_at', 'last_test_status',
            'client_id', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'last_test_at', 'last_test_status', 'created_at', 'updated_at']


class SapConfigurationWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    client_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = SapConfiguration
        fields = [
            'base_url', 'auth_type', 'username', 'password', 'sap_client',
            'enabled', 'dry_run', 'client_id', 'client_secret',
        ]

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        client_secret = validated_data.pop('client_secret', None)
        if password:
            instance.password_encrypted = encrypt_secret(password)
        if client_secret:
            instance.client_secret_encrypted = encrypt_secret(client_secret)
        return super().update(instance, validated_data)


class SapSyncRunSerializer(serializers.ModelSerializer):
    triggered_by_name = serializers.SerializerMethodField()

    class Meta:
        model = SapSyncRun
        fields = [
            'id', 'started_at', 'finished_at', 'entity_type', 'direction',
            'items_processed', 'items_created', 'items_updated', 'items_failed',
            'status', 'triggered_by_name', 'error_summary',
        ]

    def get_triggered_by_name(self, obj):
        return obj.triggered_by.get_full_name() if obj.triggered_by else None


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

@extend_schema(responses={200: SapConfigurationSerializer})
@api_view(['GET', 'PUT'])
@permission_classes([IsPlatformAdminOrHasCompany])
def sap_configuration_view(request):
    """Get or update SAP configuration for the user's company (or selected company for admin)."""
    company = _resolve_company(request)
    if not company:
        return Response(
            {'detail': 'No hay empresa seleccionada. Crea una primero o pasa ?company=<id>.'},
            status=400,
        )
    config, _ = SapConfiguration.objects.get_or_create(
        company=company,
        defaults={'base_url': 'https://sap.example.com/sap/opu/odata/sap/'},
    )

    if request.method == 'GET':
        return Response(SapConfigurationSerializer(config).data)

    serializer = SapConfigurationWriteSerializer(config, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(SapConfigurationSerializer(config).data)


@extend_schema(responses={200: dict})
@api_view(['POST'])
@permission_classes([IsPlatformAdminOrHasCompany])
def sap_test_connection_view(request):
    """Test the SAP connection. In mock mode, always succeeds."""
    company = _resolve_company(request)
    if not company:
        return Response({'status': 'error', 'message': 'No hay empresa seleccionada.'}, status=400)
    config = SapConfiguration.objects.filter(company=company).first()

    if not config or not config.base_url:
        return Response({'status': 'error', 'message': 'SAP no configurado.'}, status=400)

    # Mock mode: simulate success
    use_mock = os.environ.get('SAP_USE_MOCK', 'true').lower() in ('true', '1', 'yes')

    if use_mock:
        config.last_test_at = timezone.now()
        config.last_test_status = 'OK'
        config.save(update_fields=['last_test_at', 'last_test_status'])
        return Response({
            'status': 'ok',
            'message': 'Conexión exitosa (modo simulación).',
            'mock': True,
            'sap_client': config.sap_client,
            'timestamp': config.last_test_at.isoformat(),
        })

    # Real mode would call config.base_url here
    return Response({'status': 'error', 'message': 'Modo real no implementado aún.'}, status=501)


@extend_schema(responses={200: dict})
@api_view(['POST'])
@permission_classes([IsPlatformAdminOrHasCompany])
def sap_run_sync_view(request):
    """Manually trigger a SAP sync. In mock mode, creates fake results."""
    company = _resolve_company(request)
    if not company:
        return Response({'status': 'error', 'message': 'No hay empresa seleccionada.'}, status=400)
    entity_type = request.data.get('entity', 'EQUIPMENT')
    direction = request.data.get('direction', 'PULL')

    use_mock = os.environ.get('SAP_USE_MOCK', 'true').lower() in ('true', '1', 'yes')

    run = SapSyncRun.objects.create(
        company=company,
        entity_type=entity_type,
        direction=direction,
        triggered_by=request.user,
    )

    if use_mock:
        mock_data = _get_mock_data(entity_type)
        run.items_processed = len(mock_data)
        run.items_created = len(mock_data)
        run.items_updated = 0
        run.items_failed = 0
        run.status = SapSyncRun.Status.SUCCESS
        run.finished_at = timezone.now()
        run.save()

        # Create mappings for demo
        for item in mock_data:
            SapEntityMapping.objects.update_or_create(
                company=company,
                sentinel_entity_type=entity_type,
                sap_id=item['sap_id'],
                defaults={
                    'sentinel_id': item.get('sentinel_id', uuid_mod.uuid4()),
                    'sap_entity_type': item.get('sap_entity_type', ''),
                    'last_synced_at': timezone.now(),
                },
            )

        return Response({
            'run_id': str(run.id),
            'status': run.status,
            'items_processed': run.items_processed,
            'items_created': run.items_created,
            'mock': True,
            'message': f'Sincronización simulada: {run.items_processed} {entity_type.lower()}(s) procesados.',
        })

    return Response({'status': 'error', 'message': 'Modo real no implementado aún.'}, status=501)


@extend_schema(responses={200: SapSyncRunSerializer(many=True)})
@api_view(['GET'])
@permission_classes([IsPlatformAdminOrHasCompany])
def sap_sync_runs_view(request):
    """List SAP sync runs for the user's company (or selected company for admin)."""
    company = _resolve_company(request)
    if not company:
        return Response([], status=200)
    runs = SapSyncRun.objects.filter(
        company=company,
    ).select_related('triggered_by')[:50]
    return Response(SapSyncRunSerializer(runs, many=True).data)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([IsPlatformAdminOrHasCompany])
def sap_mappings_view(request):
    """List SAP entity mappings."""
    company = _resolve_company(request)
    if not company:
        return Response([], status=200)
    entity_type = request.query_params.get('entity_type')
    qs = SapEntityMapping.objects.filter(company=company)
    if entity_type:
        qs = qs.filter(sentinel_entity_type=entity_type)
    mappings = qs.order_by('-last_synced_at')[:100]
    data = [
        {
            'id': str(m.id),
            'sentinel_entity_type': m.sentinel_entity_type,
            'sentinel_id': str(m.sentinel_id),
            'sap_id': m.sap_id,
            'sap_entity_type': m.sap_entity_type,
            'last_synced_at': m.last_synced_at.isoformat() if m.last_synced_at else None,
        }
        for m in mappings
    ]
    return Response(data)


# ---------------------------------------------------------------------------
# Mock data
# ---------------------------------------------------------------------------

def _get_mock_data(entity_type):
    """Return mock SAP data for demo purposes."""
    if entity_type == 'EQUIPMENT':
        return [
            {'sap_id': 'FUNC-LOC-CHP-001', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Giratorio Primario'},
            {'sap_id': 'FUNC-LOC-CHS-201', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Sec. 201'},
            {'sap_id': 'FUNC-LOC-CHS-202', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Sec. 202'},
            {'sap_id': 'FUNC-LOC-CHS-203', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Sec. 203'},
            {'sap_id': 'FUNC-LOC-CHT-301', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Terc. 301'},
            {'sap_id': 'FUNC-LOC-CHT-302', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Terc. 302'},
            {'sap_id': 'FUNC-LOC-CHT-303', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Terc. 303'},
            {'sap_id': 'FUNC-LOC-CHT-304', 'sap_entity_type': 'FunctionalLocation', 'description': 'Chancador Cono Terc. 304'},
            {'sap_id': 'FUNC-LOC-HRV-401', 'sap_entity_type': 'FunctionalLocation', 'description': 'Harnero Vibratorio 401'},
            {'sap_id': 'FUNC-LOC-HRV-402', 'sap_entity_type': 'FunctionalLocation', 'description': 'Harnero Vibratorio 402'},
            {'sap_id': 'FUNC-LOC-HRV-403', 'sap_entity_type': 'FunctionalLocation', 'description': 'Harnero Vibratorio 403'},
            {'sap_id': 'FUNC-LOC-CIN-501', 'sap_entity_type': 'FunctionalLocation', 'description': 'Cinta Alimentación'},
            {'sap_id': 'FUNC-LOC-CIN-502', 'sap_entity_type': 'FunctionalLocation', 'description': 'Cinta Descarga Primario'},
            {'sap_id': 'FUNC-LOC-CIN-503', 'sap_entity_type': 'FunctionalLocation', 'description': 'Cinta Alimentación Sec.'},
            {'sap_id': 'FUNC-LOC-CIN-504', 'sap_entity_type': 'FunctionalLocation', 'description': 'Cinta Oversize'},
            {'sap_id': 'FUNC-LOC-CIN-505', 'sap_entity_type': 'FunctionalLocation', 'description': 'Cinta Producto Final'},
        ]
    if entity_type == 'MATERIAL':
        return [
            {'sap_id': 'MAT-12001', 'sap_entity_type': 'Material', 'description': 'Manto trituración MP1000'},
            {'sap_id': 'MAT-12002', 'sap_entity_type': 'Material', 'description': 'Cóncavos MP1000 (juego)'},
            {'sap_id': 'MAT-12003', 'sap_entity_type': 'Material', 'description': 'Buje excéntrico principal'},
            {'sap_id': 'MAT-12008', 'sap_entity_type': 'Material', 'description': 'Filtro aceite 10 micrones'},
            {'sap_id': 'MAT-12015', 'sap_entity_type': 'Material', 'description': 'Aceite ISO VG 220 (200L)'},
        ]
    if entity_type == 'WORK_ORDER':
        return [
            {'sap_id': 'SAP-2026000049', 'sap_entity_type': 'MaintenanceOrder', 'description': 'OT importada SAP - CHS-201'},
            {'sap_id': 'SAP-2026000050', 'sap_entity_type': 'MaintenanceOrder', 'description': 'OT importada SAP - CHT-303'},
        ]
    return []
