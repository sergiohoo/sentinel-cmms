import hashlib
import json
import uuid
from datetime import timedelta

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError

from core.permissions import HasCompanyAccess

from assets.serializers import EquipmentDetailSerializer
from inventory.serializers import SparePartListSerializer
from maintenance.serializers import (
    CauseCodeSerializer,
    FailureCodeSerializer,
    RemedyCodeSerializer,
    WorkOrderDetailSerializer,
)
from maintenance.services import (
    SyncConflictError,
    ensure_checklist_response_not_stale,
    ensure_work_order_not_stale,
    transition_work_order,
)

from .models import AIFeedbackLog, SyncQueue, SyncSnapshot

# Bumped whenever the /sync/download/ payload shape changes in a way that
# requires clients to drop their delta cursor and refetch from scratch.
#   v2: Etapa E — introduced ?since cursor + separate documents endpoint.
#   v3: Catalogs (FailureCode/CauseCode/RemedyCode) + SparePart + Equipment
#       now participate in delta sync via their own updated_at column.
#   v4: Hard-deletes propagate via deleted_ids using core.SyncTombstone.
SYNC_SCHEMA_VERSION = 4

# Maps SyncTombstone.model_name -> payload key in deleted_ids.
_TOMBSTONE_MODEL_TO_KEY = {
    'WorkOrder': 'work_orders',
    'Equipment': 'equipment',
    'SparePart': 'spare_parts',
    'FailureCode': 'failure_codes',
    'CauseCode': 'cause_codes',
    'RemedyCode': 'remedy_codes',
}

SYNC_DOWNLOAD_DEFAULT_MAX_WORK_ORDERS = 100
SYNC_DOWNLOAD_CAP_MAX_WORK_ORDERS = 500
SYNC_DOWNLOAD_DEFAULT_MAX_SPARE_PARTS = 500
SYNC_DOWNLOAD_CAP_MAX_SPARE_PARTS = 1000
SYNC_DOCUMENTS_MAX_IDS = 100


def _parse_positive_int(raw, default, cap):
    if raw is None or raw == '':
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError({'detail': f'Invalid integer parameter: {raw!r}'})
    if value <= 0:
        raise ValidationError({'detail': 'Pagination limits must be positive.'})
    return min(value, cap)


def _strip_documents(equipment_payload):
    """Remove heavy document metadata from serialized equipment (lazy load)."""
    for item in equipment_payload:
        if isinstance(item, dict) and 'documents' in item:
            item['documents'] = []
    return equipment_payload


def _get_force_override(payload):
    if not isinstance(payload, dict):
        return False
    nested = payload.get('data', {})
    if not isinstance(nested, dict):
        nested = {}
    return bool(payload.get('force_override') or nested.get('force_override'))


def _build_conflict_payload(detail, queue_id=None):
    payload = dict(detail) if isinstance(detail, dict) else {'detail': str(detail)}
    if queue_id is not None:
        payload.setdefault('queue_id', str(queue_id))
    return payload


