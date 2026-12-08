import time
import uuid
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from assets.models import Equipment, EquipmentDocument
from core.models import Area, AuditLog, Company, Division, SyncTombstone
from maintenance.models import (
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenanceProcedure,
    RemedyCode,
    WorkOrder,
)

from .models import AIFeedbackLog, SyncQueue
from .views import SYNC_SCHEMA_VERSION, _process_ai_feedback


class AIFeedbackSyncTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sentinel Demo Mining Sync', code='SYNC')
        self.user = User.objects.create_user(
            username='sync_user',
            password='secret',
            company=self.company,
            preferred_language='es',
        )

    def test_process_ai_feedback_persists_user_correction(self):
        _process_ai_feedback(self.user, {
            'user_message': 'abrir bomba 1',
            'assistant_message': 'Iniciando tarea de la bomba',
            'correction': 'Era revisar presión, no iniciar la OT',
            'is_online': False,
        })

        self.assertEqual(AIFeedbackLog.objects.count(), 1)
        feedback = AIFeedbackLog.objects.get()
        self.assertEqual(feedback.company, self.company)
        self.assertEqual(feedback.source, 'OFFLINE')
        self.assertIn('revisar presión', feedback.correction)


class SyncSecurityTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sync Co', code='SYNC-CO')
        self.user = User.objects.create_user(
            username='sync_api_user',
            password='secret',
            company=self.company,
        )
        self.user_without_company = User.objects.create_user(
            username='outsider_sync_user',
            password='secret',
            company=None,
        )

    def test_sync_download_requires_company_membership(self):
        self.client.force_authenticate(user=self.user_without_company)

        response = self.client.get(reverse('sync-download'))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_sync_upload_invalid_entity_type_is_marked_failed(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse('sync-upload'),
            {
                'items': [
                    {
                        'entity_type': 'unknown_entity',
                        'entity_id': str(uuid.uuid4()),
                        'payload': {},
                    },
                ],
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['results'][0]['status'], 'error')

        sync_item = SyncQueue.objects.get(user=self.user)
        self.assertEqual(sync_item.sync_status, SyncQueue.SyncStatus.FAILED)

    def test_sync_upload_invalid_work_order_id_returns_error_instead_of_crashing(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse('sync-upload'),
            {
                'items': [
                    {
                        'entity_type': 'work_order_status',
                        'entity_id': str(uuid.uuid4()),
                        'payload': {'action': 'start', 'data': {}},
                    },
                ],
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['results'][0]['status'], 'error')


class SyncConflictResolutionTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Conflict Co', code='CONFLICT')
        self.division = Division.objects.create(company=self.company, name='Planta', code='PLT')
        self.area = Area.objects.create(division=self.division, name='Trituración', code='TRIT')
        self.user = User.objects.create_user(
            username='sync_conflict_user',
            password='secret',
            company=self.company,
            division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.equipment = Equipment.objects.create(
            area=self.area,
            name='Bomba Conflicto',
            code='BC-001',
            brand='Flow',
            model='X1',
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company,
            name='Plan Sync',
            code='SYNC-PLAN',
            maintenance_type='PM_TIME',
            created_by=self.user,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Procedimiento Sync',
            estimated_duration_minutes=45,
        )
        self.step = ChecklistTemplate.objects.create(
            procedure=self.procedure,
            order=1,
            description='Verificar sello mecánico',
            step_type='CHECK',
            is_required=True,
        )
        now = timezone.now()
        self.work_order = WorkOrder.objects.create(
            number='WO-2026-999001',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            procedure=self.procedure,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status=WorkOrder.Status.SCHEDULED,
            title='OT con conflicto',
            description='Prueba de conflicto offline',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(days=1),
            assigned_to=self.user,
            requested_by=self.user,
        )
        from maintenance.services import create_or_replace_procedure_snapshot
        create_or_replace_procedure_snapshot(self.work_order, procedure=self.procedure)
        self.client.force_authenticate(user=self.user)

    def test_work_order_start_returns_conflict_for_stale_offline_copy(self):
        stale_timestamp = (self.work_order.updated_at - timedelta(minutes=5)).isoformat()

        response = self.client.post(
            reverse('workorder-start', args=[self.work_order.id]),
            {'client_updated_at': stale_timestamp},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data['current_status'], WorkOrder.Status.SCHEDULED)
        self.assertIn('server_updated_at', response.data)

        self.work_order.refresh_from_db()
        self.assertEqual(self.work_order.status, WorkOrder.Status.SCHEDULED)

    def test_work_order_start_allows_force_override_for_stale_copy(self):
        stale_timestamp = (self.work_order.updated_at - timedelta(minutes=5)).isoformat()

        response = self.client.post(
            reverse('workorder-start', args=[self.work_order.id]),
            {
                'client_updated_at': stale_timestamp,
                'force_override': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.work_order.refresh_from_db()
        self.assertEqual(self.work_order.status, WorkOrder.Status.IN_PROGRESS)

    def test_sync_upload_stale_work_order_status_is_marked_conflict(self):
        stale_timestamp = (self.work_order.updated_at - timedelta(minutes=5)).isoformat()

        response = self.client.post(
            reverse('sync-upload'),
            {
                'items': [
                    {
                        'entity_type': 'work_order_status',
                        'entity_id': str(self.work_order.id),
                        'payload': {
                            'action': 'start',
                            'data': {},
                            'client_updated_at': stale_timestamp,
                        },
                    },
                ],
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['results'][0]['status'], 'conflict')

        sync_item = SyncQueue.objects.get(user=self.user, entity_id=self.work_order.id)
        self.assertEqual(sync_item.sync_status, SyncQueue.SyncStatus.CONFLICT)
        self.assertEqual(response.data['results'][0]['queue_id'], str(sync_item.id))

    def test_checklist_submission_returns_conflict_for_stale_copy(self):
        ChecklistResponse.objects.create(
            work_order=self.work_order,
            template=self.step,
            value_check=True,
            completed_by=self.user,
            completed_at=timezone.now(),
            synced=True,
        )
        stale_timestamp = (timezone.now() - timedelta(minutes=10)).isoformat()

        response = self.client.post(
            reverse('workorder-submit-checklist', args=[self.work_order.id]),
            {
                'template_id': str(self.step.id),
                'value_check': False,
                'client_updated_at': stale_timestamp,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data['conflict_type'], 'checklist_response')

    def test_sync_resolve_conflict_accept_local_replays_stored_change(self):
        stale_timestamp = (self.work_order.updated_at - timedelta(minutes=5)).isoformat()
        sync_item = SyncQueue.objects.create(
            user=self.user,
            entity_type='work_order_status',
            entity_id=self.work_order.id,
            action=SyncQueue.Action.UPDATE,
            payload={
                'action': 'start',
                'data': {},
                'client_updated_at': stale_timestamp,
                'force_override': True,
            },
            sync_status=SyncQueue.SyncStatus.CONFLICT,
            conflict_resolution={'server_updated_at': self.work_order.updated_at.isoformat()},
        )

        response = self.client.post(
            reverse('sync-resolve'),
            {
                'queue_id': str(sync_item.id),
                'resolution': 'accept_local',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'resolved')

        sync_item.refresh_from_db()
        self.assertEqual(sync_item.sync_status, SyncQueue.SyncStatus.SYNCED)
        self.assertEqual(sync_item.conflict_resolution['resolution'], 'accept_local')

        self.work_order.refresh_from_db()
        self.assertEqual(self.work_order.status, WorkOrder.Status.IN_PROGRESS)

    def test_sync_resolve_conflict_accept_server_keeps_server_state(self):
        sync_item = SyncQueue.objects.create(
            user=self.user,
            entity_type='work_order_status',
            entity_id=self.work_order.id,
            action=SyncQueue.Action.UPDATE,
            payload={
                'action': 'start',
                'data': {},
                'client_updated_at': (self.work_order.updated_at - timedelta(minutes=5)).isoformat(),
            },
            sync_status=SyncQueue.SyncStatus.CONFLICT,
            conflict_resolution={'server_updated_at': self.work_order.updated_at.isoformat()},
        )

        response = self.client.post(
            reverse('sync-resolve'),
            {
                'queue_id': str(sync_item.id),
                'resolution': 'accept_server',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'resolved')

        sync_item.refresh_from_db()
        self.assertEqual(sync_item.sync_status, SyncQueue.SyncStatus.SYNCED)
        self.assertEqual(sync_item.conflict_resolution['resolution'], 'accept_server')
        self.assertIsNotNone(sync_item.synced_at)

        self.work_order.refresh_from_db()
        self.assertEqual(self.work_order.status, WorkOrder.Status.SCHEDULED)

    def test_sync_upload_stale_checklist_response_is_marked_conflict(self):
        ChecklistResponse.objects.create(
            work_order=self.work_order,
            template=self.step,
            value_check=True,
            completed_by=self.user,
            completed_at=timezone.now(),
            synced=True,
        )
        stale_timestamp = (timezone.now() - timedelta(minutes=10)).isoformat()

        response = self.client.post(
            reverse('sync-upload'),
            {
                'items': [
                    {
                        'entity_type': 'checklist_response',
                        'entity_id': str(self.work_order.id),
                        'payload': {
                            'template_id': str(self.step.id),
                            'value_check': False,
                            'client_updated_at': stale_timestamp,
                        },
                    },
                ],
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['results'][0]['status'], 'conflict')

        sync_item = SyncQueue.objects.get(user=self.user, entity_type='checklist_response', entity_id=self.work_order.id)
        self.assertEqual(sync_item.sync_status, SyncQueue.SyncStatus.CONFLICT)
        self.assertEqual(response.data['results'][0]['queue_id'], str(sync_item.id))

    def test_sync_status_view_reports_pending_conflict_and_failed_items(self):
        SyncQueue.objects.create(
            user=self.user,
            entity_type='work_order_status',
            entity_id=self.work_order.id,
            action=SyncQueue.Action.UPDATE,
            payload={'action': 'start', 'data': {}},
            sync_status=SyncQueue.SyncStatus.PENDING,
        )
        SyncQueue.objects.create(
            user=self.user,
            entity_type='checklist_response',
            entity_id=self.work_order.id,
            action=SyncQueue.Action.UPDATE,
            payload={'template_id': str(self.step.id), 'value_check': True},
            sync_status=SyncQueue.SyncStatus.CONFLICT,
        )
        SyncQueue.objects.create(
            user=self.user,
            entity_type='meter_reading',
            entity_id=uuid.uuid4(),
            action=SyncQueue.Action.UPDATE,
            payload={'data': {'meter': str(uuid.uuid4()), 'value': 10}},
            sync_status=SyncQueue.SyncStatus.FAILED,
        )

        response = self.client.get(reverse('sync-status'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['pending_count'], 1)
        self.assertEqual(response.data['conflict_count'], 1)
        self.assertEqual(response.data['failed_count'], 1)


class SyncDeltaDownloadTests(APITestCase):
    """Etapa E — delta sync (`?since=`) + lazy documents."""

    def setUp(self):
        self.company = Company.objects.create(name='Delta Sync Co', code='DELTA')
        self.division = Division.objects.create(
            company=self.company, name='Planta Norte', code='PN',
        )
        self.area = Area.objects.create(
            division=self.division, name='Chancado', code='CHN',
        )
        self.user = User.objects.create_user(
            username='delta_tech',
            password='secret',
            company=self.company,
            division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company,
            name='Plan Delta',
            code='DELTA-PLAN',
            maintenance_type='PM_TIME',
            created_by=self.user,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Proc Delta', estimated_duration_minutes=30,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Chancador', code='CH-DELTA-01',
            brand='Metso', model='C140',
        )

    def _make_wo(self, *, title='WO', status_value=WorkOrder.Status.SCHEDULED):
        from maintenance.services import create_or_replace_procedure_snapshot
        now = timezone.now()
        wo = WorkOrder.objects.create(
            number=f'WO-{uuid.uuid4().hex[:8]}',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            procedure=self.procedure,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status=status_value,
            title=title,
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(days=1),
            assigned_to=self.user,
            requested_by=self.user,
        )
        create_or_replace_procedure_snapshot(wo, procedure=self.procedure)
        return wo

    # --- Delta sync tests ---------------------------------------------------

    def test_full_dump_without_since_is_backward_compatible(self):
        self._make_wo(title='WO1')
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse('sync-download'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('work_orders', response.data)
        self.assertIn('equipment', response.data)
        self.assertIn('spare_parts', response.data)
        self.assertIn('failure_codes', response.data)
        self.assertEqual(response.data['schema_version'], SYNC_SCHEMA_VERSION)
        self.assertFalse(response.data['is_delta'])
        self.assertIsNone(response.data['since'])
        self.assertEqual(len(response.data['work_orders']), 1)

    def test_delta_returns_only_wos_updated_after_since(self):
        wo_old = self._make_wo(title='Old')
        # Force the "old" timestamp into the past so we can target it with since.
        WorkOrder.objects.filter(pk=wo_old.pk).update(
            updated_at=timezone.now() - timedelta(days=2),
        )
        checkpoint = timezone.now() - timedelta(days=1)
        wo_new = self._make_wo(title='New')
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'),
            {'since': checkpoint.isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['is_delta'])
        delivered_ids = {wo['id'] for wo in response.data['work_orders']}
        self.assertIn(str(wo_new.id), delivered_ids)
        self.assertNotIn(str(wo_old.id), delivered_ids)
        # v3: catalogs and spare_parts ARE present (filtered by updated_at).
        self.assertIn('spare_parts', response.data)
        self.assertIn('failure_codes', response.data)

    def test_delta_with_future_since_returns_empty_payload(self):
        self._make_wo(title='Present')
        self.client.force_authenticate(user=self.user)
        future = (timezone.now() + timedelta(days=1)).isoformat()

        response = self.client.get(reverse('sync-download'), {'since': future})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['is_delta'])
        self.assertEqual(response.data['work_orders'], [])
        self.assertEqual(response.data['equipment'], [])

    def test_invalid_since_returns_400(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse('sync-download'), {'since': 'not-a-date'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_max_work_orders_caps_response_size(self):
        for i in range(5):
            self._make_wo(title=f'WO{i}')
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'), {'max_work_orders': 2},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['work_orders']), 2)

    def test_multi_tenant_isolation_in_delta(self):
        other_company = Company.objects.create(name='Other Co', code='OTHER')
        other_division = Division.objects.create(
            company=other_company, name='Otra', code='OD',
        )
        other_area = Area.objects.create(
            division=other_division, name='Otra Area', code='OA',
        )
        other_user = User.objects.create_user(
            username='other_tech',
            password='secret',
            company=other_company,
            division=other_division,
            role=User.Role.TECHNICIAN,
        )
        other_plan = MaintenancePlan.objects.create(
            company=other_company, name='Other Plan', code='OTHER-PLAN',
            maintenance_type='PM_TIME', created_by=other_user,
        )
        other_proc = MaintenanceProcedure.objects.create(
            company=other_company,
            name='Other Proc', estimated_duration_minutes=10,
        )
        other_equipment = Equipment.objects.create(
            area=other_area, name='Other Eq', code='OTHER-EQ',
            brand='X', model='Y',
        )
        now = timezone.now()
        WorkOrder.objects.create(
            number='WO-OTHER-0001',
            company=other_company,
            division=other_division,
            equipment=other_equipment,
            procedure=other_proc,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status=WorkOrder.Status.SCHEDULED,
            title='Other WO',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(days=1),
            assigned_to=other_user,
            requested_by=other_user,
        )
        # Our own user gets none — their assigned list is empty.
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'),
            {'since': (now - timedelta(days=1)).isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['work_orders'], [])

    def test_download_does_not_create_audit_log_entries(self):
        self._make_wo(title='Audit check')
        audit_before = AuditLog.objects.count()
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse('sync-download'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Reads must never write AuditLog entries.
        self.assertEqual(AuditLog.objects.count(), audit_before)

    def test_delta_sync_scales_to_500_wos_without_timing_out(self):
        WorkOrder.objects.bulk_create([
            WorkOrder(
                number=f'WO-PERF-{i:04d}',
                company=self.company,
                division=self.division,
                equipment=self.equipment,
                procedure=self.procedure,
                maintenance_type='PM_TIME',
                priority='MEDIUM',
                status=WorkOrder.Status.SCHEDULED,
                title=f'Perf WO {i}',
                window_start=timezone.now(),
                window_ideal=timezone.now(),
                window_end=timezone.now() + timedelta(days=1),
                assigned_to=self.user,
                requested_by=self.user,
            )
            for i in range(500)
        ])
        self.client.force_authenticate(user=self.user)
        since = (timezone.now() - timedelta(days=1)).isoformat()

        started = time.monotonic()
        response = self.client.get(
            reverse('sync-download'),
            {'since': since, 'max_work_orders': 500},
        )
        elapsed = time.monotonic() - started

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['work_orders']), 500)
        # Smoke bound: detects pathological regressions (e.g. N+1) without
        # asserting a production benchmark. Real Postgres + server-class CPUs
        # run this well under 2s; the cap here tolerates Windows + SQLite CI.
        self.assertLess(elapsed, 10.0, f'Delta sync took {elapsed:.2f}s (>10s)')

    def test_delta_mode_strips_documents_from_equipment(self):
        EquipmentDocument.objects.create(
            equipment=self.equipment,
            title='Manual',
            document_type='MANUAL',
            file=SimpleUploadedFile('manual.pdf', b'%PDF-1.4 fake', content_type='application/pdf'),
        )
        self._make_wo(title='With Docs')
        self.client.force_authenticate(user=self.user)

        full = self.client.get(reverse('sync-download'))
        delta = self.client.get(
            reverse('sync-download'),
            {'since': (timezone.now() - timedelta(days=1)).isoformat()},
        )

        self.assertEqual(full.status_code, status.HTTP_200_OK)
        self.assertTrue(any(eq.get('documents') for eq in full.data['equipment']))
        self.assertEqual(delta.status_code, status.HTTP_200_OK)
        self.assertTrue(delta.data['is_delta'])
        for eq in delta.data['equipment']:
            self.assertEqual(eq['documents'], [])

    def test_delta_includes_catalogs_modified_after_since(self):
        # Catalog seeded before the cursor — must NOT appear.
        FailureCode.objects.create(
            company=self.company, code='FM-OLD', description='Old mode',
        )
        checkpoint = timezone.now()
        # Force the pre-cursor row into the past (auto_now ran on create).
        FailureCode.objects.filter(code='FM-OLD').update(
            updated_at=checkpoint - timedelta(days=2),
        )
        # Catalog seeded after the cursor — must appear.
        recent = FailureCode.objects.create(
            company=self.company, code='FM-NEW', description='Hydraulic leak',
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'),
            {'since': (checkpoint - timedelta(hours=1)).isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_codes = {fc['code'] for fc in response.data['failure_codes']}
        self.assertIn('FM-NEW', returned_codes)
        self.assertNotIn('FM-OLD', returned_codes)
        self.assertEqual(
            {str(recent.id)},
            {fc['id'] for fc in response.data['failure_codes']},
        )

    def test_delta_includes_spare_parts_modified_after_since(self):
        from inventory.models import SparePart

        stale = SparePart.objects.create(
            company=self.company, sku='SKU-OLD', part_number='PN1',
            name='Old part', category='MISC',
        )
        SparePart.objects.filter(pk=stale.pk).update(
            updated_at=timezone.now() - timedelta(days=2),
        )
        checkpoint = timezone.now() - timedelta(hours=1)
        fresh = SparePart.objects.create(
            company=self.company, sku='SKU-NEW', part_number='PN2',
            name='New part', category='MISC',
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'), {'since': checkpoint.isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned = {sp['id'] for sp in response.data['spare_parts']}
        self.assertIn(str(fresh.id), returned)
        self.assertNotIn(str(stale.id), returned)

    def test_delta_brings_equipment_touched_after_since_even_without_wo(self):
        # New equipment without any WO referencing it — should still ship in
        # delta mode because its updated_at is fresh.
        fresh_eq = Equipment.objects.create(
            area=self.area, name='Fresh', code='FRESH-01',
            brand='Brand', model='M',
        )
        checkpoint = timezone.now() - timedelta(hours=1)
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'), {'since': checkpoint.isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        equipment_ids = {eq['id'] for eq in response.data['equipment']}
        self.assertIn(str(fresh_eq.id), equipment_ids)

    def test_schema_version_is_bumped_to_v4(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse('sync-download'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['schema_version'], 4)

    def test_delta_reports_hard_deleted_failure_code_ids(self):
        doomed = FailureCode.objects.create(
            company=self.company, code='FM-GONE', description='To be removed',
        )
        checkpoint = timezone.now() - timedelta(seconds=1)
        doomed_id = str(doomed.id)
        # The signal defers to transaction.on_commit; capture forces it to
        # run inside Django TestCase's wrapping transaction.
        with self.captureOnCommitCallbacks(execute=True):
            doomed.delete()
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'), {'since': checkpoint.isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('failure_codes', response.data['deleted_ids'])
        self.assertIn(doomed_id, response.data['deleted_ids']['failure_codes'])

    def test_tombstones_respect_company_scope(self):
        other_company = Company.objects.create(name='Tomb Other', code='TOMB-OTH')
        other_fc = FailureCode.objects.create(
            company=other_company, code='FM-OTHER', description='Other co',
        )
        checkpoint = timezone.now() - timedelta(seconds=1)
        with self.captureOnCommitCallbacks(execute=True):
            other_fc.delete()
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-download'), {'since': checkpoint.isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['deleted_ids'], {})

    def test_tombstones_only_surface_in_delta_mode(self):
        fc = FailureCode.objects.create(
            company=self.company, code='FM-DROP', description='Drop me',
        )
        with self.captureOnCommitCallbacks(execute=True):
            fc.delete()
        self.client.force_authenticate(user=self.user)

        # Full sync omits deleted_ids content — the current state already
        # reflects the delete (the code is gone from the catalog).
        full_response = self.client.get(reverse('sync-download'))

        self.assertEqual(full_response.status_code, status.HTTP_200_OK)
        self.assertEqual(full_response.data['deleted_ids'], {})

    def test_tombstone_not_written_when_delete_transaction_rolls_back(self):
        from django.db import transaction
        baseline = SyncTombstone.objects.count()
        fc = FailureCode.objects.create(
            company=self.company, code='FM-ROLLBACK', description='Never actually gone',
        )
        fc_pk = fc.pk

        try:
            with transaction.atomic():
                with self.captureOnCommitCallbacks(execute=True):
                    fc.delete()
                    raise RuntimeError('rollback!')
        except RuntimeError:
            pass

        # No tombstone written because the on_commit never fired — the
        # inner atomic rolled back, so the delete itself was reverted.
        self.assertEqual(SyncTombstone.objects.count(), baseline)
        self.assertTrue(FailureCode.objects.filter(pk=fc_pk).exists())

    # --- Documents endpoint tests ------------------------------------------

    def test_documents_endpoint_returns_metadata_for_equipment(self):
        doc = EquipmentDocument.objects.create(
            equipment=self.equipment,
            title='Manual chancador',
            document_type='MANUAL',
            file=SimpleUploadedFile('m.pdf', b'%PDF-1.4', content_type='application/pdf'),
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-documents'),
            {'equipment_ids': str(self.equipment.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [d['id'] for d in response.data['documents']]
        self.assertIn(str(doc.id), ids)

    def test_documents_endpoint_enforces_company_isolation(self):
        other_company = Company.objects.create(name='Other 2', code='OTH2')
        other_div = Division.objects.create(
            company=other_company, name='Otra', code='OD2',
        )
        other_area = Area.objects.create(
            division=other_div, name='A', code='A2',
        )
        other_eq = Equipment.objects.create(
            area=other_area, name='Foreign', code='FOREIGN-01',
            brand='x', model='y',
        )
        EquipmentDocument.objects.create(
            equipment=other_eq,
            title='Foreign manual',
            document_type='MANUAL',
            file=SimpleUploadedFile('f.pdf', b'%PDF-1.4', content_type='application/pdf'),
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-documents'),
            {'equipment_ids': str(other_eq.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['documents'], [])

    def test_documents_endpoint_rejects_invalid_uuid(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse('sync-documents'),
            {'equipment_ids': 'not-a-uuid'},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_documents_endpoint_returns_empty_when_no_ids_given(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(reverse('sync-documents'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['documents'], [])