def _process_sync_entity(user, entity_type, entity_id, payload, force_override=False):
    if entity_type == 'checklist_response':
        _process_checklist_response(user, entity_id, payload, force_override=force_override)
    elif entity_type == 'work_order_status':
        _process_wo_status(user, entity_id, payload, force_override=force_override)
    elif entity_type == 'meter_reading':
        _process_meter_reading(user, payload)
    elif entity_type == 'ai_feedback':
        _process_ai_feedback(user, payload)
    else:
        raise ValidationError(f'Unsupported sync entity type: {entity_type}')


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def sync_download_view(request):
    """Download data package for offline technician use.

    Modes:
      - Full dump (default, no ``since`` query param): returns work orders,
        equipment (with documents), spare parts and ISO 14224 code catalogs.
        Backwards-compatible with pre-delta clients.
      - Delta (``?since=<iso_timestamp>``): returns every resource whose
        ``updated_at`` is greater than ``since``. Covers work orders,
        equipment referenced by those WOs *or* touched after the cursor,
        spare parts and the failure/cause/remedy catalogs. Document
        metadata is stripped from the equipment payload — use
        ``/api/v1/sync/documents/`` for lazy loading.

    Response always includes ``schema_version``: if it changes, the client
    must reset its delta cursor and refetch in full mode.

    Optional pagination caps (applied in both modes):
      - ``max_work_orders`` (default 100, cap 500)
      - ``max_spare_parts`` (default 500, cap 1000, full mode only)
    """
    user = request.user
    now = timezone.now()
    week_ahead = now + timedelta(days=7)

    raw_since = request.query_params.get('since') or None
    since_ts = None
    if raw_since:
        since_ts = parse_datetime(raw_since)
        if since_ts is None:
            raise ValidationError({'detail': f'Invalid ISO timestamp for since: {raw_since!r}'})
        if timezone.is_naive(since_ts):
            since_ts = timezone.make_aware(since_ts, timezone.get_current_timezone())

    max_work_orders = _parse_positive_int(
        request.query_params.get('max_work_orders'),
        SYNC_DOWNLOAD_DEFAULT_MAX_WORK_ORDERS,
        SYNC_DOWNLOAD_CAP_MAX_WORK_ORDERS,
    )
    max_spare_parts = _parse_positive_int(
        request.query_params.get('max_spare_parts'),
        SYNC_DOWNLOAD_DEFAULT_MAX_SPARE_PARTS,
        SYNC_DOWNLOAD_CAP_MAX_SPARE_PARTS,
    )

    is_delta = since_ts is not None

    from maintenance.models import WorkOrder
    wo_qs = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'PLANNED'],
        window_start__lte=week_ahead,
    )
    if is_delta:
        wo_qs = wo_qs.filter(updated_at__gt=since_ts)
    wo_qs = wo_qs.select_related(
        'equipment', 'division', 'procedure', 'plan',
        'failure_code', 'cause_code', 'remedy_code',
    ).prefetch_related(
        'checklist_responses', 'checklist_responses__template',
        'assigned_crew', 'status_logs',
    ).order_by('-updated_at')[:max_work_orders]

    work_orders = list(wo_qs)
    wo_serializer = WorkOrderDetailSerializer(work_orders, many=True)
    wo_data = wo_serializer.data

    # Equipment: always scoped to the company. In delta mode we include
    # both the WOs' referenced equipment (so the frontend can paint them)
    # AND any equipment touched after the cursor (metadata updates,
    # decommissions, etc.).
    from assets.models import Equipment
    equipment_ids_from_wos = {wo.equipment_id for wo in work_orders if wo.equipment_id}
    eq_qs = Equipment.objects.filter(
        area__division__company_id=user.company_id,
    ).select_related('area', 'area__division', 'system_category').prefetch_related(
        'components', 'meters',
    )
    if is_delta:
        from django.db.models import Q
        eq_qs = eq_qs.filter(
            Q(id__in=equipment_ids_from_wos) | Q(updated_at__gt=since_ts),
        )
    else:
        eq_qs = eq_qs.filter(id__in=equipment_ids_from_wos)
        # Full mode still ships documents inline to preserve legacy clients.
        eq_qs = eq_qs.prefetch_related('documents')
    eq_serializer = EquipmentDetailSerializer(eq_qs, many=True)
    equipment_data = eq_serializer.data
    if is_delta:
        equipment_data = _strip_documents(equipment_data)

    from inventory.models import SparePart
    sp_qs = SparePart.objects.filter(company=user.company_id)
    if is_delta:
        sp_qs = sp_qs.filter(updated_at__gt=since_ts)
    sp_qs = sp_qs[:max_spare_parts]

    from maintenance.models import FailureCode, CauseCode, RemedyCode
    fc_qs = FailureCode.objects.filter(company=user.company_id)
    cc_qs = CauseCode.objects.filter(company=user.company_id)
    rc_qs = RemedyCode.objects.filter(company=user.company_id)
    if is_delta:
        fc_qs = fc_qs.filter(updated_at__gt=since_ts)
        cc_qs = cc_qs.filter(updated_at__gt=since_ts)
        rc_qs = rc_qs.filter(updated_at__gt=since_ts)

    # Hard-delete propagation: only meaningful in delta mode — a full sync
    # already reflects the current server state, so the client replaces its
    # cache wholesale.
    deleted_ids: dict[str, list[str]] = {}
    if is_delta:
        from core.models import SyncTombstone
        tomb_rows = SyncTombstone.objects.filter(
            company_id=user.company_id,
            deleted_at__gt=since_ts,
            model_name__in=_TOMBSTONE_MODEL_TO_KEY.keys(),
        ).values_list('model_name', 'object_id')
        for model_name, object_id in tomb_rows:
            key = _TOMBSTONE_MODEL_TO_KEY[model_name]
            deleted_ids.setdefault(key, []).append(object_id)

    payload = {
        'work_orders': wo_data,
        'equipment': equipment_data,
        'spare_parts': SparePartListSerializer(sp_qs, many=True).data,
        'failure_codes': FailureCodeSerializer(fc_qs, many=True).data,
        'cause_codes': CauseCodeSerializer(cc_qs, many=True).data,
        'remedy_codes': RemedyCodeSerializer(rc_qs, many=True).data,
        'schema_version': SYNC_SCHEMA_VERSION,
        'is_delta': is_delta,
        'since': raw_since,
        'server_time': now.isoformat(),
        'downloaded_at': now.isoformat(),
        'user_id': str(user.id),
        'deleted_ids': deleted_ids,
    }

    data_hash = hashlib.sha256(json.dumps(payload, default=str).encode()).hexdigest()
    SyncSnapshot.objects.create(
        user=user,
        snapshot_type='delta_download' if is_delta else 'full_download',
        data_hash=data_hash,
        record_count=len(wo_data),
    )

    return Response(payload)


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def sync_documents_view(request):
    """Return lightweight metadata for equipment documents (lazy loading).

    Clients hit this endpoint only when a technician opens a specific
    equipment page, so the multi-MB document set never bloats the main
    ``/sync/download/`` response.

    Query: ``?equipment_ids=<uuid1>,<uuid2>,...`` (max 100 ids). All ids must
    belong to equipment in the user's company; otherwise they're silently
    dropped (defense in depth vs. cross-company enumeration).
    """
    user = request.user
    raw_ids = (request.query_params.get('equipment_ids') or '').strip()
    if not raw_ids:
        return Response({'documents': []})

    id_tokens = [token.strip() for token in raw_ids.split(',') if token.strip()]
    if len(id_tokens) > SYNC_DOCUMENTS_MAX_IDS:
        raise ValidationError({
            'detail': f'Too many equipment_ids; cap is {SYNC_DOCUMENTS_MAX_IDS}.',
        })

    parsed_ids = []
    for token in id_tokens:
        try:
            parsed_ids.append(uuid.UUID(token))
        except (TypeError, ValueError):
            raise ValidationError({'detail': f'Invalid UUID in equipment_ids: {token!r}'})

    from assets.models import EquipmentDocument
    qs = EquipmentDocument.objects.filter(
        equipment_id__in=parsed_ids,
        equipment__area__division__company_id=user.company_id,
        is_active=True,
    ).select_related('equipment').order_by('-uploaded_at')

    documents = [
        {
            'id': str(doc.id),
            'equipment_id': str(doc.equipment_id),
            'equipment_code': doc.equipment.code,
            'title': doc.title,
            'document_type': doc.document_type,
            'file_url': doc.file.url if doc.file else None,
            'uploaded_at': doc.uploaded_at.isoformat() if doc.uploaded_at else None,
        }
        for doc in qs
    ]

    return Response({
        'documents': documents,
        'schema_version': SYNC_SCHEMA_VERSION,
        'server_time': timezone.now().isoformat(),
    })


@extend_schema(request=dict, responses={200: dict})
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def sync_upload_view(request):
    """Upload offline-collected data. Processes queued changes."""
    user = request.user
    items = request.data if isinstance(request.data, list) else request.data.get('items', [])
    results = []

    for item in items:
        entity_type = item.get('entity_type')
        entity_id = item.get('entity_id')
        payload = item.get('payload', {})
        sq = None

        try:
            sq = SyncQueue.objects.create(
                user=user,
                entity_type=entity_type or '',
                entity_id=entity_id,
                action=SyncQueue.Action.UPDATE,
                payload=payload,
                sync_status=SyncQueue.SyncStatus.PENDING,
            )

            _process_sync_entity(
                user,
                entity_type,
                entity_id,
                payload,
                force_override=_get_force_override(payload),
            )

            sq.sync_status = SyncQueue.SyncStatus.SYNCED
            sq.synced_at = timezone.now()
            sq.save(update_fields=['sync_status', 'synced_at'])
            results.append({'id': str(sq.id), 'queue_id': str(sq.id), 'status': 'ok'})

        except SyncConflictError as exc:
            conflict_payload = _build_conflict_payload(exc.detail, sq.id if sq is not None else None)
            detail = conflict_payload.get('detail', 'Sync conflict detected.')
            if sq is not None:
                sq.sync_status = SyncQueue.SyncStatus.CONFLICT
                sq.conflict_resolution = conflict_payload
                sq.save(update_fields=['sync_status', 'conflict_resolution'])
                results.append({
                    'id': str(sq.id),
                    'queue_id': str(sq.id),
                    'status': 'conflict',
                    'detail': detail,
                })
            else:
                results.append({'id': None, 'status': 'conflict', 'detail': detail})

        except (ObjectDoesNotExist, PermissionDenied, ValidationError) as exc:
            detail = str(getattr(exc, 'detail', exc))
            if sq is not None:
                sq.sync_status = SyncQueue.SyncStatus.FAILED
                sq.conflict_resolution = {'error': detail, 'queue_id': str(sq.id)}
                sq.save(update_fields=['sync_status', 'conflict_resolution'])
                results.append({'id': str(sq.id), 'queue_id': str(sq.id), 'status': 'error', 'detail': detail})
            else:
                results.append({'id': None, 'status': 'error', 'detail': detail})

        except Exception as exc:
            detail = str(exc)
            if sq is not None:
                sq.sync_status = SyncQueue.SyncStatus.FAILED
                sq.conflict_resolution = {'error': detail, 'queue_id': str(sq.id)}
                sq.save(update_fields=['sync_status', 'conflict_resolution'])
                results.append({'id': str(sq.id), 'queue_id': str(sq.id), 'status': 'error', 'detail': detail})
            else:
                results.append({'id': None, 'status': 'error', 'detail': detail})

    return Response({'processed': len(results), 'results': results})


def _process_checklist_response(user, work_order_id, payload, force_override=False):
    from maintenance.models import ChecklistResponse, ChecklistTemplate, WorkOrder
    from maintenance.services import get_snapshot_payload

    wo = WorkOrder.objects.get(id=work_order_id, company=user.company_id)
    template = ChecklistTemplate.objects.get(id=payload['template_id'])
    snapshot_payload = get_snapshot_payload(wo)
    if snapshot_payload is not None:
        snapshot_step_ids = {s['id'] for s in snapshot_payload.get('steps', [])}
        if str(template.id) not in snapshot_step_ids:
            raise ValidationError(
                'El paso no pertenece a la versión del procedimiento de esta OT.',
            )
    elif template.procedure_id != wo.procedure_id:
        raise ValidationError(
            'El paso no pertenece al procedimiento de esta OT.',
        )
    ensure_checklist_response_not_stale(
        wo,
        template,
        client_updated_at=payload.get('client_updated_at'),
        force_override=force_override or bool(payload.get('force_override')),
    )
    ChecklistResponse.objects.update_or_create(
        work_order=wo,
        template=template,
        defaults={
            'value_check': payload.get('value_check'),
            'value_numeric': payload.get('value_numeric'),
            'value_text': payload.get('value_text'),
            'value_photo': payload.get('value_photo'),
            'notes': payload.get('notes'),
            'started_at': payload.get('started_at'),
            'duration_minutes': payload.get('duration_minutes'),
            'completed_by': user,
            'completed_at': timezone.now(),
            'synced': True,
        },
    )


def _process_wo_status(user, work_order_id, payload, force_override=False):
    from maintenance.models import WorkOrder
    wo = WorkOrder.objects.get(id=work_order_id, company=user.company_id)
    ensure_work_order_not_stale(
        wo,
        client_updated_at=payload.get('client_updated_at'),
        force_override=force_override or _get_force_override(payload),
    )
    action = payload.get('action')

    # Mapeo de acciones del frontend a estados del modelo
    status_map = {
        'start': 'IN_PROGRESS',
        'pause': 'ON_HOLD',
        'complete': 'COMPLETED',
        'verify': 'VERIFIED',
        'close': 'CLOSED',
    }
    new_status = status_map.get(action)
    if not new_status:
        raise ValidationError(f"Acción de sincronización inválida: {action}")

    # Usamos el servicio centralizado para validar transiciones y permisos
    transition_work_order(
        work_order=wo, target_status=new_status, user=user,
        reason=payload.get('data', {}).get('reason', 'Sincronizado desde modo offline')
    )


def _process_meter_reading(user, payload):
    from assets.models import EquipmentMeter, MeterReading
    data = payload.get('data', {})
    meter = EquipmentMeter.objects.get(
        id=data['meter'],
        equipment__area__division__company=user.company_id,
    )
    reading = MeterReading.objects.create(
        meter=meter,
        value=data['value'],
        reading_date=data.get('reading_date', timezone.now()),
        recorded_by=user,
        source='SYNC',
    )
    if reading.value > meter.current_reading:
        meter.current_reading = reading.value
        meter.last_reading_date = reading.reading_date
        meter.save(update_fields=['current_reading', 'last_reading_date'])


def _process_ai_feedback(user, payload):
    return AIFeedbackLog.objects.create(
        user=user,
        company=user.company,
        original_text=payload.get('user_message', ''),
        assistant_response=payload.get('assistant_message', ''),
        correction=payload.get('correction', ''),
        source='ONLINE' if payload.get('is_online') else 'OFFLINE',
        locale=payload.get('locale', getattr(user, 'preferred_language', 'es') or 'es'),
        metadata={
            'created_at_client': payload.get('created_at'),
        },
    )


@extend_schema(responses={200: dict})
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def sync_status_view(request):
    """Check sync status."""
    pending = SyncQueue.objects.filter(user=request.user, sync_status='PENDING').count()
    conflicts = SyncQueue.objects.filter(user=request.user, sync_status='CONFLICT').count()
    failed = SyncQueue.objects.filter(user=request.user, sync_status='FAILED').count()
    last_snapshot = SyncSnapshot.objects.filter(user=request.user).order_by('-downloaded_at').first()
    return Response({
        'pending_count': pending,
        'conflict_count': conflicts,
        'failed_count': failed,
        'last_download': last_snapshot.downloaded_at.isoformat() if last_snapshot else None,
    })


@extend_schema(request=dict, responses={201: dict})
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def ai_feedback_view(request):
    _process_ai_feedback(request.user, request.data)
    return Response({'status': 'saved'}, status=status.HTTP_201_CREATED)


@extend_schema(request=dict, responses={200: dict})
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def sync_resolve_conflict_view(request):
    """Resolve a sync conflict."""
    queue_id = request.data.get('queue_id')
    resolution = request.data.get('resolution', 'accept_local')  # 'accept_local' or 'accept_server'

    if resolution not in {'accept_local', 'accept_server'}:
        return Response({'detail': 'Invalid conflict resolution option.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        item = SyncQueue.objects.get(
            id=queue_id,
            user=request.user,
            sync_status=SyncQueue.SyncStatus.CONFLICT,
        )
        existing_resolution = item.conflict_resolution if isinstance(item.conflict_resolution, dict) else {}

        if resolution == 'accept_local':
            try:
                _process_sync_entity(
                    request.user,
                    item.entity_type,
                    item.entity_id,
                    item.payload,
                    force_override=True,
                )
            except SyncConflictError as exc:
                conflict_payload = {
                    **existing_resolution,
                    **_build_conflict_payload(exc.detail, item.id),
                    'resolution': resolution,
                }
                item.conflict_resolution = conflict_payload
                item.save(update_fields=['conflict_resolution'])
                return Response(conflict_payload, status=status.HTTP_409_CONFLICT)
            except (ObjectDoesNotExist, PermissionDenied, ValidationError) as exc:
                detail = str(getattr(exc, 'detail', exc))
                item.sync_status = SyncQueue.SyncStatus.FAILED
                item.conflict_resolution = {
                    **existing_resolution,
                    'resolution': resolution,
                    'error': detail,
                    'queue_id': str(item.id),
                }
                item.save(update_fields=['sync_status', 'conflict_resolution'])
                return Response({'detail': detail}, status=status.HTTP_400_BAD_REQUEST)

        item.sync_status = SyncQueue.SyncStatus.SYNCED
        item.conflict_resolution = {
            **existing_resolution,
            'resolution': resolution,
            'queue_id': str(item.id),
            'resolved_at': timezone.now().isoformat(),
            'error': None,
        }
        item.synced_at = timezone.now()
        item.save(update_fields=['sync_status', 'conflict_resolution', 'synced_at'])
        return Response({'status': 'resolved'})
    except SyncQueue.DoesNotExist:
        return Response({'detail': 'Conflict not found.'}, status=status.HTTP_404_NOT_FOUND)
