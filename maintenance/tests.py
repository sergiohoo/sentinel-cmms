from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.test import TestCase
from django.utils import timezone
from freezegun import freeze_time
from rest_framework import status as http_status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from accounts.models import Shift, User, UserRoleMembership
from assets.models import Equipment
from core.models import Area, AuditLog, Company, Division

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
from .serializers import ChecklistResponseWriteSerializer
from .services import (
    create_or_replace_procedure_snapshot,
    generate_work_order_number,
    submit_checklist_responses,
    transition_work_order,
)


class WorkOrderServiceTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sentinel Demo Mining', code='SENTINEL')
        self.division = Division.objects.create(company=self.company, name='Planta', code='PLT')
        self.area = Area.objects.create(division=self.division, name='Molienda', code='MOL')
        self.user = User.objects.create_user(
            username='tech',
            password='secret',
            company=self.company,
            division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.equipment = Equipment.objects.create(
            area=self.area,
            name='Bomba 1',
            code='P-001',
            brand='Flow',
            model='X1',
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company,
            name='PM Bomba',
            code='PM-001',
            maintenance_type='PM_TIME',
            created_by=self.user,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina estándar',
            estimated_duration_minutes=60,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.step = ChecklistTemplate.objects.create(
            procedure=self.procedure,
            order=1,
            description='Inspección visual',
            step_type='CHECK',
            is_required=True,
        )
        now = timezone.now()
        self.work_order = WorkOrder.objects.create(
            number='WO-2026-000001',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            procedure=self.procedure,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status='SCHEDULED',
            title='OT de prueba',
            description='OT de prueba',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(days=1),
            assigned_to=self.user,
            requested_by=self.user,
        )
        create_or_replace_procedure_snapshot(self.work_order, procedure=self.procedure)

    def test_submit_checklist_and_complete_work_order(self):
        transition_work_order(self.work_order, WorkOrder.Status.IN_PROGRESS, self.user)
        responses = submit_checklist_responses(
            self.work_order,
            [{'_template': self.step, 'template_id': self.step.id, 'value_check': True}],
            self.user,
        )

        self.assertEqual(len(responses), 1)

        completed = transition_work_order(self.work_order, WorkOrder.Status.COMPLETED, self.user)
        self.assertEqual(completed.status, WorkOrder.Status.COMPLETED)
        self.assertIsNotNone(completed.completed_at)

    def test_checklist_serializer_blocks_cross_company_template(self):
        other_company = Company.objects.create(name='Otra', code='OTRA')
        other_division = Division.objects.create(company=other_company, name='Div', code='DIV')
        other_area = Area.objects.create(division=other_division, name='Area', code='AR')
        other_user = User.objects.create_user(username='other', password='secret', company=other_company)
        other_equipment = Equipment.objects.create(
            area=other_area,
            name='Equipo externo',
            code='EXT-001',
            brand='Other',
            model='Z9',
        )
        other_plan = MaintenancePlan.objects.create(
            company=other_company,
            name='PM externo',
            code='PM-EXT',
            maintenance_type='PM_TIME',
            created_by=other_user,
        )
        other_procedure = MaintenanceProcedure.objects.create(
            company=other_company,
            name='Proc externo',
            estimated_duration_minutes=30,
        )
        PlanProcedure.objects.create(
            plan=other_plan, procedure=other_procedure, order=1,
        )
        other_template = ChecklistTemplate.objects.create(
            procedure=other_procedure,
            order=1,
            description='Paso externo',
            step_type='CHECK',
        )

        serializer = ChecklistResponseWriteSerializer(
            data={'template_id': other_template.id, 'value_check': True},
            context={'request': SimpleNamespace(user=self.user), 'work_order': self.work_order},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn('template_id', serializer.errors)

    def test_generate_work_order_number_uses_next_sequence(self):
        next_number = generate_work_order_number(timezone.now())

        self.assertEqual(next_number, 'WO-2026-000002')

    def test_generate_work_order_number_ignores_non_numeric_seeded_suffixes(self):
        """Regression — seed inserts `WO-YYYY-S####` / `WO-YYYY-O####` numbers;
        the generator must skip them instead of crashing on `int('S0014')`.
        """
        now = timezone.now()
        base = dict(
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            maintenance_type='CM_PLANNED',
            priority='MEDIUM',
            status='REQUESTED',
            title='seeded',
            description='seeded',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(hours=1),
            requested_by=self.user,
        )
        # Mix a shutdown-style WO (letter prefix), a 5-digit numeric WO, and a
        # 6-digit numeric WO from a prior year — the generator must ignore the
        # first two (wrong format / wrong prefix) but honour the 5-digit one
        # for the current year as a valid numeric seed.
        WorkOrder.objects.create(number=f'WO-{now.year}-S0014', **base)
        WorkOrder.objects.create(number=f'WO-{now.year}-O0009', **base)
        WorkOrder.objects.create(number=f'WO-{now.year}-00150', **base)
        WorkOrder.objects.create(number='WO-2020-999999', **base)

        self.assertEqual(
            generate_work_order_number(now),
            f'WO-{now.year}-000151',
        )


class WorkOrderCRUDEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Mining CRUD', code='MCRUD')
        self.other_company = Company.objects.create(name='Other CRUD', code='OCRUD')

        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='AR')
        other_div = Division.objects.create(company=self.other_company, name='Div2', code='DV2')
        self.other_area = Area.objects.create(division=other_div, name='Area2', code='AR2')

        self.supervisor = User.objects.create_user(
            username='crud_super', password='super-secret-123',
            company=self.company, division=self.division,
            role=User.Role.SUPERVISOR,
        )
        self.technician = User.objects.create_user(
            username='crud_tech', password='super-secret-123',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.other_tech = User.objects.create_user(
            username='other_tech', password='super-secret-123',
            company=self.other_company,
            role=User.Role.TECHNICIAN,
        )

        self.equipment = Equipment.objects.create(
            area=self.area, name='Chancador', code='CHP-100',
            brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=self.other_area, name='Other', code='OTH-100',
            brand='X', model='Y',
        )
        self.client.force_authenticate(self.supervisor)

    def _base_payload(self, **overrides):
        now = timezone.now()
        data = {
            'equipment': str(self.equipment.id),
            'maintenance_type': 'CM_PLANNED',
            'priority': 'HIGH',
            'title': 'Reparar bomba',
            'description': 'Fuga en sello',
            'window_start': now.isoformat(),
            'window_ideal': (now + timedelta(hours=2)).isoformat(),
            'window_end': (now + timedelta(hours=6)).isoformat(),
            'estimated_hours': '4.00',
        }
        data.update(overrides)
        return data

    def test_create_work_order_without_assignee_is_requested(self):
        response = self.client.post('/api/v1/work-orders/', self._base_payload(), format='json')
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        wo = WorkOrder.objects.get(id=response.data['id'])
        self.assertEqual(wo.status, WorkOrder.Status.REQUESTED)
        self.assertEqual(wo.division_id, self.division.id)
        self.assertEqual(wo.company_id, self.company.id)
        self.assertTrue(wo.number.startswith('WO-'))

    def test_create_with_assignee_transitions_to_planned(self):
        response = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(assigned_to=str(self.technician.id)),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        wo = WorkOrder.objects.get(id=response.data['id'])
        self.assertEqual(wo.status, WorkOrder.Status.PLANNED)
        self.assertEqual(wo.assigned_to_id, self.technician.id)

    def test_equipment_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(equipment=str(self.other_equipment.id)),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment', response.data)

    def test_assignee_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(assigned_to=str(self.other_tech.id)),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('assigned_to', response.data)

    def test_window_ordering_validated(self):
        now = timezone.now()
        bad = self._base_payload(
            window_start=(now + timedelta(hours=5)).isoformat(),
            window_ideal=(now + timedelta(hours=2)).isoformat(),
            window_end=(now + timedelta(hours=6)).isoformat(),
        )
        response = self.client.post('/api/v1/work-orders/', bad, format='json')
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_create_window_start_in_the_past_rejected(self):
        """New WOs cannot start in the past. Existing WOs can still be moved
        backwards via update / schedule (corrective WO from yesterday)."""
        yesterday = timezone.now() - timedelta(days=1)
        bad = self._base_payload(
            window_start=yesterday.isoformat(),
            window_ideal=yesterday.isoformat(),
            window_end=(yesterday + timedelta(hours=2)).isoformat(),
        )
        response = self.client.post('/api/v1/work-orders/', bad, format='json')
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('window_start', response.data)

    def test_create_window_start_today_allowed(self):
        """A WO whose window starts today (even a few minutes ago) is OK —
        the rule is about the date, not the exact instant."""
        today_morning = timezone.localtime(timezone.now()).replace(
            hour=6, minute=0, second=0, microsecond=0,
        )
        ok = self._base_payload(
            window_start=today_morning.isoformat(),
            window_ideal=(today_morning + timedelta(hours=2)).isoformat(),
            window_end=(today_morning + timedelta(hours=6)).isoformat(),
        )
        response = self.client.post('/api/v1/work-orders/', ok, format='json')
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)

    def test_create_survives_non_numeric_seeded_suffix(self):
        """Regression — after `seed_chancado_demo` inserts `WO-YYYY-S####`,
        POST /api/v1/work-orders/ must still generate a valid next number
        instead of crashing with `invalid literal for int()`.
        """
        now = timezone.now()
        WorkOrder.objects.create(
            number=f'WO-{now.year}-S0014',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            maintenance_type='CM_PLANNED',
            priority='MEDIUM',
            status='REQUESTED',
            title='seeded',
            description='seeded',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(hours=1),
            requested_by=self.supervisor,
        )
        response = self.client.post('/api/v1/work-orders/', self._base_payload(), format='json')
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['number'], f'WO-{now.year}-000001')

    def test_export_work_order_pdf(self):
        create_resp = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(assigned_to=str(self.technician.id)),
            format='json',
        )
        wo_id = create_resp.data['id']
        response = self.client.get(f'/api/v1/work-orders/{wo_id}/export/pdf/')
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_export_compliance_xlsx(self):
        response = self.client.get('/api/v1/reports/compliance/export/?days=30')
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertIn('spreadsheetml', response['Content-Type'])
        self.assertTrue(response.content.startswith(b'PK'))

    def test_update_planning_fields_blocked_when_in_progress(self):
        create_resp = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(assigned_to=str(self.technician.id)),
            format='json',
        )
        wo_id = create_resp.data['id']
        wo = WorkOrder.objects.get(id=wo_id)
        wo.status = WorkOrder.Status.IN_PROGRESS
        wo.save(update_fields=['status'])

        response = self.client.patch(
            f'/api/v1/work-orders/{wo_id}/',
            {'window_end': (timezone.now() + timedelta(days=5)).isoformat()},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_create_with_procedure_emits_initial_snapshot(self):
        plan = MaintenancePlan.objects.create(
            company=self.company, name='PM CRUD', code='PMCRUD',
            maintenance_type='PM_TIME', created_by=self.supervisor,
        )
        procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina CRUD', estimated_duration_minutes=30,
        )
        PlanProcedure.objects.create(plan=plan, procedure=procedure, order=1)
        ChecklistTemplate.objects.create(
            procedure=procedure, order=1, description='Paso 1',
            step_type='CHECK', is_required=True,
        )
        response = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(
                assigned_to=str(self.technician.id),
                plan=str(plan.id),
                procedure=str(procedure.id),
            ),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        wo = WorkOrder.objects.get(id=response.data['id'])
        self.assertTrue(hasattr(wo, 'procedure_snapshot'))
        self.assertEqual(wo.procedure_snapshot.procedure_id, procedure.id)
        self.assertEqual(len(wo.procedure_snapshot.snapshot_data['steps']), 1)

    def test_create_without_procedure_has_no_snapshot(self):
        response = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        wo = WorkOrder.objects.get(id=response.data['id'])
        self.assertFalse(hasattr(wo, 'procedure_snapshot') and wo.procedure_snapshot is not None
                         and WorkOrderProcedureSnapshot.objects.filter(work_order=wo).exists())

    def test_assigning_procedure_via_patch_creates_snapshot(self):
        plan = MaintenancePlan.objects.create(
            company=self.company, name='PM CRUD2', code='PMCRUD2',
            maintenance_type='PM_TIME', created_by=self.supervisor,
        )
        procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina CRUD2', estimated_duration_minutes=30,
        )
        PlanProcedure.objects.create(plan=plan, procedure=procedure, order=1)
        ChecklistTemplate.objects.create(
            procedure=procedure, order=1, description='Paso 1',
            step_type='CHECK', is_required=True,
        )
        # Create WO without procedure (corrective ad-hoc)
        create_resp = self.client.post(
            '/api/v1/work-orders/',
            self._base_payload(),
            format='json',
        )
        wo_id = create_resp.data['id']
        self.assertFalse(
            WorkOrderProcedureSnapshot.objects.filter(work_order_id=wo_id).exists(),
        )
        # Planner assigns plan + procedure later via PATCH.
        patch_resp = self.client.patch(
            f'/api/v1/work-orders/{wo_id}/',
            {'plan': str(plan.id), 'procedure': str(procedure.id)},
            format='json',
        )
        self.assertEqual(patch_resp.status_code, http_status.HTTP_200_OK, patch_resp.data)
        snapshot = WorkOrderProcedureSnapshot.objects.get(work_order_id=wo_id)
        self.assertEqual(snapshot.procedure_id, procedure.id)
        self.assertEqual(len(snapshot.snapshot_data['steps']), 1)


class ProcedureBuilderEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Proc Co', code='PROC')
        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='AR')
        self.user = User.objects.create_user(
            username='proc_super', password='super-secret-123',
            company=self.company, role=User.Role.SUPERVISOR,
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company,
            name='PM Plan',
            code='PM-PROC-001',
            maintenance_type='PM_TIME',
            created_by=self.user,
        )
        self.client.force_authenticate(self.user)

    def _payload(self, **overrides):
        # Bloque 2.A.6.b — el field ``plan`` ya no se acepta en el body
        # (rechazado con 400 si está presente). El procedure nace
        # huérfano del plan; la asociación a un plan es endpoint
        # dedicado en 2.A.7.
        data = {
            'name': 'Rutina semanal',
            'estimated_duration_minutes': 90,
            'required_personnel_count': 2,
            'checklist_items': [
                {'order': 1, 'description': 'Verificar nivel de aceite', 'step_type': 'CHECK', 'is_required': True},
                {'order': 2, 'description': 'Medir vibración', 'step_type': 'MEASUREMENT', 'unit': 'mm/s', 'min_value': '0', 'max_value': '4.5'},
                {'order': 3, 'description': 'Fotografiar manto', 'step_type': 'PHOTO'},
            ],
        }
        data.update(overrides)
        return data

    def test_create_procedure_with_steps(self):
        response = self.client.post('/api/v1/maintenance-procedures/', self._payload(), format='json')
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        procedure = MaintenanceProcedure.objects.get(id=response.data['id'])
        self.assertEqual(procedure.checklist_items.count(), 3)
        self.assertEqual(
            list(procedure.checklist_items.order_by('order').values_list('step_type', flat=True)),
            ['CHECK', 'MEASUREMENT', 'PHOTO'],
        )

    def test_update_replaces_steps(self):
        create_resp = self.client.post('/api/v1/maintenance-procedures/', self._payload(), format='json')
        proc_id = create_resp.data['id']
        first_step_id = ChecklistTemplate.objects.filter(procedure_id=proc_id).first().id

        update_payload = self._payload()
        update_payload['checklist_items'] = [
            {'id': str(first_step_id), 'order': 1, 'description': 'Verificar nivel (actualizado)', 'step_type': 'CHECK'},
            {'order': 2, 'description': 'Paso nuevo', 'step_type': 'TEXT'},
        ]
        response = self.client.put(
            f'/api/v1/maintenance-procedures/{proc_id}/',
            update_payload,
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        steps = ChecklistTemplate.objects.filter(procedure_id=proc_id).order_by('order')
        self.assertEqual(steps.count(), 2)
        self.assertEqual(steps[0].description, 'Verificar nivel (actualizado)')
        self.assertEqual(steps[1].step_type, 'TEXT')

    def test_add_checklist_item_action(self):
        create_resp = self.client.post('/api/v1/maintenance-procedures/', self._payload(), format='json')
        proc_id = create_resp.data['id']
        response = self.client.post(
            f'/api/v1/maintenance-procedures/{proc_id}/checklist-items/',
            {'description': 'Paso agregado al final', 'step_type': 'CHECK', 'is_required': False},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['order'], 4)

    def test_reorder_checklist_items(self):
        create_resp = self.client.post('/api/v1/maintenance-procedures/', self._payload(), format='json')
        proc_id = create_resp.data['id']
        ids = list(
            ChecklistTemplate.objects.filter(procedure_id=proc_id)
            .order_by('order')
            .values_list('id', flat=True)
        )
        reversed_ids = [str(i) for i in reversed(ids)]
        response = self.client.post(
            f'/api/v1/maintenance-procedures/{proc_id}/reorder/',
            {'items': reversed_ids},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        new_order = list(
            ChecklistTemplate.objects.filter(procedure_id=proc_id)
            .order_by('order')
            .values_list('id', flat=True)
        )
        self.assertEqual([str(i) for i in new_order], reversed_ids)

    def test_create_plan_with_nested_triggers_and_equipment(self):
        response = self.client.post(
            '/api/v1/maintenance-plans/',
            {
                'code': 'PM-PLAN-TEST',
                'name': 'Mantención trimestral',
                'maintenance_type': 'PM_TIME',
                'description': 'Rutina trimestral',
                'is_active': True,
                'equipment': [str(Equipment.objects.create(
                    area=self.area, name='Eq Plan Test', code='PLN-001',
                    brand='X', model='Y',
                ).id)],
                'triggers': [
                    {
                        'trigger_type': 'CALENDAR',
                        'interval_days': 90,
                        'tolerance_before': 5, 'tolerance_after': 5,
                    },
                    {
                        'trigger_type': 'METER',
                        'meter_type': 'hours', 'meter_interval': '500.00',
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED, response.data)
        plan = MaintenancePlan.objects.get(code='PM-PLAN-TEST')
        self.assertEqual(plan.triggers.count(), 2)
        self.assertEqual(plan.plan_equipment.count(), 1)

    def test_calendar_trigger_without_interval_rejected(self):
        response = self.client.post(
            '/api/v1/maintenance-plans/',
            {
                'code': 'PM-BAD-1',
                'name': 'Plan inválido',
                'maintenance_type': 'PM_TIME',
                'triggers': [{'trigger_type': 'CALENDAR'}],
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_duplicate_plan_code_rejected(self):
        MaintenancePlan.objects.create(
            company=self.company, name='Existing', code='PM-DUP',
            maintenance_type='PM_TIME', created_by=self.user,
        )
        response = self.client.post(
            '/api/v1/maintenance-plans/',
            {
                'code': 'PM-DUP', 'name': 'Otro',
                'maintenance_type': 'PM_TIME',
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_plan_equipment_from_other_company_rejected(self):
        other_company = Company.objects.create(name='Other plan', code='OTPL')
        other_div = Division.objects.create(company=other_company, name='X', code='X')
        other_area = Area.objects.create(division=other_div, name='X', code='X')
        other_eq = Equipment.objects.create(
            area=other_area, name='Otro', code='OTHER-PLN-001', brand='X', model='Y',
        )
        response = self.client.post(
            '/api/v1/maintenance-plans/',
            {
                'code': 'PM-XCO',
                'name': 'Plan mixto',
                'maintenance_type': 'PM_TIME',
                'equipment': [str(other_eq.id)],
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)

    # --- Failure taxonomy tests ---
    def test_create_failure_cause_remedy_codes(self):
        f_resp = self.client.post(
            '/api/v1/failure-codes/',
            {'code': 'FC-001', 'description': 'Desgaste manto', 'category': 'MECHANICAL'},
            format='json',
        )
        self.assertEqual(f_resp.status_code, http_status.HTTP_201_CREATED, f_resp.data)

        c_resp = self.client.post(
            '/api/v1/cause-codes/',
            {'code': 'CC-001', 'description': 'Fatiga material'},
            format='json',
        )
        self.assertEqual(c_resp.status_code, http_status.HTTP_201_CREATED)

        r_resp = self.client.post(
            '/api/v1/remedy-codes/',
            {'code': 'RM-001', 'description': 'Reemplazo manto'},
            format='json',
        )
        self.assertEqual(r_resp.status_code, http_status.HTTP_201_CREATED)

        from maintenance.models import CauseCode, FailureCode, RemedyCode
        self.assertEqual(FailureCode.objects.get(code='FC-001').company_id, self.company.id)
        self.assertEqual(CauseCode.objects.get(code='CC-001').company_id, self.company.id)
        self.assertEqual(RemedyCode.objects.get(code='RM-001').company_id, self.company.id)

    def test_duplicate_failure_code_rejected(self):
        from maintenance.models import FailureCode
        FailureCode.objects.create(company=self.company, code='FC-DUP', description='x', category='MECHANICAL')
        response = self.client.post(
            '/api/v1/failure-codes/',
            {'code': 'FC-DUP', 'description': 'otro', 'category': 'MECHANICAL'},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_plan_from_other_company_rejected(self):
        other_company = Company.objects.create(name='Other', code='OTH')
        other_user = User.objects.create_user(username='other', password='x', company=other_company)
        other_plan = MaintenancePlan.objects.create(
            company=other_company,
            name='PM Ext',
            code='PM-EXT-999',
            maintenance_type='PM_TIME',
            created_by=other_user,
        )
        response = self.client.post(
            '/api/v1/maintenance-procedures/',
            self._payload(plan=str(other_plan.id)),
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('plan', response.data)


# ---------------------------------------------------------------------------
# Stage 8 — browsable history tests
# ---------------------------------------------------------------------------

class _HistoryTestSetup(APITestCase):
    """Shared fixtures for checklist-response and status-log history tests."""

    def setUp(self):
        self.company = Company.objects.create(name='Hist Co', code='HCO')
        self.other_company = Company.objects.create(name='Other Hist', code='OHCO')

        self.division = Division.objects.create(company=self.company, name='Div', code='HDIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='HAR')
        other_div = Division.objects.create(company=self.other_company, name='Div2', code='OHDIV')
        other_area = Area.objects.create(division=other_div, name='A2', code='OHAR')

        self.superintendent = User.objects.create_user(
            username='hist_super', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )
        self.technician = User.objects.create_user(
            username='hist_tech', password='DemoLocal2026!',
            company=self.company, division=self.division, role=User.Role.TECHNICIAN,
        )

        self.equipment = Equipment.objects.create(
            area=self.area, name='Eq', code='HIST-EQ-1', brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=other_area, name='Other', code='HIST-EQ-OTH', brand='X', model='Y',
        )

        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='Plan', code='HPL', maintenance_type='PM_TIME',
            created_by=self.superintendent,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina', estimated_duration_minutes=30,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.template = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=1, description='Paso 1', step_type='CHECK',
        )

        now = timezone.now()
        self.wo = WorkOrder.objects.create(
            number='WO-HIST-1',
            company=self.company, division=self.division, equipment=self.equipment,
            procedure=self.procedure, maintenance_type='PM_TIME',
            priority='MEDIUM', status='COMPLETED', title='T', description='D',
            window_start=now, window_ideal=now, window_end=now + timedelta(days=1),
            assigned_to=self.technician, requested_by=self.superintendent,
        )
        create_or_replace_procedure_snapshot(self.wo, procedure=self.procedure)

        other_plan = MaintenancePlan.objects.create(
            company=self.other_company, name='P2', code='HPLO', maintenance_type='PM_TIME',
            created_by=User.objects.create_user(
                username='other_super', password='x', company=self.other_company,
                role=User.Role.SUPERINTENDENT,
            ),
        )
        other_proc = MaintenanceProcedure.objects.create(
            company=self.other_company,
            name='P', estimated_duration_minutes=10,
        )
        PlanProcedure.objects.create(plan=other_plan, procedure=other_proc, order=1)
        self.other_template = ChecklistTemplate.objects.create(
            procedure=other_proc, order=1, description='x', step_type='CHECK',
        )
        self.other_wo = WorkOrder.objects.create(
            number='WO-HIST-OTH',
            company=self.other_company, division=other_div, equipment=self.other_equipment,
            procedure=other_proc, maintenance_type='PM_TIME',
            priority='LOW', status='COMPLETED', title='T', description='D',
            window_start=now, window_ideal=now, window_end=now + timedelta(days=1),
        )
        create_or_replace_procedure_snapshot(self.other_wo, procedure=other_proc)


class ChecklistResponseHistoryTests(_HistoryTestSetup):

    def setUp(self):
        super().setUp()
        self.response = ChecklistResponse.objects.create(
            work_order=self.wo, template=self.template,
            value_check=True, is_within_spec=True,
            completed_by=self.technician, completed_at=timezone.now(),
        )
        self.other_response = ChecklistResponse.objects.create(
            work_order=self.other_wo, template=self.other_template,
            value_check=False, is_within_spec=False,
            completed_at=timezone.now(),
        )

    # 1. Happy path
    def test_superintendent_can_list_responses(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/checklist-responses/')
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        ids = {item['id'] for item in response.data['results']}
        self.assertIn(str(self.response.id), ids)

    # 2. Permission denied (anonymous)
    def test_anonymous_denied(self):
        response = self.client.get('/api/v1/checklist-responses/')
        self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    # 3. Multi-tenant isolation
    def test_cross_company_response_not_listed(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/checklist-responses/')
        ids = {item['id'] for item in response.data['results']}
        self.assertNotIn(str(self.other_response.id), ids)

    def test_cross_company_retrieve_is_404(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(f'/api/v1/checklist-responses/{self.other_response.id}/')
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    # 4. Validation / filters
    def test_filter_by_equipment(self):
        other_eq = Equipment.objects.create(
            area=self.area, name='Eq2', code='HIST-EQ-2', brand='X', model='Y',
        )
        now = timezone.now()
        other_wo = WorkOrder.objects.create(
            number='WO-HIST-2',
            company=self.company, division=self.division, equipment=other_eq,
            procedure=self.procedure, maintenance_type='PM_TIME',
            priority='LOW', status='COMPLETED', title='T', description='D',
            window_start=now, window_ideal=now, window_end=now + timedelta(days=1),
        )
        ChecklistResponse.objects.create(
            work_order=other_wo, template=self.template,
            value_check=True, is_within_spec=True,
            completed_by=self.technician, completed_at=timezone.now(),
        )
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(
            f'/api/v1/checklist-responses/?equipment={self.equipment.id}',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        ids = {item['id'] for item in response.data['results']}
        self.assertIn(str(self.response.id), ids)
        # response from other equipment must be filtered out
        equipment_codes = {item.get('equipment_code') for item in response.data['results']}
        self.assertEqual(equipment_codes, {self.equipment.code})

    # 5. Audit log — reads must NOT create audit entries
    def test_listing_does_not_create_audit_entries(self):
        baseline = AuditLog.objects.filter(entity_type='ChecklistResponse').count()
        self.client.force_authenticate(self.superintendent)
        self.client.get('/api/v1/checklist-responses/')
        self.assertEqual(
            AuditLog.objects.filter(entity_type='ChecklistResponse').count(),
            baseline,
        )


class WorkOrderStatusLogHistoryTests(_HistoryTestSetup):

    def setUp(self):
        super().setUp()
        self.log = WorkOrderStatusLog.objects.create(
            work_order=self.wo, from_status='PLANNED', to_status='SCHEDULED',
            changed_by=self.superintendent, reason='Ready',
        )
        self.other_log = WorkOrderStatusLog.objects.create(
            work_order=self.other_wo, from_status='PLANNED', to_status='SCHEDULED',
        )

    # 1. Happy path
    def test_superintendent_can_list_status_logs(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/work-order-status-logs/')
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        ids = {item['id'] for item in response.data['results']}
        self.assertIn(str(self.log.id), ids)

    # 2. Permission denied (anonymous)
    def test_anonymous_denied(self):
        response = self.client.get('/api/v1/work-order-status-logs/')
        self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    # 3. Multi-tenant isolation
    def test_cross_company_log_excluded(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/work-order-status-logs/')
        ids = {item['id'] for item in response.data['results']}
        self.assertNotIn(str(self.other_log.id), ids)

    # 4. Validation / filter by work order
    def test_filter_by_work_order(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(
            f'/api/v1/work-order-status-logs/?work_order={self.wo.id}',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        wo_numbers = {item['wo_number'] for item in response.data['results']}
        self.assertEqual(wo_numbers, {self.wo.number})

    # 5. Audit — reads don't emit audit entries
    def test_list_does_not_audit(self):
        baseline = AuditLog.objects.filter(entity_type='WorkOrderStatusLog').count()
        self.client.force_authenticate(self.superintendent)
        self.client.get('/api/v1/work-order-status-logs/')
        self.assertEqual(
            AuditLog.objects.filter(entity_type='WorkOrderStatusLog').count(),
            baseline,
        )


# ---------------------------------------------------------------------------
# TODO-UPGRADE Etapa A — failure taxonomy classification on completion
# ---------------------------------------------------------------------------

class WorkOrderCompletionClassificationTests(APITestCase):
    """Etapa A: corrective WOs require failure_code at close; preventive do not.

    Codes are company-scoped; FKs from another company must be rejected.
    Audit log must reflect the classification diff.
    """

    def setUp(self):
        self.company = Company.objects.create(name='Mining A', code='MINA')
        self.other_company = Company.objects.create(name='Mining B', code='MINB')

        self.division = Division.objects.create(company=self.company, name='Planta', code='PLT')
        self.area = Area.objects.create(division=self.division, name='Molienda', code='MOL')
        other_div = Division.objects.create(company=self.other_company, name='Planta B', code='PB')
        other_area = Area.objects.create(division=other_div, name='Molienda B', code='MB')

        self.supervisor = User.objects.create_user(
            username='sup_a', password='super-secret-123',
            company=self.company, division=self.division,
            role=User.Role.SUPERVISOR,
        )
        self.technician = User.objects.create_user(
            username='tech_a', password='super-secret-123',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.other_tech = User.objects.create_user(
            username='tech_b', password='super-secret-123',
            company=self.other_company,
            role=User.Role.TECHNICIAN,
        )

        self.equipment = Equipment.objects.create(
            area=self.area, name='Chancador', code='CHP-200', brand='X', model='Y',
        )
        other_eq = Equipment.objects.create(
            area=other_area, name='Chancador B', code='CHP-900', brand='X', model='Y',
        )

        # Company A taxonomy
        self.failure = FailureCode.objects.create(
            company=self.company, code='FM-HYD-01',
            description='Fuga hidráulica', category='MECHANICAL',
        )
        self.cause = CauseCode.objects.create(
            company=self.company, code='CA-WEAR', description='Desgaste sello',
        )
        self.remedy = RemedyCode.objects.create(
            company=self.company, code='RM-SEAL', description='Cambio sello',
        )

        # Company B taxonomy — must be rejected when assigned to WOs in company A
        self.foreign_failure = FailureCode.objects.create(
            company=self.other_company, code='FM-B-01', description='Cross-tenant',
        )

        now = timezone.now()

        def _wo(**kw):
            defaults = dict(
                company=self.company,
                division=self.division,
                equipment=self.equipment,
                maintenance_type='CM_PLANNED',
                priority='HIGH',
                status='IN_PROGRESS',
                title='OT correctiva',
                description='desc',
                window_start=now,
                window_ideal=now,
                window_end=now + timedelta(hours=4),
                assigned_to=self.technician,
                requested_by=self.supervisor,
                started_at=now,
            )
            defaults.update(kw)
            return WorkOrder.objects.create(**defaults)

        self.corrective = _wo(number='WO-2026-000101')
        self.preventive = _wo(
            number='WO-2026-000102',
            maintenance_type='PM_TIME',
            title='OT preventiva',
        )
        self.foreign_corrective = WorkOrder.objects.create(
            number='WO-2026-000103',
            company=self.other_company,
            division=other_div,
            equipment=other_eq,
            maintenance_type='CM_PLANNED',
            priority='HIGH',
            status='IN_PROGRESS',
            title='Ajena', description='desc',
            window_start=now, window_ideal=now, window_end=now + timedelta(hours=4),
            started_at=now,
        )

    # 1. Happy — supervisor closes a corrective WO with the three codes
    def test_supervisor_can_close_corrective_with_classification(self):
        self.client.force_authenticate(self.supervisor)
        response = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {
                'failure_code': str(self.failure.id),
                'cause_code': str(self.cause.id),
                'remedy_code': str(self.remedy.id),
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.corrective.refresh_from_db()
        self.assertEqual(self.corrective.status, WorkOrder.Status.COMPLETED)
        self.assertEqual(self.corrective.failure_code_id, self.failure.id)
        self.assertEqual(self.corrective.cause_code_id, self.cause.id)
        self.assertEqual(self.corrective.remedy_code_id, self.remedy.id)

    # 2. Permission denied — foreign technician cannot reach a WO of company A
    def test_foreign_user_cannot_complete(self):
        self.client.force_authenticate(self.other_tech)
        response = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {'failure_code': str(self.failure.id)},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
        self.corrective.refresh_from_db()
        self.assertEqual(self.corrective.status, WorkOrder.Status.IN_PROGRESS)

    # 3. Cross-company — failure_code from another company is rejected at serializer
    def test_cross_company_failure_code_rejected(self):
        self.client.force_authenticate(self.supervisor)
        response = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {'failure_code': str(self.foreign_failure.id)},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('failure_code', response.data)
        self.corrective.refresh_from_db()
        self.assertEqual(self.corrective.status, WorkOrder.Status.IN_PROGRESS)
        self.assertIsNone(self.corrective.failure_code_id)

    # 4. Validation — corrective WO without failure_code is blocked
    def test_corrective_without_failure_code_is_blocked(self):
        self.client.force_authenticate(self.supervisor)
        response = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('failure_code', response.data)
        self.assertIn('correctivas', str(response.data['failure_code']).lower())
        self.corrective.refresh_from_db()
        self.assertEqual(self.corrective.status, WorkOrder.Status.IN_PROGRESS)

    # 5. Audit — the classification diff is captured in AuditLog
    def test_audit_log_captures_classification_change(self):
        self.client.force_authenticate(self.supervisor)
        baseline = AuditLog.objects.filter(
            entity_type='WorkOrder',
            entity_id=str(self.corrective.id),
        ).count()
        response = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {
                'failure_code': str(self.failure.id),
                'cause_code': str(self.cause.id),
                'remedy_code': str(self.remedy.id),
            },
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        entries = AuditLog.objects.filter(
            entity_type='WorkOrder',
            entity_id=str(self.corrective.id),
        )
        self.assertGreater(entries.count(), baseline)
        classification_entry = next(
            (e for e in entries if 'failure_code_id' in (e.changes or {})),
            None,
        )
        self.assertIsNotNone(
            classification_entry,
            'Expected at least one audit entry with failure_code_id diff',
        )
        self.assertEqual(
            classification_entry.changes['failure_code_id']['to'],
            str(self.failure.id),
        )

    # 6. Preventive — closing a preventive WO needs no classification
    def test_preventive_closes_without_classification(self):
        self.client.force_authenticate(self.supervisor)
        response = self.client.post(
            f'/api/v1/work-orders/{self.preventive.id}/complete/',
            {},
            format='json',
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.preventive.refresh_from_db()
        self.assertEqual(self.preventive.status, WorkOrder.Status.COMPLETED)
        self.assertIsNone(self.preventive.failure_code_id)

    # 7. Specific — PDF export of a classified WO renders successfully
    def test_pdf_export_renders_for_classified_work_order(self):
        self.client.force_authenticate(self.supervisor)
        close = self.client.post(
            f'/api/v1/work-orders/{self.corrective.id}/complete/',
            {
                'failure_code': str(self.failure.id),
                'cause_code': str(self.cause.id),
                'remedy_code': str(self.remedy.id),
            },
            format='json',
        )
        self.assertEqual(close.status_code, http_status.HTTP_200_OK, close.data)
        response = self.client.get(f'/api/v1/work-orders/{self.corrective.id}/export/pdf/')
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))


# ---------------------------------------------------------------------------
# TODO-UPGRADE Etapa B — failure modes Pareto + drilldown report
# ---------------------------------------------------------------------------

class FailureModesReportEndpointTests(APITestCase):
    """Etapa B: /api/v1/kpis/failure-modes/ returns aggregated Pareto data.

    5 mandatory scenarios: happy, auth denied, multi-tenant isolation,
    period validation, and empty-company (no 500).
    """

    URL = '/api/v1/kpis/failure-modes/'

    def setUp(self):
        self.company = Company.objects.create(name='Mining A', code='FMA')
        self.other_company = Company.objects.create(name='Mining B', code='FMB')

        self.division = Division.objects.create(company=self.company, name='Planta', code='PLT')
        self.area = Area.objects.create(division=self.division, name='Molienda', code='MOL')
        other_div = Division.objects.create(company=self.other_company, name='Planta B', code='PB')
        other_area = Area.objects.create(division=other_div, name='Molienda B', code='MB')

        self.superintendent = User.objects.create_user(
            username='super_a', password='super-secret-123',
            company=self.company, division=self.division,
            role=User.Role.SUPERINTENDENT,
        )
        self.other_super = User.objects.create_user(
            username='super_b', password='super-secret-123',
            company=self.other_company,
            role=User.Role.SUPERINTENDENT,
        )

        # Taxonomy — company A
        self.fc_hyd = FailureCode.objects.create(
            company=self.company, code='FM-HYD-01',
            description='Fuga hidráulica', category='MECHANICAL',
        )
        self.fc_elec = FailureCode.objects.create(
            company=self.company, code='FM-ELE-01',
            description='Sobrecarga motor', category='ELECTRICAL',
        )
        # Unused code — should not appear
        FailureCode.objects.create(
            company=self.company, code='FM-INS-01',
            description='Sensor fuera de rango', category='INSTRUMENTATION',
        )

        # Company B taxonomy — used to prove isolation
        self.fc_foreign = FailureCode.objects.create(
            company=self.other_company, code='FM-B-01',
            description='Foreign', category='MECHANICAL',
        )

        # Two equipments in company A, one in company B
        self.eq_crusher = Equipment.objects.create(
            area=self.area, name='Chancador primario', code='CHP-001',
            brand='X', model='Y',
        )
        self.eq_conveyor = Equipment.objects.create(
            area=self.area, name='Correa transportadora', code='CVA-001',
            brand='X', model='Y',
        )
        self.foreign_eq = Equipment.objects.create(
            area=other_area, name='Chancador B', code='CHP-900',
            brand='X', model='Y',
        )

        now = timezone.now()

        def _wo(company, division, equipment, failure_code, actual_hours,
                number, maintenance_type='CM_PLANNED', status='COMPLETED',
                completed_offset_days=1):
            return WorkOrder.objects.create(
                number=number,
                company=company, division=division, equipment=equipment,
                maintenance_type=maintenance_type,
                priority='HIGH', status=status,
                title='OT', description='desc',
                window_start=now - timedelta(days=completed_offset_days + 1),
                window_ideal=now - timedelta(days=completed_offset_days),
                window_end=now - timedelta(days=completed_offset_days) + timedelta(hours=4),
                started_at=now - timedelta(days=completed_offset_days + 1),
                completed_at=now - timedelta(days=completed_offset_days),
                failure_code=failure_code,
                actual_hours=actual_hours,
            )

        # Company A: 3 hyd (crusher), 2 elec (conveyor), 1 corrective without
        # classification (still counts for total), 1 preventive (ignored),
        # 1 corrective OUTSIDE the 30-day window (ignored by default).
        _wo(self.company, self.division, self.eq_crusher, self.fc_hyd, 3, 'WO-B-001')
        _wo(self.company, self.division, self.eq_crusher, self.fc_hyd, 4, 'WO-B-002')
        _wo(self.company, self.division, self.eq_crusher, self.fc_hyd, 2, 'WO-B-003')
        _wo(self.company, self.division, self.eq_conveyor, self.fc_elec, 5, 'WO-B-004')
        _wo(self.company, self.division, self.eq_conveyor, self.fc_elec, 6, 'WO-B-005')

        # Unclassified corrective (still counted in total)
        _wo(self.company, self.division, self.eq_crusher, None, 2, 'WO-B-006')

        # Preventive WO — must be ignored
        _wo(
            self.company, self.division, self.eq_crusher, None, 1,
            'WO-B-007', maintenance_type='PM_TIME',
        )

        # Out of window (120 days ago)
        _wo(
            self.company, self.division, self.eq_crusher, self.fc_hyd, 1,
            'WO-B-008', completed_offset_days=120,
        )

        # Company B: one corrective — must be invisible to user of A
        _wo(self.other_company, other_div, self.foreign_eq, self.fc_foreign, 5, 'WO-B-009')

    # 1. Happy path
    def test_superintendent_gets_pareto_breakdown(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(self.URL)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        data = response.data

        # 5 classified + 1 unclassified = 6 in-window corrective
        self.assertEqual(data['total_corrective_wos'], 6)
        self.assertEqual(data['classified_count'], 5)
        self.assertEqual(data['unclassified_count'], 1)

        modes = {m['code']: m for m in data['top_failure_modes']}
        self.assertIn('FM-HYD-01', modes)
        self.assertIn('FM-ELE-01', modes)
        self.assertEqual(modes['FM-HYD-01']['count'], 3)
        self.assertEqual(modes['FM-ELE-01']['count'], 2)
        # MTTR average (3,4,2) = 3.0
        self.assertAlmostEqual(modes['FM-HYD-01']['mttr_hours'], 3.0, places=1)
        # share_pct out of 5 classified: 60 / 40
        self.assertAlmostEqual(modes['FM-HYD-01']['share_pct'], 60.0, places=1)

        eq_map = {e['code']: e for e in data['by_equipment']}
        self.assertIn('CHP-001', eq_map)
        self.assertEqual(eq_map['CHP-001']['wo_count'], 4)  # 3 classified + 1 unclassified
        self.assertEqual(eq_map['CHP-001']['top_mode_code'], 'FM-HYD-01')

        self.assertEqual(data['by_category'].get('MECHANICAL'), 3)
        self.assertEqual(data['by_category'].get('ELECTRICAL'), 2)
        self.assertNotIn('INSTRUMENTATION', data['by_category'])
        self.assertEqual(data['period_days'], 30)

    # 2. Permission denied — unauthenticated
    def test_unauthenticated_request_is_rejected(self):
        response = self.client.get(self.URL)
        self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    # 3. Multi-tenant isolation — company B user never sees A's WOs
    def test_company_isolation(self):
        self.client.force_authenticate(self.other_super)
        response = self.client.get(self.URL)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(data['total_corrective_wos'], 1)
        codes = [m['code'] for m in data['top_failure_modes']]
        self.assertEqual(codes, ['FM-B-01'])
        self.assertNotIn('FM-HYD-01', codes)
        self.assertNotIn('FM-ELE-01', codes)

    # 4. Validation — period out of range
    def test_period_out_of_range_rejected(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(self.URL, {'period': '9999'})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('period', response.data)

    # 5. Empty company — no 500
    def test_company_without_corrective_wos_returns_empty_structure(self):
        empty_company = Company.objects.create(name='Empty', code='EMPT')
        empty_div = Division.objects.create(company=empty_company, name='D', code='D')
        empty_user = User.objects.create_user(
            username='empty_super', password='super-secret-123',
            company=empty_company, division=empty_div,
            role=User.Role.SUPERINTENDENT,
        )
        self.client.force_authenticate(empty_user)
        response = self.client.get(self.URL)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(data['total_corrective_wos'], 0)
        self.assertEqual(data['top_failure_modes'], [])
        self.assertEqual(data['by_equipment'], [])
        self.assertEqual(data['by_category'], {})

    # Extra — division filter from another company is rejected (defense in depth)
    def test_division_filter_from_other_company_rejected(self):
        self.client.force_authenticate(self.superintendent)
        foreign_division = Division.objects.get(company=self.other_company)
        response = self.client.get(self.URL, {'division': str(foreign_division.id)})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('division', response.data)


class WaterUtilitySystemPromptTests(TestCase):
    """Etapa SAN — verifica que el system prompt del asistente IA incluye
    el conocimiento normativo y de equipos sanitarios cuando la company
    está configurada con industry_profile='WATER_UTILITY'."""

    def test_water_utility_prompt_includes_chilean_regulation(self):
        company = Company.objects.create(
            code='AUS-PROMPT-TEST',
            name='Test Sanitaria',
            industry='WATER_SANITATION',
            industry_profile='WATER_UTILITY',
        )
        user = User.objects.create_user(
            username='san-prompt-test',
            password='x' * 12,
            company=company,
            role=User.Role.SUPERINTENDENT,
        )
        from maintenance.ai_service import _build_system_prompt
        prompt = _build_system_prompt(user)
        self.assertIn('NCh 409', prompt)
        self.assertIn('PTAP', prompt)
        self.assertIn('PTAR', prompt)
        self.assertIn('SISS', prompt)
        self.assertIn('DS N°90', prompt)
        self.assertIn('cavitación', prompt.lower())

    def test_mining_crushing_prompt_unchanged(self):
        """Sanity: no rompimos la rama existente de minería."""
        company = Company.objects.create(
            code='MIN-PROMPT-TEST',
            name='Test Minera',
            industry='MINING',
            industry_profile='MINING_CRUSHING',
        )
        user = User.objects.create_user(
            username='min-prompt-test',
            password='x' * 12,
            company=company,
            role=User.Role.SUPERINTENDENT,
        )
        from maintenance.ai_service import _build_system_prompt
        prompt = _build_system_prompt(user)
        self.assertIn('chancado', prompt.lower())
        self.assertIn('Metso', prompt)
        self.assertIn('ISO 10816-3', prompt)
        # No debe tener contenido sanitaria mezclado
        self.assertNotIn('NCh 409', prompt)
        self.assertNotIn('PTAP', prompt)

    def test_facility_management_prompt_includes_vocab_and_norms(self):
        """1.C.5 — la rama FACILITY_MANAGEMENT incluye chillers, ascensores,
        normativas NFPA/DGAC/ASHRAE, y NO mezcla contenido de minería ni
        sanitaria."""
        company = Company.objects.create(
            code='FAC-PROMPT-TEST',
            name='Test Aeropuerto',
            industry='OTHER',
            industry_profile='FACILITY_MANAGEMENT',
        )
        user = User.objects.create_user(
            username='fac-prompt-test',
            password='x' * 12,
            company=company,
            role=User.Role.SUPERINTENDENT,
        )
        from maintenance.ai_service import _build_system_prompt
        prompt = _build_system_prompt(user)
        # Vocabulario de equipos típicos de facility management.
        self.assertIn('chiller', prompt.lower())
        self.assertIn('AHU', prompt)
        self.assertIn('ascensor', prompt.lower())
        self.assertIn('BMS', prompt)
        # Normativas relevantes.
        self.assertIn('NFPA', prompt)
        self.assertIn('DGAC', prompt)
        self.assertIn('ASHRAE', prompt)
        self.assertIn('NCh Eléctrica 4', prompt)
        # No debe contaminarse con sanitaria ni minería.
        self.assertNotIn('PTAP', prompt)
        self.assertNotIn('Metso', prompt)
        self.assertNotIn('chancador', prompt.lower())


# ---------------------------------------------------------------------------
# Etapa PLAN — Sub-A1: modelos PlanningProposal/AutomationToken/AutomationWebhook
# ---------------------------------------------------------------------------

class PlanningProposalModelTests(TestCase):
    """Defaults, choices and audit wiring for the PlanningProposal model."""

    def setUp(self):
        self.company = Company.objects.create(name='AcmeCo', code='ACME')
        self.division = Division.objects.create(company=self.company, name='Coyhaique', code='COY')
        self.area = Area.objects.create(division=self.division, name='Cap', code='CAP')
        self.user = User.objects.create_user(
            username='supervisor.coy', password='x' * 12,
            company=self.company, division=self.division, role=User.Role.SUPERVISOR,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba 1', code='B-001', brand='X', model='Y',
        )
        now = timezone.now()
        self.work_order = WorkOrder.objects.create(
            number='WO-PROP-001',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            maintenance_type='CM_PLANNED',
            title='Test WO',
            description='Test description',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(hours=4),
        )

    def _make_proposal(self, **overrides):
        from .models import PlanningProposal
        defaults = dict(
            company=self.company,
            work_order=self.work_order,
            source=PlanningProposal.Source.USER,
            created_by=self.user,
        )
        defaults.update(overrides)
        return PlanningProposal.objects.create(**defaults)

    def test_default_status_is_pending(self):
        from .models import PlanningProposal
        proposal = self._make_proposal()
        self.assertEqual(proposal.status, PlanningProposal.Status.PENDING)

    def test_default_expires_at_is_24h_in_future(self):
        proposal = self._make_proposal()
        delta = proposal.expires_at - timezone.now()
        self.assertGreater(delta, timedelta(hours=23, minutes=59))
        self.assertLess(delta, timedelta(hours=24, minutes=1))

    def test_source_choices_validated(self):
        from .models import PlanningProposal
        for src in (PlanningProposal.Source.USER,
                    PlanningProposal.Source.AI_ASSISTANT,
                    PlanningProposal.Source.AUTOMATION):
            proposal = self._make_proposal(source=src)
            proposal.full_clean(exclude=['proposed_assigned_crew'])

    def test_create_emits_audit_log_entry(self):
        """PlanningProposal IS audited (rare/semantic, not high-frequency)."""
        proposal = self._make_proposal()
        count = AuditLog.objects.filter(
            entity_type='PlanningProposal',
            entity_id=str(proposal.pk),
            action='CREATE',
        ).count()
        self.assertEqual(count, 1)

    def test_proposed_assigned_crew_is_m2m_to_user(self):
        """Aligned with WorkOrder.assigned_crew (M2M to User), not Shift."""
        proposal = self._make_proposal()
        other = User.objects.create_user(
            username='tech.coy', password='x' * 12,
            company=self.company, division=self.division, role=User.Role.TECHNICIAN,
        )
        proposal.proposed_assigned_crew.add(other)
        self.assertEqual(proposal.proposed_assigned_crew.count(), 1)
        self.assertEqual(proposal.proposed_assigned_crew.first(), other)


class AutomationTokenAndWebhookModelTests(TestCase):
    """Smoke for AutomationToken/AutomationWebhook — only model + audit in Sub-A."""

    def setUp(self):
        self.company = Company.objects.create(name='AcmeCo', code='ACME')

    def test_automation_token_auto_generates_unique_value(self):
        from .models import AutomationToken
        t1 = AutomationToken.objects.create(company=self.company, name='n8n-prod')
        t2 = AutomationToken.objects.create(company=self.company, name='n8n-stg')
        self.assertTrue(t1.token)
        self.assertTrue(t2.token)
        self.assertNotEqual(t1.token, t2.token)
        self.assertTrue(t1.is_active)

    def test_automation_token_create_emits_audit_log(self):
        from .models import AutomationToken
        AutomationToken.objects.create(company=self.company, name='audited')
        count = AuditLog.objects.filter(
            entity_type='AutomationToken', action='CREATE',
        ).count()
        self.assertEqual(count, 1)

    def test_automation_webhook_create_emits_audit_log(self):
        from .models import AutomationWebhook
        AutomationWebhook.objects.create(
            company=self.company,
            name='SCADA -> n8n',
            url='https://example.com/hook',
            secret='shh',
            events=['work_order.created.emergency'],
        )
        count = AuditLog.objects.filter(
            entity_type='AutomationWebhook', action='CREATE',
        ).count()
        self.assertEqual(count, 1)


# ---------------------------------------------------------------------------
# Etapa PLAN — Sub-A2: read endpoints (calendar, availability, assignable-tasks)
# ---------------------------------------------------------------------------

class PlanningReadEndpointsTests(APITestCase):
    """Smoke + 5-scenarios-each for the three read endpoints + ranking checks."""

    def setUp(self):
        # Two companies (cross-tenant isolation tests)
        self.company_a = Company.objects.create(name='Aguas del Valle Demo', code='APA')
        self.company_b = Company.objects.create(name='OtherCo', code='OTHER')
        self.div_coy = Division.objects.create(company=self.company_a, name='Coyhaique', code='COY')
        self.div_cch = Division.objects.create(company=self.company_a, name='Cochrane', code='CCH')
        self.div_b = Division.objects.create(company=self.company_b, name='OtherDiv', code='OD')

        self.area_coy = Area.objects.create(division=self.div_coy, name='Cap', code='CAP')
        self.area_cch = Area.objects.create(division=self.div_cch, name='Cap2', code='CAP2')
        self.area_b = Area.objects.create(division=self.div_b, name='Cap3', code='CAP3')

        self.eq_coy = Equipment.objects.create(area=self.area_coy, name='Bomba COY', code='BC-001', brand='X', model='Y')
        self.eq_cch = Equipment.objects.create(area=self.area_cch, name='Bomba CCH', code='BC-002', brand='X', model='Y')
        self.eq_b = Equipment.objects.create(area=self.area_b, name='Bomba B', code='BB-001', brand='X', model='Y')

        # Users
        def mk(username, *, company, division, role, first_name=''):
            return User.objects.create_user(
                username=username, password='x' * 12,
                company=company, division=division, role=role,
                first_name=first_name, is_field_worker=(role == User.Role.TECHNICIAN),
            )

        self.super_a = mk('super.a', company=self.company_a, division=self.div_coy,
                          role=User.Role.SUPERINTENDENT)
        self.supervisor_coy = mk('supervisor.coy', company=self.company_a, division=self.div_coy,
                                  role=User.Role.SUPERVISOR)
        self.tech_coy = mk('juan.coy', company=self.company_a, division=self.div_coy,
                            role=User.Role.TECHNICIAN, first_name='Juan')
        self.tech_coy_busy = mk('pedro.coy', company=self.company_a, division=self.div_coy,
                                  role=User.Role.TECHNICIAN, first_name='Pedro')
        self.tech_cch = mk('maria.cch', company=self.company_a, division=self.div_cch,
                            role=User.Role.TECHNICIAN, first_name='Maria')
        self.viewer = mk('viewer.a', company=self.company_a, division=self.div_coy,
                          role=User.Role.VIEWER)
        self.tech_b = mk('tech.b', company=self.company_b, division=self.div_b,
                          role=User.Role.TECHNICIAN, first_name='Other')

    def _mk_wo(self, *, company, division, equipment, number, start, end, ideal=None,
               status='PLANNED', priority='MEDIUM', assigned_to=None, mtype='CM_PLANNED'):
        wo = WorkOrder.objects.create(
            number=number,
            company=company,
            division=division,
            equipment=equipment,
            maintenance_type=mtype,
            priority=priority,
            status=status,
            title=f'Test {number}',
            description='x',
            window_start=start,
            window_end=end,
            window_ideal=ideal or start,
            assigned_to=assigned_to,
        )
        return wo

    # --- /planning/calendar/ ---------------------------------------------

    def test_calendar_happy_default_week(self):
        self.client.force_authenticate(self.supervisor_coy)
        # WO this week, assigned to tech_coy
        now = timezone.now()
        monday = (now - timedelta(days=now.weekday())).replace(hour=10, minute=0, second=0, microsecond=0)
        self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                    number='WO-CAL-1', start=monday, end=monday + timedelta(hours=4),
                    assigned_to=self.tech_coy)
        resp = self.client.get('/api/v1/planning/calendar/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(body['dimension'], 'people')
        self.assertEqual(len(body['rows'][0]['daily_load']), 7)
        # Find tech_coy row
        tech_row = next(r for r in body['rows'] if r['id'] == str(self.tech_coy.id))
        self.assertEqual(len(tech_row['tasks']), 1)
        self.assertEqual(tech_row['tasks'][0]['number'], 'WO-CAL-1')

    def test_calendar_permission_denied_unauth(self):
        resp = self.client.get('/api/v1/planning/calendar/')
        self.assertEqual(resp.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_calendar_isolated_per_tenant(self):
        """Tenant B's WOs and users never appear when authenticated as A."""
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        monday = (now - timedelta(days=now.weekday())).replace(hour=10, minute=0, second=0, microsecond=0)
        self._mk_wo(company=self.company_b, division=self.div_b, equipment=self.eq_b,
                    number='WO-OTHER', start=monday, end=monday + timedelta(hours=2),
                    assigned_to=self.tech_b)
        resp = self.client.get('/api/v1/planning/calendar/')
        body = resp.json()
        ids = {r['id'] for r in body['rows']}
        self.assertNotIn(str(self.tech_b.id), ids)
        # No row from company B should carry the WO
        all_task_numbers = [t['number'] for r in body['rows'] for t in r['tasks']]
        self.assertNotIn('WO-OTHER', all_task_numbers)
        self.assertNotIn('WO-OTHER', [t['number'] for t in body['unassigned_tasks']])

    def test_calendar_invalid_dimension_400(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/calendar/?dimension=garbage')
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_calendar_unassigned_bucket_works(self):
        """A WO with neither assigned_to nor assigned_crew shows in unassigned_tasks."""
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        monday = (now - timedelta(days=now.weekday())).replace(hour=10, minute=0, second=0, microsecond=0)
        self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                    number='WO-NOASSIGN', start=monday, end=monday + timedelta(hours=2))
        resp = self.client.get('/api/v1/planning/calendar/')
        unassigned = resp.json()['unassigned_tasks']
        self.assertTrue(any(t['number'] == 'WO-NOASSIGN' for t in unassigned))

    def test_calendar_crew_dimension_propagation(self):
        """WOs whose assigned_crew M2M includes a shift's active crew member appear in that shift's row."""
        self.client.force_authenticate(self.supervisor_coy)
        shift = Shift.objects.create(division=self.div_coy, name='COY-A',
                                     start_time='06:00', end_time='18:00',
                                     days_on=7, days_off=7)
        from accounts.models import CrewAssignment
        CrewAssignment.objects.create(
            user=self.tech_coy, shift=shift, supervisor=self.supervisor_coy,
            start_date=timezone.localdate(),
        )
        now = timezone.now()
        monday = (now - timedelta(days=now.weekday())).replace(hour=10, minute=0, second=0, microsecond=0)
        wo = self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                         number='WO-CREW-1', start=monday, end=monday + timedelta(hours=4))
        wo.assigned_crew.add(self.tech_coy)
        resp = self.client.get('/api/v1/planning/calendar/?dimension=crews')
        body = resp.json()
        self.assertEqual(body['dimension'], 'crews')
        shift_row = next(r for r in body['rows'] if r['id'] == str(shift.id))
        self.assertEqual([t['number'] for t in shift_row['tasks']], ['WO-CREW-1'])

    # --- /planning/availability/ -----------------------------------------

    def test_availability_happy(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/availability/?duration_hours=2')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        body = resp.json()
        self.assertIn('candidates', body)
        self.assertIn('total_evaluated', body)
        # All candidates are TECHNICIAN/SUPERVISOR of tenant A
        for c in body['candidates']:
            self.assertIn(c['role'], ('TECHNICIAN', 'SUPERVISOR'))

    def test_availability_permission_denied_for_technician(self):
        self.client.force_authenticate(self.tech_coy)
        resp = self.client.get('/api/v1/planning/availability/?duration_hours=2')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_availability_permission_denied_for_viewer(self):
        self.client.force_authenticate(self.viewer)
        resp = self.client.get('/api/v1/planning/availability/?duration_hours=2')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_availability_isolated_per_tenant(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/availability/?duration_hours=2&limit=50')
        ids = {c['user_id'] for c in resp.json()['candidates']}
        self.assertNotIn(str(self.tech_b.id), ids)

    def test_availability_invalid_duration_400(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/availability/?duration_hours=999')
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_availability_same_division_outranks_other_division_with_equal_load(self):
        """All else equal, same-division candidate ranks higher (factor 0.2)."""
        self.client.force_authenticate(self.supervisor_coy)
        # No WOs anywhere → both have load 0%, both free 100%. Same-div COY wins.
        resp = self.client.get(
            f'/api/v1/planning/availability/?division={self.div_coy.id}&duration_hours=2&limit=20'
        )
        candidates = resp.json()['candidates']
        coy_ids = {str(self.tech_coy.id), str(self.tech_coy_busy.id), str(self.supervisor_coy.id)}
        cch_ids = {str(self.tech_cch.id)}
        # Top of the list: same_division=true
        top_same_div = candidates[0]['same_division']
        self.assertTrue(top_same_div)
        # All COY candidates appear above tech_cch
        positions = {c['user_id']: i for i, c in enumerate(candidates)}
        if str(self.tech_cch.id) in positions:
            for cid in coy_ids:
                if cid in positions:
                    self.assertLess(positions[cid], positions[str(self.tech_cch.id)])

    def test_availability_low_load_outranks_high_load_same_division(self):
        """Within the same division, the busier user ranks lower."""
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        # Pedro saturado HOY (8h IN_PROGRESS)
        day_start = now.replace(hour=6, minute=0, second=0, microsecond=0)
        self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                    number='WO-BUSY', start=day_start, end=day_start + timedelta(hours=10),
                    status='SCHEDULED', assigned_to=self.tech_coy_busy)
        resp = self.client.get(
            f'/api/v1/planning/availability/?division={self.div_coy.id}&duration_hours=2&limit=20'
        )
        candidates = resp.json()['candidates']
        positions = {c['user_id']: i for i, c in enumerate(candidates)}
        free_pos = positions.get(str(self.tech_coy.id))
        busy_pos = positions.get(str(self.tech_coy_busy.id))
        self.assertIsNotNone(free_pos)
        self.assertIsNotNone(busy_pos)
        self.assertLess(free_pos, busy_pos)

    # --- /planning/assignable-tasks/ -------------------------------------

    def test_assignable_tasks_happy(self):
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                    number='WO-FREE-1', start=now, end=now + timedelta(hours=2),
                    priority='HIGH', status='REQUESTED')
        self._mk_wo(company=self.company_a, division=self.div_cch, equipment=self.eq_cch,
                    number='WO-FREE-2', start=now, end=now + timedelta(hours=2),
                    priority='LOW', status='PLANNED')
        resp = self.client.get('/api/v1/planning/assignable-tasks/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        numbers = [t['number'] for t in resp.json()['tasks']]
        self.assertIn('WO-FREE-1', numbers)
        self.assertIn('WO-FREE-2', numbers)
        # HIGH ranks before LOW
        self.assertLess(numbers.index('WO-FREE-1'), numbers.index('WO-FREE-2'))

    def test_assignable_tasks_permission_denied_for_technician(self):
        self.client.force_authenticate(self.tech_coy)
        resp = self.client.get('/api/v1/planning/assignable-tasks/')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_assignable_tasks_isolated_per_tenant(self):
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        self._mk_wo(company=self.company_b, division=self.div_b, equipment=self.eq_b,
                    number='WO-OTHER-FREE', start=now, end=now + timedelta(hours=2))
        resp = self.client.get('/api/v1/planning/assignable-tasks/')
        numbers = [t['number'] for t in resp.json()['tasks']]
        self.assertNotIn('WO-OTHER-FREE', numbers)

    def test_assignable_tasks_invalid_uuid_400(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/assignable-tasks/?division=not-a-uuid')
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_assignable_tasks_for_user_prefers_same_division(self):
        self.client.force_authenticate(self.supervisor_coy)
        now = timezone.now()
        self._mk_wo(company=self.company_a, division=self.div_cch, equipment=self.eq_cch,
                    number='WO-CCH', start=now, end=now + timedelta(hours=2), priority='HIGH')
        self._mk_wo(company=self.company_a, division=self.div_coy, equipment=self.eq_coy,
                    number='WO-COY', start=now, end=now + timedelta(hours=2), priority='HIGH')
        # tech_coy is in div_coy → WO-COY should rank first
        resp = self.client.get(f'/api/v1/planning/assignable-tasks/?for_user={self.tech_coy.id}')
        numbers = [t['number'] for t in resp.json()['tasks']]
        self.assertLess(numbers.index('WO-COY'), numbers.index('WO-CCH'))


# ---------------------------------------------------------------------------
# Etapa PLAN — Sub-A3: PATCH /planning/work-orders/<id>/schedule/
# ---------------------------------------------------------------------------

class PlanningScheduleEndpointTests(APITestCase):
    """Schedule mutation: 5 mínimos + supervisor scope + If-Match + notifications."""

    def setUp(self):
        from notifications.models import Notification
        self._Notification = Notification

        self.company_a = Company.objects.create(name='Aguas del Valle Demo', code='APA')
        self.company_b = Company.objects.create(name='OtherCo', code='OTHER')
        self.div_coy = Division.objects.create(company=self.company_a, name='Coyhaique', code='COY')
        self.div_cch = Division.objects.create(company=self.company_a, name='Cochrane', code='CCH')
        self.div_b = Division.objects.create(company=self.company_b, name='OtherDiv', code='OD')
        self.area_coy = Area.objects.create(division=self.div_coy, name='Cap', code='CAP')
        self.area_cch = Area.objects.create(division=self.div_cch, name='Cap2', code='CAP2')
        self.area_b = Area.objects.create(division=self.div_b, name='Cap3', code='CAP3')
        self.eq_coy = Equipment.objects.create(area=self.area_coy, name='Bomba COY', code='BC-001', brand='X', model='Y')
        self.eq_cch = Equipment.objects.create(area=self.area_cch, name='Bomba CCH', code='BC-002', brand='X', model='Y')
        self.eq_b = Equipment.objects.create(area=self.area_b, name='Bomba B', code='BB-001', brand='X', model='Y')

        def mk(username, *, company, division, role):
            return User.objects.create_user(
                username=username, password='x' * 12,
                company=company, division=division, role=role,
            )

        self.planner = mk('planner.a', company=self.company_a, division=self.div_coy,
                          role=User.Role.PLANNER)
        self.super_a = mk('super.a', company=self.company_a, division=self.div_coy,
                          role=User.Role.SUPERINTENDENT)
        self.supervisor_coy = mk('supervisor.coy', company=self.company_a, division=self.div_coy,
                                  role=User.Role.SUPERVISOR)
        self.tech_coy = mk('tech.coy', company=self.company_a, division=self.div_coy,
                            role=User.Role.TECHNICIAN)
        self.tech_coy2 = mk('tech.coy2', company=self.company_a, division=self.div_coy,
                              role=User.Role.TECHNICIAN)
        self.tech_cch = mk('tech.cch', company=self.company_a, division=self.div_cch,
                            role=User.Role.TECHNICIAN)
        self.tech_b = mk('tech.b', company=self.company_b, division=self.div_b,
                          role=User.Role.TECHNICIAN)
        self.viewer = mk('viewer.a', company=self.company_a, division=self.div_coy,
                          role=User.Role.VIEWER)

        now = timezone.now()
        self.wo_coy = WorkOrder.objects.create(
            number='WO-A3-1', company=self.company_a, division=self.div_coy,
            equipment=self.eq_coy, maintenance_type='CM_PLANNED', priority='MEDIUM',
            status='SCHEDULED', title='COY WO', description='x',
            window_start=now, window_end=now + timedelta(hours=2), window_ideal=now,
            assigned_to=self.tech_coy,
        )
        self.wo_cch = WorkOrder.objects.create(
            number='WO-A3-2', company=self.company_a, division=self.div_cch,
            equipment=self.eq_cch, maintenance_type='CM_PLANNED', priority='MEDIUM',
            status='SCHEDULED', title='CCH WO', description='x',
            window_start=now, window_end=now + timedelta(hours=2), window_ideal=now,
            assigned_to=self.tech_cch,
        )

    def _patch(self, wo, body, etag=None, user=None):
        client = self.client
        if user:
            client.force_authenticate(user)
        headers = {}
        if etag is None:
            headers['HTTP_IF_MATCH'] = wo.updated_at.isoformat()
        elif etag is not False:
            headers['HTTP_IF_MATCH'] = etag
        return client.patch(
            f'/api/v1/planning/work-orders/{wo.id}/schedule/',
            data=body, format='json', **headers,
        )

    # --- 5 mínimos (happy / permiso / aislamiento / validación / audit) -

    def test_happy_path_supervisor_same_division(self):
        new_assignee = self.tech_coy2
        new_start = self.wo_coy.window_start + timedelta(hours=1)
        new_end = new_start + timedelta(hours=3)
        resp = self._patch(self.wo_coy, {
            'window_start': new_start.isoformat(),
            'window_end': new_end.isoformat(),
            'assigned_to': str(new_assignee.id),
            'reason': 'Pedro libre',
        }, user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(body['assigned_to_id'], str(new_assignee.id))
        self.assertEqual(body['notifications_sent'], 2)  # WO_ASSIGNED + WO_RESCHEDULED

    def test_permission_denied_for_technician(self):
        resp = self._patch(self.wo_coy, {'reason': 'x'}, user=self.tech_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_isolated_per_tenant_404(self):
        """A WO from company B is not visible to actors of company A."""
        now = timezone.now()
        wo_b = WorkOrder.objects.create(
            number='WO-OTHER', company=self.company_b, division=self.div_b,
            equipment=self.eq_b, maintenance_type='CM_PLANNED', priority='MEDIUM',
            status='SCHEDULED', title='B', description='x',
            window_start=now, window_end=now + timedelta(hours=2), window_ideal=now,
        )
        resp = self._patch(wo_b, {'reason': 'x'}, user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_validation_error_window_end_before_start(self):
        new_start = self.wo_coy.window_start + timedelta(hours=2)
        bad_end = new_start - timedelta(hours=1)
        resp = self._patch(self.wo_coy, {
            'window_start': new_start.isoformat(),
            'window_end': bad_end.isoformat(),
        }, user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_audit_log_entry_emitted(self):
        before = AuditLog.objects.filter(entity_type='WorkOrder', action='UPDATE').count()
        self._patch(self.wo_coy, {
            'window_end': (self.wo_coy.window_end + timedelta(hours=1)).isoformat(),
            'reason': 'extender 1h',
        }, user=self.supervisor_coy)
        after = AuditLog.objects.filter(entity_type='WorkOrder', action='UPDATE').count()
        self.assertGreater(after, before)

    # --- Supervisor scope-defense -----------------------------------------

    def test_supervisor_cross_division_403(self):
        resp = self._patch(self.wo_cch, {'reason': 'x'}, user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_supervisor_assignment_to_other_division_400(self):
        resp = self._patch(self.wo_coy, {
            'assigned_to': str(self.tech_cch.id),
            'reason': 'x',
        }, user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_planner_cross_division_allowed(self):
        """PLANNER doesn't have division restrictions inside its company."""
        resp = self._patch(self.wo_cch, {
            'assigned_to': str(self.tech_cch.id),
            'reason': 'planner moves CCH',
        }, user=self.planner)
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)

    # --- If-Match concurrency --------------------------------------------

    def test_missing_if_match_header_428(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.patch(
            f'/api/v1/planning/work-orders/{self.wo_coy.id}/schedule/',
            data={'reason': 'x'}, format='json',
        )
        self.assertEqual(resp.status_code, http_status.HTTP_428_PRECONDITION_REQUIRED)

    def test_stale_if_match_returns_412(self):
        stale = (self.wo_coy.updated_at - timedelta(minutes=5)).isoformat()
        resp = self._patch(self.wo_coy, {'reason': 'x'}, etag=stale,
                           user=self.supervisor_coy)
        self.assertEqual(resp.status_code, http_status.HTTP_412_PRECONDITION_FAILED)
        body = resp.json()
        self.assertIn('current_updated_at', body)

    # --- Notification emission --------------------------------------------

    def test_notification_created_on_assignee_change(self):
        before = self._Notification.objects.count()
        self._patch(self.wo_coy, {
            'assigned_to': str(self.tech_coy2.id),
            'reason': 'rotacion',
        }, user=self.supervisor_coy)
        after = self._Notification.objects.count()
        self.assertEqual(after - before, 2)
        # New assignee got WO_ASSIGNED, previous got WO_RESCHEDULED.
        kinds = set(self._Notification.objects.filter(
            related_work_order=self.wo_coy).values_list('kind', flat=True))
        self.assertIn('WO_ASSIGNED', kinds)
        self.assertIn('WO_RESCHEDULED', kinds)

    def test_no_notifications_when_only_window_unchanged(self):
        """No-op PATCH should not spawn notifications."""
        before = self._Notification.objects.count()
        self._patch(self.wo_coy, {'reason': 'no change'}, user=self.supervisor_coy)
        self.assertEqual(self._Notification.objects.count(), before)


# ---------------------------------------------------------------------------
# Etapa PLAN — Sub-A4: proposals + notifications + cron expirar
# ---------------------------------------------------------------------------

class PlanningProposalsEndpointTests(APITestCase):
    """proposals/ + apply/ + reject/ + routing + race condition + expiración."""

    def setUp(self):
        from notifications.models import Notification
        self._Notification = Notification

        self.company_a = Company.objects.create(name='Aguas del Valle Demo', code='APA')
        self.company_b = Company.objects.create(name='OtherCo', code='OTHER')
        self.div_coy = Division.objects.create(company=self.company_a, name='Coyhaique', code='COY')
        self.div_cch = Division.objects.create(company=self.company_a, name='Cochrane', code='CCH')
        self.area_coy = Area.objects.create(division=self.div_coy, name='Cap', code='CAP')
        self.area_cch = Area.objects.create(division=self.div_cch, name='Cap2', code='CAP2')
        self.eq_coy = Equipment.objects.create(area=self.area_coy, name='Bomba COY', code='BC-001', brand='X', model='Y')
        self.eq_cch = Equipment.objects.create(area=self.area_cch, name='Bomba CCH', code='BC-002', brand='X', model='Y')

        def mk(username, *, company, division, role):
            return User.objects.create_user(
                username=username, password='x' * 12,
                company=company, division=division, role=role,
            )

        self.planner = mk('planner.a', company=self.company_a, division=self.div_coy, role=User.Role.PLANNER)
        self.super_a = mk('super.a', company=self.company_a, division=self.div_coy, role=User.Role.SUPERINTENDENT)
        self.supervisor_coy = mk('sup.coy', company=self.company_a, division=self.div_coy, role=User.Role.SUPERVISOR)
        self.supervisor_cch = mk('sup.cch', company=self.company_a, division=self.div_cch, role=User.Role.SUPERVISOR)
        self.tech_coy = mk('tech.coy', company=self.company_a, division=self.div_coy, role=User.Role.TECHNICIAN)
        self.tech_cch = mk('tech.cch', company=self.company_a, division=self.div_cch, role=User.Role.TECHNICIAN)

        now = timezone.now()
        self.wo_coy = WorkOrder.objects.create(
            number='WO-PROP-COY', company=self.company_a, division=self.div_coy,
            equipment=self.eq_coy, maintenance_type='CM_PLANNED', priority='MEDIUM',
            status='SCHEDULED', title='COY WO', description='x',
            window_start=now, window_end=now + timedelta(hours=2), window_ideal=now,
            assigned_to=self.tech_coy,
        )
        self.wo_cch = WorkOrder.objects.create(
            number='WO-PROP-CCH', company=self.company_a, division=self.div_cch,
            equipment=self.eq_cch, maintenance_type='CM_PLANNED', priority='MEDIUM',
            status='SCHEDULED', title='CCH WO', description='x',
            window_start=now, window_end=now + timedelta(hours=2), window_ideal=now,
            assigned_to=self.tech_cch,
        )

    def _make_proposal(self, **overrides):
        from .models import PlanningProposal
        defaults = dict(
            company=self.company_a, work_order=self.wo_coy,
            source=PlanningProposal.Source.AI_ASSISTANT,
            status=PlanningProposal.Status.PENDING,
            proposed_assigned_to=self.tech_coy,
            rationale='AI suggested',
        )
        defaults.update(overrides)
        return PlanningProposal.objects.create(**defaults)

    # --- 5 mínimos sobre /planning/proposals/ ----------------------------

    def test_create_happy(self):
        self.client.force_authenticate(self.supervisor_coy)
        new_start = self.wo_coy.window_start + timedelta(hours=2)
        resp = self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_coy.id),
            'source': 'USER',
            'proposed_window_start': new_start.isoformat(),
            'proposed_window_end': (new_start + timedelta(hours=3)).isoformat(),
            'rationale': 'cambio menor',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_201_CREATED)
        body = resp.json()
        self.assertEqual(body['status'], 'PENDING')

    def test_create_permission_denied_for_technician(self):
        self.client.force_authenticate(self.tech_coy)
        resp = self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_coy.id),
            'proposed_cancellation': True,
            'rationale': 'no debería poder',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_list_isolated_per_tenant(self):
        # Try to leak: create a proposal in company B and verify tenant A doesn't see it
        company_c = Company.objects.create(name='X', code='X')
        div_c = Division.objects.create(company=company_c, name='c', code='c')
        area_c = Area.objects.create(division=div_c, name='c', code='c')
        eq_c = Equipment.objects.create(area=area_c, name='c', code='c-1', brand='x', model='y')
        now = timezone.now()
        wo_c = WorkOrder.objects.create(
            number='WO-X', company=company_c, division=div_c, equipment=eq_c,
            maintenance_type='CM_PLANNED', priority='MEDIUM', status='SCHEDULED',
            title='X', description='x', window_start=now,
            window_end=now + timedelta(hours=1), window_ideal=now,
        )
        from .models import PlanningProposal
        PlanningProposal.objects.create(
            company=company_c, work_order=wo_c, source='USER',
            proposed_cancellation=True,
        )
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.get('/api/v1/planning/proposals/')
        ids_for_other = [p for p in resp.json()['results'] if p['work_order']['number'] == 'WO-X']
        self.assertEqual(ids_for_other, [])

    def test_create_validation_no_proposed_changes(self):
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_coy.id),
            'rationale': 'sin cambios',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_create_emits_audit_log(self):
        before = AuditLog.objects.filter(entity_type='PlanningProposal', action='CREATE').count()
        self.client.force_authenticate(self.supervisor_coy)
        self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_coy.id),
            'proposed_cancellation': True,
            'rationale': 'x',
        }, format='json')
        after = AuditLog.objects.filter(entity_type='PlanningProposal', action='CREATE').count()
        self.assertEqual(after - before, 1)

    # --- Lifecycle apply/reject ------------------------------------------

    def test_apply_pending_to_approved_applies_changes(self):
        new_start = self.wo_coy.window_start + timedelta(hours=4)
        proposal = self._make_proposal(
            proposed_window_start=new_start,
            proposed_window_end=new_start + timedelta(hours=2),
            proposed_assigned_to=self.tech_coy,
            created_by=self.planner,
        )
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/apply/', {
            'decision_notes': 'aprobada',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(body['status'], 'APPROVED')
        self.wo_coy.refresh_from_db()
        self.assertEqual(self.wo_coy.window_start, new_start)

    def test_reject_pending_to_rejected(self):
        proposal = self._make_proposal()
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/reject/', {
            'decision_notes': 'no procede',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        self.assertEqual(resp.json()['status'], 'REJECTED')

    def test_apply_supervisor_cross_division_forbidden(self):
        # Proposal sobre wo_cch (otra division), supervisor.coy intenta aplicar
        proposal = self._make_proposal(work_order=self.wo_cch,
                                       proposed_assigned_to=self.tech_cch)
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)
        # Message uses the plural form "divisiones" since a supervisor may now
        # be authorized in more than one (primary + additional memberships).
        self.assertIn('divisi', resp.json()['detail'].lower())

    def test_apply_supervisor_with_additional_division_succeeds(self):
        """Sub-A.5: supervisor with active membership in the WO division can apply."""
        from accounts.models import UserDivisionMembership

        # supervisor.coy gets an additional membership for the Cochrane division.
        UserDivisionMembership.objects.create(
            user=self.supervisor_coy,
            division=self.wo_cch.division,
            granted_by=self.planner,
        )
        proposal = self._make_proposal(
            work_order=self.wo_cch,
            proposed_assigned_to=self.tech_cch,
        )
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(
            f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
            format='json',
        )
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK, resp.json())
        self.assertEqual(resp.json()['status'], 'APPROVED')

    @freeze_time('2026-05-04T12:00:00Z')
    def test_apply_supervisor_expired_additional_membership_forbidden(self):
        """Sub-A.5: an expired membership does NOT grant cross-division access."""
        from datetime import date, timedelta
        from accounts.models import UserDivisionMembership

        UserDivisionMembership.objects.create(
            user=self.supervisor_coy,
            division=self.wo_cch.division,
            valid_until=date.today() - timedelta(days=1),  # expired yesterday
        )
        proposal = self._make_proposal(
            work_order=self.wo_cch,
            proposed_assigned_to=self.tech_cch,
        )
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(
            f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
            format='json',
        )
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_apply_supervisor_proposed_assignment_cross_division_forbidden(self):
        # Same work_order division but proposed_assigned_to is from another division
        proposal = self._make_proposal(work_order=self.wo_coy,
                                       proposed_assigned_to=self.tech_cch)
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_reject_supervisor_cross_division_forbidden(self):
        proposal = self._make_proposal(work_order=self.wo_cch,
                                       proposed_assigned_to=self.tech_cch)
        self.client.force_authenticate(self.supervisor_coy)
        resp = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/reject/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_race_condition_apply_returns_409(self):
        proposal = self._make_proposal()
        # First apply succeeds
        self.client.force_authenticate(self.planner)
        first = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
                                 format='json')
        self.assertEqual(first.status_code, http_status.HTTP_200_OK)
        # Second apply (now status=APPROVED) → 409
        second = self.client.post(f'/api/v1/planning/proposals/{proposal.id}/apply/', {},
                                  format='json')
        self.assertEqual(second.status_code, http_status.HTTP_409_CONFLICT)

    # --- Routing notify_proposal_pending ---------------------------------

    def test_routing_same_division_notifies_supervisor_and_planner(self):
        before = self._Notification.objects.filter(kind='PROPOSAL_PENDING').count()
        self.client.force_authenticate(self.planner)
        # Created by planner → both supervisor.coy and (any other planner+) get notified
        resp = self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_coy.id),
            'source': 'AI_ASSISTANT',
            'proposed_assigned_to': str(self.tech_coy.id),
            'rationale': 'AI rec',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_201_CREATED)
        rows = self._Notification.objects.filter(kind='PROPOSAL_PENDING')
        recipient_ids = set(rows.values_list('recipient_id', flat=True))
        self.assertIn(self.supervisor_coy.id, recipient_ids)
        self.assertIn(self.super_a.id, recipient_ids)
        # Cross-division supervisor NOT notified
        self.assertNotIn(self.supervisor_cch.id, recipient_ids)

    def test_routing_cross_division_notifies_only_planner(self):
        # Cross-division proposal: WO on CCH, proposed_assigned_to from COY
        self.client.force_authenticate(self.planner)
        resp = self.client.post('/api/v1/planning/proposals/', {
            'work_order': str(self.wo_cch.id),
            'source': 'AI_ASSISTANT',
            'proposed_assigned_to': str(self.tech_coy.id),
            'rationale': 'cross-div move',
        }, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_201_CREATED)
        rows = self._Notification.objects.filter(kind='PROPOSAL_PENDING',
                                                 related_proposal_id=resp.json()['id'])
        recipient_ids = set(rows.values_list('recipient_id', flat=True))
        # No supervisors in either division
        self.assertNotIn(self.supervisor_coy.id, recipient_ids)
        self.assertNotIn(self.supervisor_cch.id, recipient_ids)
        # Planners and superintendents do get notified
        self.assertIn(self.super_a.id, recipient_ids)

    # --- Cron expiración ------------------------------------------------

    def test_expire_pending_proposals_cron(self):
        from .tasks import expire_pending_proposals
        from .models import PlanningProposal as PP
        old = self._make_proposal()
        old.expires_at = timezone.now() - timedelta(hours=2)
        old.save(update_fields=['expires_at'])
        fresh = self._make_proposal()
        result = expire_pending_proposals()
        self.assertEqual(result['expired'], 1)
        old.refresh_from_db()
        fresh.refresh_from_db()
        self.assertEqual(old.status, PP.Status.EXPIRED)
        self.assertEqual(fresh.status, PP.Status.PENDING)


class NotificationsEndpointTests(APITestCase):
    """5 escenarios + mark_read + mark_all_read."""

    def setUp(self):
        from notifications.models import Notification
        self._Notification = Notification

        self.company_a = Company.objects.create(name='APA', code='APA')
        self.company_b = Company.objects.create(name='X', code='XCO')
        self.div_a = Division.objects.create(company=self.company_a, name='COY', code='COY')

        self.user = User.objects.create_user(
            username='me', password='x' * 12,
            company=self.company_a, division=self.div_a, role=User.Role.SUPERVISOR,
        )
        self.other = User.objects.create_user(
            username='other', password='x' * 12,
            company=self.company_a, division=self.div_a, role=User.Role.SUPERVISOR,
        )
        self.foreign = User.objects.create_user(
            username='foreign', password='x' * 12,
            company=self.company_b, role=User.Role.SUPERVISOR,
        )

        self.n1 = Notification.objects.create(
            company=self.company_a, recipient=self.user,
            kind='WO_ASSIGNED', title='one',
        )
        self.n2 = Notification.objects.create(
            company=self.company_a, recipient=self.user,
            kind='WO_ASSIGNED', title='two',
        )
        # Other user's notification — must not be visible
        self.n_other = Notification.objects.create(
            company=self.company_a, recipient=self.other,
            kind='WO_ASSIGNED', title='theirs',
        )

    def test_list_happy(self):
        self.client.force_authenticate(self.user)
        resp = self.client.get('/api/v1/notifications/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        body = resp.json()
        self.assertEqual(len(body['results']), 2)
        self.assertEqual(body['unread_count'], 2)

    def test_list_unread_filter(self):
        self.n1.is_read = True
        self.n1.save()
        self.client.force_authenticate(self.user)
        resp = self.client.get('/api/v1/notifications/?unread=1')
        body = resp.json()
        self.assertEqual(len(body['results']), 1)
        self.assertEqual(body['unread_count'], 1)

    def test_list_unauthenticated_rejected(self):
        resp = self.client.get('/api/v1/notifications/')
        self.assertEqual(resp.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_list_isolated_other_user_invisible(self):
        self.client.force_authenticate(self.user)
        resp = self.client.get('/api/v1/notifications/')
        titles = [r['title'] for r in resp.json()['results']]
        self.assertNotIn('theirs', titles)

    def test_mark_read_invalid_id_404(self):
        self.client.force_authenticate(self.user)
        import uuid
        resp = self.client.post(f'/api/v1/notifications/{uuid.uuid4()}/mark-read/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_404_NOT_FOUND)

    # --- Mutation ---

    def test_mark_read_sets_is_read_and_read_at(self):
        self.client.force_authenticate(self.user)
        resp = self.client.post(f'/api/v1/notifications/{self.n1.id}/mark-read/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        self.n1.refresh_from_db()
        self.assertTrue(self.n1.is_read)
        self.assertIsNotNone(self.n1.read_at)

    def test_mark_read_other_users_notification_404(self):
        self.client.force_authenticate(self.user)
        resp = self.client.post(f'/api/v1/notifications/{self.n_other.id}/mark-read/', {},
                                format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_mark_all_read_only_affects_self(self):
        self.client.force_authenticate(self.user)
        resp = self.client.post('/api/v1/notifications/mark-all-read/', {}, format='json')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)
        self.assertEqual(resp.json()['updated'], 2)
        self.n_other.refresh_from_db()
        self.assertFalse(self.n_other.is_read)

    def test_notifications_audit_silent(self):
        """Notifications are NOT audited — high-frequency flooding rule."""
        before = AuditLog.objects.filter(entity_type='Notification').count()
        self.client.force_authenticate(self.user)
        self.client.post(f'/api/v1/notifications/{self.n1.id}/mark-read/', {},
                         format='json')
        self.client.post('/api/v1/notifications/mark-all-read/', {}, format='json')
        after = AuditLog.objects.filter(entity_type='Notification').count()
        self.assertEqual(before, after)


class MaintenancePlanCodeUniquenessTests(TestCase):
    """Phase 1.A.3 — `MaintenancePlan.code` ahora es unique-per-tenant
    (unique_together (company, code)) en lugar de globalmente único.
    """

    def setUp(self):
        self.company_a = Company.objects.create(name='Plan A', code='PLAN-A')
        self.company_b = Company.objects.create(name='Plan B', code='PLAN-B')

    def test_two_tenants_can_have_same_plan_code(self):
        """Aislamiento multi-tenant: dos empresas pueden tener PM-001."""
        plan_a = MaintenancePlan.objects.create(
            company=self.company_a, name='Plan A', code='PM-001',
            maintenance_type='PM_TIME',
        )
        plan_b = MaintenancePlan.objects.create(
            company=self.company_b, name='Plan B', code='PM-001',
            maintenance_type='PM_TIME',
        )
        self.assertEqual(plan_a.code, plan_b.code)
        self.assertNotEqual(plan_a.company_id, plan_b.company_id)

    def test_same_tenant_duplicate_plan_code_fails(self):
        """Misma empresa con mismo code → IntegrityError (DB-level)."""
        from django.db import IntegrityError
        MaintenancePlan.objects.create(
            company=self.company_a, name='Plan 1', code='PM-001',
            maintenance_type='PM_TIME',
        )
        with self.assertRaises(IntegrityError):
            MaintenancePlan.objects.create(
                company=self.company_a, name='Plan 2', code='PM-001',
                maintenance_type='PM_USAGE',
            )


class MultiRoleAuthorizationTests(TestCase):
    """1.B.5 — verify backend services consult `effective_roles`,
    not the primary `role`, for division-scope and tier-permission checks.
    """

    def setUp(self):
        from maintenance.services import validate_work_order_access

        self._validate = validate_work_order_access
        self.company = Company.objects.create(name='Multi Co', code='MULTI-AUTH')
        self.div_primary = Division.objects.create(
            company=self.company, code='PRI', name='Primaria',
        )
        self.div_other = Division.objects.create(
            company=self.company, code='OTH', name='Otra',
        )
        # SUPERVISOR primario, en div_primary; sin acceso normal a div_other.
        self.user = User.objects.create_user(
            username='sv_with_super', password='DemoLocal2026!',
            company=self.company, division=self.div_primary,
            role=User.Role.SUPERVISOR,
        )
        # WorkOrder en div_other.
        area = Area.objects.create(division=self.div_other, code='A1', name='Área 1')
        equipment = Equipment.objects.create(
            area=area, name='Eq', code='E-001', brand='X', model='Y',
        )
        self.wo_other_div = WorkOrder.objects.create(
            number='WO-2026-MULTI',
            company=self.company,
            division=self.div_other,
            equipment=equipment,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status='SCHEDULED',
            title='OT div_other',
            description='OT div_other',
            window_start=timezone.now(),
            window_ideal=timezone.now(),
            window_end=timezone.now() + timedelta(days=1),
            requested_by=self.user,
        )

    def test_supervisor_blocked_from_other_division(self):
        # Sin membership: SUPERVISOR de div_primary no puede tocar div_other.
        from rest_framework.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            self._validate(self.wo_other_div, self.user)

    def test_additional_superintendent_role_bypasses_division_scope(self):
        # Con SUPERINTENDENT membership activo: bypass de aislamiento por
        # division. Esto valida la migración de `user.role not in ('SUPERINTENDENT',)`
        # a `not user.has_effective_role('SUPERINTENDENT')`.
        UserRoleMembership.objects.create(
            user=self.user, role=User.Role.SUPERINTENDENT,
        )
        # Recargar para refrescar has_effective_role (no cachea).
        self.user.refresh_from_db()
        result = self._validate(self.wo_other_div, self.user)
        self.assertEqual(result, self.wo_other_div)


class PlanProcedureThroughModelTests(TestCase):
    """Phase 2 Bloque 2.A.1 — `PlanProcedure` is the through model for
    the MaintenancePlan ↔ MaintenanceProcedure M2M (decision 3).

    Phase 1 había dejado ``MaintenanceProcedure.plan`` como FK 1:N;
    el M2M corrió aditivamente hasta 2.A.6.c (migración 0016) que
    dropeó la FK y renombró ``procedures_link`` → ``procedures``.
    """

    def setUp(self):
        self.company = Company.objects.create(name='Through Co', code='THRU')
        self.plan_pm = MaintenancePlan.objects.create(
            company=self.company, name='PM mensual', code='PM-PROC-1',
            maintenance_type='PM_TIME',
        )
        self.plan_overhaul = MaintenancePlan.objects.create(
            company=self.company, name='Overhaul anual', code='OVH-PROC-1',
            maintenance_type='PM_TIME',
        )
        # Procedure standalone — los tests asocian explícitamente vía
        # PlanProcedure.objects.create cuando lo necesitan.
        self.procedure_inspect = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Inspección visual',
            estimated_duration_minutes=30,
        )

    def test_create_link_exposes_procedure_via_m2m(self):
        link = PlanProcedure.objects.create(
            plan=self.plan_pm, procedure=self.procedure_inspect, order=1,
        )
        self.assertEqual(link.order, 1)
        self.assertIsNone(link.frequency_override)
        # M2M reverse on the plan side.
        self.assertIn(
            self.procedure_inspect, list(self.plan_pm.procedures.all()),
        )
        # M2M reverse on the procedure side.
        self.assertIn(
            self.plan_pm, list(self.procedure_inspect.plans.all()),
        )

    def test_same_procedure_can_be_linked_to_two_plans(self):
        """Decision 3: procedures should be reusable across plans."""
        PlanProcedure.objects.create(plan=self.plan_pm, procedure=self.procedure_inspect)
        PlanProcedure.objects.create(plan=self.plan_overhaul, procedure=self.procedure_inspect)
        plans_using_inspect = set(self.procedure_inspect.plans.values_list('id', flat=True))
        self.assertEqual(plans_using_inspect, {self.plan_pm.id, self.plan_overhaul.id})

    def test_unique_together_blocks_duplicate_link(self):
        from django.db import IntegrityError
        PlanProcedure.objects.create(plan=self.plan_pm, procedure=self.procedure_inspect)
        with self.assertRaises(IntegrityError):
            PlanProcedure.objects.create(plan=self.plan_pm, procedure=self.procedure_inspect)

    def test_frequency_override_accepts_json(self):
        link = PlanProcedure.objects.create(
            plan=self.plan_pm, procedure=self.procedure_inspect,
            frequency_override={'interval_days': 14},
        )
        link.refresh_from_db()
        self.assertEqual(link.frequency_override, {'interval_days': 14})

    def test_audit_log_entry_on_create_and_delete(self):
        before = AuditLog.objects.filter(entity_type='PlanProcedure').count()
        link = PlanProcedure.objects.create(
            plan=self.plan_pm, procedure=self.procedure_inspect,
        )
        after_create = AuditLog.objects.filter(entity_type='PlanProcedure').count()
        self.assertEqual(after_create - before, 1)
        # Audit row inherits the company from the plan chain (extension to
        # _infer_company_id added in this commit).
        last = AuditLog.objects.filter(entity_type='PlanProcedure').order_by('-created_at').first()
        self.assertEqual(last.company_id, self.company.id)
        self.assertEqual(last.action, 'CREATE')

        link.delete()
        after_delete = AuditLog.objects.filter(
            entity_type='PlanProcedure', action='DELETE',
        ).count()
        self.assertEqual(after_delete, 1)


@freeze_time('2026-05-06T12:00:00Z')
class PlanProcedureAttachTests(APITestCase):
    """Phase 2 Bloque 2.A.7 — endpoints attach/detach plan↔procedure.

    POST   /api/v1/maintenance-plans/<id>/procedures/
    DELETE /api/v1/maintenance-plans/<id>/procedures/<procedure_id>/

    Permission: PLANNER+. Multi-tenant via plan ``get_object`` (404),
    plus serializer-level cross-company guard on procedure_id (400).
    Idempotent attach via ``get_or_create``.
    """

    def setUp(self):
        self.company = Company.objects.create(
            name='Attach Co', code='ATCO',
        )
        self.other_company = Company.objects.create(
            name='Other Attach', code='OATCO',
        )
        self.division = Division.objects.create(
            company=self.company, name='Planta', code='PLT',
        )

        self.planner = User.objects.create_user(
            username='attach_planner', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='attach_tech', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.other_planner = User.objects.create_user(
            username='other_attach_planner', password='secret-12345',
            company=self.other_company, role=User.Role.PLANNER,
        )

        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='PM Attach', code='PM-ATTACH-001',
            maintenance_type='PM_TIME', created_by=self.planner,
        )
        self.other_plan = MaintenancePlan.objects.create(
            company=self.other_company, name='OPM Attach',
            code='OPM-ATTACH-001', maintenance_type='PM_TIME',
        )

        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company, name='Inspección bomba',
            estimated_duration_minutes=45,
        )
        self.procedure_b = MaintenanceProcedure.objects.create(
            company=self.company, name='Cambio rodamiento',
            estimated_duration_minutes=120,
        )
        self.other_procedure = MaintenanceProcedure.objects.create(
            company=self.other_company, name='Otro proc',
            estimated_duration_minutes=30,
        )

    def _attach_url(self, plan):
        return f'/api/v1/maintenance-plans/{plan.id}/procedures/'

    def _detach_url(self, plan, procedure_id):
        return (
            f'/api/v1/maintenance-plans/{plan.id}/procedures/'
            f'{procedure_id}/'
        )

    # --- attach happy paths ----------------------------------------------

    def test_attach_happy_planner_creates_link(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {
                'procedure_id': str(self.procedure.id),
                'order': 5,
                'frequency_override': {'interval_days': 14},
            },
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        self.assertTrue(response.data['created'])
        self.assertEqual(response.data['order'], 5)
        self.assertEqual(
            response.data['frequency_override'], {'interval_days': 14},
        )
        # DB state.
        link = PlanProcedure.objects.get(
            plan=self.plan, procedure=self.procedure,
        )
        self.assertEqual(link.order, 5)
        self.assertEqual(link.frequency_override, {'interval_days': 14})

    def test_attach_idempotent_returns_existing(self):
        # Pre-existing link.
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure,
            order=2, frequency_override=None,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {
                'procedure_id': str(self.procedure.id),
                'order': 99,
                'frequency_override': {'interval_days': 7},
            },
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_200_OK, response.data,
        )
        self.assertFalse(response.data['created'])
        # Existing values preserved (no overwrite).
        self.assertEqual(response.data['order'], 2)
        self.assertIsNone(response.data['frequency_override'])
        # Single PlanProcedure row.
        self.assertEqual(
            PlanProcedure.objects.filter(
                plan=self.plan, procedure=self.procedure,
            ).count(), 1,
        )

    def test_attach_default_order_is_max_plus_one(self):
        # Two existing links at order 1 and 3 (gap allowed).
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure_b, order=1,
        )
        existing_other = MaintenanceProcedure.objects.create(
            company=self.company, name='Otra rutina',
            estimated_duration_minutes=20,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=existing_other, order=3,
        )

        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {'procedure_id': str(self.procedure.id)},
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        # max(1, 3) + 1 = 4.
        self.assertEqual(response.data['order'], 4)

    def test_attach_default_order_first_is_one(self):
        # Empty plan → first attach gets order=1.
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {'procedure_id': str(self.procedure.id)},
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        self.assertEqual(response.data['order'], 1)

    # --- attach validation -----------------------------------------------

    def test_attach_cross_tenant_procedure_400(self):
        # Plan local, procedure de otro tenant.
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {'procedure_id': str(self.other_procedure.id)},
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_400_BAD_REQUEST,
            response.data,
        )
        self.assertIn('procedure_id', response.data)

    def test_attach_invalid_frequency_override_400(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {
                'procedure_id': str(self.procedure.id),
                'frequency_override': {'interval_days': -3},
            },
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_400_BAD_REQUEST,
            response.data,
        )

    def test_attach_multi_tenant_isolation_404(self):
        # Planner del tenant A intenta attach contra plan del tenant B.
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.other_plan),
            {'procedure_id': str(self.procedure.id)},
            format='json',
        )
        # 404, NO 403, para no leakear existencia del plan.
        self.assertEqual(
            response.status_code, http_status.HTTP_404_NOT_FOUND,
            response.data,
        )

    def test_attach_permission_technician_403(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(
            self._attach_url(self.plan),
            {'procedure_id': str(self.procedure.id)},
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_403_FORBIDDEN,
            response.data,
        )

    # --- attach audit ----------------------------------------------------

    def test_attach_emits_audit_log_entry(self):
        before = AuditLog.objects.filter(entity_type='PlanProcedure').count()
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self._attach_url(self.plan),
            {'procedure_id': str(self.procedure.id), 'order': 1},
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        after = AuditLog.objects.filter(entity_type='PlanProcedure').count()
        self.assertEqual(after - before, 1)
        last = AuditLog.objects.filter(
            entity_type='PlanProcedure',
        ).order_by('-created_at').first()
        self.assertEqual(last.action, 'CREATE')
        self.assertEqual(last.company_id, self.company.id)

    # --- detach ----------------------------------------------------------

    def test_detach_happy_planner_removes_link(self):
        link = PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(
            self._detach_url(self.plan, self.procedure.id),
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_204_NO_CONTENT,
            getattr(response, 'data', None),
        )
        self.assertFalse(
            PlanProcedure.objects.filter(id=link.id).exists(),
        )

    def test_detach_emits_audit_log_entry(self):
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        before = AuditLog.objects.filter(
            entity_type='PlanProcedure', action='DELETE',
        ).count()
        self.client.force_authenticate(self.planner)
        response = self.client.delete(
            self._detach_url(self.plan, self.procedure.id),
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_204_NO_CONTENT,
        )
        after = AuditLog.objects.filter(
            entity_type='PlanProcedure', action='DELETE',
        ).count()
        self.assertEqual(after - before, 1)

    def test_detach_404_when_link_missing(self):
        # No PlanProcedure row exists for (self.plan, self.procedure).
        self.client.force_authenticate(self.planner)
        response = self.client.delete(
            self._detach_url(self.plan, self.procedure.id),
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_404_NOT_FOUND,
        )

    def test_detach_multi_tenant_isolation_404(self):
        # Planner del tenant A contra plan del tenant B → 404 (sin leak).
        PlanProcedure.objects.create(
            plan=self.other_plan, procedure=self.other_procedure, order=1,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(
            self._detach_url(self.other_plan, self.other_procedure.id),
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_404_NOT_FOUND,
        )

    def test_detach_permission_technician_403(self):
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.client.force_authenticate(self.technician)
        response = self.client.delete(
            self._detach_url(self.plan, self.procedure.id),
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_403_FORBIDDEN,
        )

    # --- procedures_attached field on plan retrieve ----------------------

    def test_plan_detail_exposes_procedures_attached_sorted_by_order(self):
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=2,
            frequency_override={'interval_days': 30},
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure_b, order=1,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get(
            f'/api/v1/maintenance-plans/{self.plan.id}/',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_200_OK, response.data,
        )
        attached = response.data['procedures_attached']
        # Sorted by order ascending: procedure_b (order=1) first.
        self.assertEqual(len(attached), 2)
        self.assertEqual(attached[0]['order'], 1)
        self.assertEqual(
            attached[0]['procedure']['id'], str(self.procedure_b.id),
        )
        self.assertEqual(attached[1]['order'], 2)
        self.assertEqual(
            attached[1]['procedure']['id'], str(self.procedure.id),
        )
        self.assertEqual(
            attached[1]['frequency_override'], {'interval_days': 30},
        )
        # Procedure embed shape: id, name, estimated_duration_minutes, version.
        self.assertEqual(
            set(attached[0]['procedure'].keys()),
            {'id', 'name', 'estimated_duration_minutes', 'version'},
        )

    def test_plan_detail_procedures_attached_empty_when_no_links(self):
        self.client.force_authenticate(self.planner)
        response = self.client.get(
            f'/api/v1/maintenance-plans/{self.plan.id}/',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_200_OK, response.data,
        )
        self.assertEqual(response.data['procedures_attached'], [])

    # --- procedure list exposes used_in_plans_codes for autocomplete -----

    def test_procedure_list_exposes_used_in_plans_codes_top_5(self):
        # Procedure linked to 6 plans → list returns count=6 + first 5
        # codes alphabetical for the autocomplete sublabel.
        plan_codes = ['ZZZ-009', 'AAA-001', 'BBB-002', 'CCC-003', 'DDD-004', 'EEE-005']
        for code in plan_codes:
            p = MaintenancePlan.objects.create(
                company=self.company, name=f'Plan {code}', code=code,
                maintenance_type='PM_TIME',
            )
            PlanProcedure.objects.create(
                plan=p, procedure=self.procedure, order=1,
            )

        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/maintenance-procedures/')
        self.assertEqual(
            response.status_code, http_status.HTTP_200_OK, response.data,
        )
        results = response.data.get('results', response.data)
        target = next(p for p in results if p['id'] == str(self.procedure.id))
        self.assertEqual(target['used_in_plans_count'], 6)
        # Top 5 alphabetical: AAA, BBB, CCC, DDD, EEE — ZZZ excluded.
        self.assertEqual(
            target['used_in_plans_codes'],
            ['AAA-001', 'BBB-002', 'CCC-003', 'DDD-004', 'EEE-005'],
        )


class WorkOrderProcedureSnapshotTests(TestCase):
    """Phase 2 Bloque 2.A.2 — snapshot of the procedure (and its checklist
    steps) at OT emission. Editing the live procedure must not affect
    already-emitted OTs (decision 3 of REFACTORING-PLAN.md).
    """

    def setUp(self):
        from accounts.models import Specialty
        from .services import (
            build_procedure_snapshot_payload,
            create_or_replace_procedure_snapshot,
        )

        self._build_payload = build_procedure_snapshot_payload
        self._snapshot = create_or_replace_procedure_snapshot

        self.company = Company.objects.create(name='Snap Co', code='SNAP')
        self.division = Division.objects.create(
            company=self.company, name='Planta', code='PLT',
        )
        self.area = Area.objects.create(
            division=self.division, name='Molienda', code='MOL',
        )
        self.user = User.objects.create_user(
            username='snap-planner', password='secret',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba 1', code='SNAP-P-001',
            brand='Flow', model='X1',
        )
        self.specialty = Specialty.objects.create(
            company=self.company, code='MEC', name='Mecánico',
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='PM Bomba', code='SNAP-PM-001',
            maintenance_type='PM_TIME', created_by=self.user,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina mensual',
            estimated_duration_minutes=60,
            required_personnel_count=2,
            safety_permits=['LOCKOUT'],
            required_ppe=['Casco', 'Guantes'],
            required_tools='Llave inglesa',
            version=1,
        )
        # Asociación M2M plan ↔ procedure (post-2.A.6.c) — el trigger
        # de generación de WO usa ``plan.procedures.first()``.
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.procedure.required_specialties.add(self.specialty)
        self.step_a = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=1,
            description='Inspección visual', step_type='CHECK',
            is_required=True,
        )
        self.step_b = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=2,
            description='Medir temperatura', step_type='MEASUREMENT',
            min_value=Decimal('30.0'), max_value=Decimal('80.0'),
            unit='°C', is_required=True,
        )
        now = timezone.now()
        self.work_order = WorkOrder.objects.create(
            number='WO-SNAP-000001',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            procedure=self.procedure,
            maintenance_type='PM_TIME',
            priority='MEDIUM',
            status='SCHEDULED',
            title='OT snapshot',
            description='OT snapshot',
            window_start=now,
            window_ideal=now,
            window_end=now + timedelta(hours=1),
        )

    def test_payload_carries_procedure_metadata_and_steps(self):
        payload = self._build_payload(self.procedure)
        self.assertEqual(payload['procedure_id'], str(self.procedure.id))
        self.assertEqual(payload['procedure_version'], 1)
        self.assertEqual(payload['name'], 'Rutina mensual')
        self.assertEqual(payload['required_personnel_count'], 2)
        self.assertEqual(payload['safety_permits'], ['LOCKOUT'])
        self.assertEqual(payload['required_ppe'], ['Casco', 'Guantes'])
        self.assertEqual(len(payload['required_specialties']), 1)
        self.assertEqual(payload['required_specialties'][0]['code'], 'MEC')
        self.assertEqual(len(payload['steps']), 2)
        # Steps preserve original UUIDs (so ChecklistResponse FK stays coherent).
        self.assertEqual(payload['steps'][0]['id'], str(self.step_a.id))
        # Decimal serialized as string to keep precision in JSON. The
        # underlying DecimalField stores 2 decimal places so 30.0 becomes
        # '30.00' on read — the snapshot mirrors what Django returned.
        self.assertEqual(payload['steps'][1]['min_value'], '30.00')
        self.assertEqual(payload['steps'][1]['unit'], '°C')

    def test_create_initial_snapshot_no_regeneration_metadata(self):
        snapshot = self._snapshot(self.work_order)
        self.assertEqual(snapshot.procedure_id, self.procedure.id)
        self.assertEqual(snapshot.procedure_version, 1)
        self.assertIsNone(snapshot.regenerated_at)
        self.assertIsNone(snapshot.regenerated_by)
        self.assertEqual(snapshot.regeneration_reason, '')
        self.assertEqual(self.work_order.procedure_snapshot, snapshot)

    def test_second_call_replaces_payload_and_stamps_regeneration(self):
        first = self._snapshot(self.work_order)
        # Edit the live procedure between snapshots.
        self.procedure.estimated_duration_minutes = 90
        self.procedure.version = 2
        self.procedure.save()
        ChecklistTemplate.objects.create(
            procedure=self.procedure, order=3,
            description='Nuevo paso v2', step_type='CHECK',
        )

        second = self._snapshot(
            self.work_order, regenerated_by=self.user, reason='se agregó un paso',
        )
        self.assertEqual(first.id, second.id)  # same row, OneToOne.
        self.assertEqual(second.procedure_version, 2)
        self.assertEqual(len(second.snapshot_data['steps']), 3)
        self.assertIsNotNone(second.regenerated_at)
        self.assertEqual(second.regenerated_by, self.user)
        self.assertEqual(second.regeneration_reason, 'se agregó un paso')

    def test_editing_procedure_does_not_mutate_existing_snapshot(self):
        snapshot = self._snapshot(self.work_order)
        original_steps = list(snapshot.snapshot_data['steps'])
        self.assertEqual(len(original_steps), 2)

        # Mutate the live procedure and its steps after the snapshot.
        self.procedure.name = 'Renombrada en vivo'
        self.procedure.save()
        ChecklistTemplate.objects.create(
            procedure=self.procedure, order=99,
            description='Paso fantasma agregado después',
            step_type='CHECK',
        )

        snapshot.refresh_from_db()
        self.assertEqual(snapshot.snapshot_data['name'], 'Rutina mensual')
        self.assertEqual(len(snapshot.snapshot_data['steps']), 2)

    def test_snapshot_without_procedure_raises_validation_error(self):
        from rest_framework.exceptions import ValidationError
        self.work_order.procedure = None
        self.work_order.save(update_fields=['procedure'])
        with self.assertRaises(ValidationError):
            self._snapshot(self.work_order)

    def test_audit_log_entry_on_snapshot_create(self):
        before = AuditLog.objects.filter(
            entity_type='WorkOrderProcedureSnapshot',
        ).count()
        self._snapshot(self.work_order)
        last = AuditLog.objects.filter(
            entity_type='WorkOrderProcedureSnapshot',
        ).order_by('-created_at').first()
        self.assertEqual(
            AuditLog.objects.filter(entity_type='WorkOrderProcedureSnapshot').count() - before,
            1,
        )
        self.assertEqual(last.action, 'CREATE')
        self.assertEqual(last.company_id, self.company.id)

    def test_create_wo_from_trigger_emits_initial_snapshot(self):
        """Integration: the trigger-driven WO emission path automatically
        produces an immutable snapshot, so OTs created by Celery beat
        are read from the snapshot from the start (Bloque 2.A.4).
        """
        from .models import MaintenancePlanEquipment, MaintenanceTrigger
        from .services import _create_wo_from_trigger

        MaintenancePlanEquipment.objects.create(
            plan=self.plan, equipment=self.equipment,
        )
        trigger = MaintenanceTrigger.objects.create(
            plan=self.plan, trigger_type='CALENDAR',
            interval_days=30, tolerance_before=3, tolerance_after=3,
        )
        now = timezone.now()
        wo = _create_wo_from_trigger(
            self.plan, self.equipment, trigger, ideal_date=now, now=now,
        )
        self.assertTrue(hasattr(wo, 'procedure_snapshot'))
        snapshot = wo.procedure_snapshot
        self.assertEqual(snapshot.procedure_id, self.procedure.id)
        self.assertEqual(len(snapshot.snapshot_data['steps']), 2)


class WorkOrderSnapshotConsumerTests(TestCase):
    """Phase 2 Bloque 2.A.3 — backend consumers must read the immutable
    snapshot, not the live procedure. Editing the live procedure after
    OT emission must NOT affect the OT's required-step set, the submit
    validation, or the closure check.
    """

    def setUp(self):
        from accounts.models import Specialty
        from .services import create_or_replace_procedure_snapshot

        self._snapshot = create_or_replace_procedure_snapshot

        self.company = Company.objects.create(name='Snap Cons Co', code='SNAPC')
        self.division = Division.objects.create(
            company=self.company, name='Planta', code='PLT',
        )
        self.area = Area.objects.create(
            division=self.division, name='Molienda', code='MOL',
        )
        self.tech = User.objects.create_user(
            username='snap-cons-tech', password='secret',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba SC', code='SC-P-001',
            brand='Flow', model='X1',
        )
        self.specialty = Specialty.objects.create(
            company=self.company, code='MEC', name='Mecánico',
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='PM Bomba SC', code='SC-PM-001',
            maintenance_type='PM_TIME', created_by=self.tech,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina SC',
            estimated_duration_minutes=60,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.step_a = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=1,
            description='A', step_type='CHECK', is_required=True,
        )
        self.step_b = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=2,
            description='B', step_type='CHECK', is_required=True,
        )
        self.step_c = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=3,
            description='C', step_type='CHECK', is_required=True,
        )
        now = timezone.now()
        self.wo = WorkOrder.objects.create(
            number='WO-SNAPC-000001',
            company=self.company, division=self.division, equipment=self.equipment,
            procedure=self.procedure, maintenance_type='PM_TIME',
            priority='MEDIUM', status='SCHEDULED',
            title='OT consumer', description='OT consumer',
            window_start=now, window_ideal=now, window_end=now + timedelta(hours=1),
            assigned_to=self.tech, requested_by=self.tech,
        )
        self._snapshot(self.wo, procedure=self.procedure)

    def test_completion_uses_snapshot_required_set_not_live_procedure(self):
        """Bug fix regression: a planner adding a 4th required step to the
        live procedure must NOT block completion of an OT already emitted
        with 3 required steps in its snapshot.
        """
        # Simulate OT execution: technician completes the 3 snapshot steps.
        transition_work_order(self.wo, WorkOrder.Status.IN_PROGRESS, self.tech)
        for step in (self.step_a, self.step_b, self.step_c):
            ChecklistResponse.objects.create(
                work_order=self.wo, template=step, value_check=True,
                completed_by=self.tech, completed_at=timezone.now(),
            )
        # Planner edits the live procedure AFTER OT emission, adding a
        # required step that was never in this OT's snapshot.
        ChecklistTemplate.objects.create(
            procedure=self.procedure, order=4,
            description='D requerido nuevo', step_type='CHECK',
            is_required=True,
        )
        completed = transition_work_order(
            self.wo, WorkOrder.Status.COMPLETED, self.tech,
        )
        self.assertEqual(completed.status, WorkOrder.Status.COMPLETED)
        self.assertIsNotNone(completed.completed_at)

    def test_submit_accepts_step_unlinked_from_live_procedure(self):
        """If the planner moves step C out of the live procedure after the
        OT was emitted (e.g. reassigning the step to a different
        procedure within the same plan), the technician must still be
        able to submit responses for step C — the snapshot's UUID set
        is the operational truth, not the live procedure's current
        membership. (We move the step instead of deleting it because
        ChecklistResponse FKs to ChecklistTemplate; a hard delete would
        cascade and remove the response row outright.)
        """
        other_procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Otra rutina', estimated_duration_minutes=15,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=other_procedure, order=2,
        )
        transition_work_order(self.wo, WorkOrder.Status.IN_PROGRESS, self.tech)
        # Planner reassigns step C to a different procedure (same plan,
        # same company): step_c.procedure_id no longer matches wo.procedure_id.
        self.step_c.procedure = other_procedure
        self.step_c.save(update_fields=['procedure'])
        responses = submit_checklist_responses(
            self.wo,
            [{'template_id': self.step_c.id, 'value_check': True}],
            self.tech,
        )
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0].template_id, self.step_c.id)

    def test_submit_rejects_step_added_only_to_live_procedure(self):
        """If the planner adds step D to the live procedure after OT
        emission, the technician must NOT be able to submit a response
        for D — that step does not exist in the OT's snapshot.
        """
        transition_work_order(self.wo, WorkOrder.Status.IN_PROGRESS, self.tech)
        new_step = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=4,
            description='D nuevo', step_type='CHECK',
        )
        with self.assertRaises(ValidationError):
            submit_checklist_responses(
                self.wo,
                [{'template_id': new_step.id, 'value_check': True}],
                self.tech,
            )

    def test_sync_endpoint_rejects_step_not_in_snapshot(self):
        """Sync upload of a checklist response whose template does not
        belong to the OT's snapshot must be rejected (defense for
        offline clients with stale procedures cached).
        """
        from rest_framework.test import APIClient

        new_step = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=4,
            description='D nuevo', step_type='CHECK',
        )
        client = APIClient()
        client.force_authenticate(user=self.tech)
        response = client.post(
            f'/api/v1/sync/upload/',
            {
                'items': [{
                    'entity_type': 'checklist_response',
                    'entity_id': str(self.wo.id),
                    'payload': {
                        'template_id': str(new_step.id),
                        'value_check': True,
                    },
                }],
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'][0]['status'], 'error')

    def test_detail_serializer_exposes_snapshot_payload(self):
        """The /api/v1/work-orders/{id}/ retrieve endpoint must expose
        the immutable snapshot via ``procedure_snapshot_detail`` and
        must NOT expose the legacy ``procedure_detail`` shape (the
        rename is the explicit signal — no backward-compat alias).
        """
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(user=self.tech)
        response = client.get(f'/api/v1/work-orders/{self.wo.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('procedure_snapshot_detail', response.data)
        self.assertNotIn('procedure_detail', response.data)
        snap = response.data['procedure_snapshot_detail']
        self.assertEqual(snap['procedure_id'], str(self.procedure.id))
        self.assertEqual(len(snap['steps']), 3)

    def test_checklist_progress_counts_from_snapshot(self):
        """get_checklist_progress reads totals from the snapshot. After
        adding a required step to the live procedure, the OT's progress
        must still report 3/3 required (snapshot frozen), not 4.
        """
        from .serializers import WorkOrderDetailSerializer

        # Add a required step ONLY to the live procedure.
        ChecklistTemplate.objects.create(
            procedure=self.procedure, order=4,
            description='D nuevo', step_type='CHECK', is_required=True,
        )
        data = WorkOrderDetailSerializer(self.wo).data
        progress = data['checklist_progress']
        self.assertEqual(progress['total'], 3)
        self.assertEqual(progress['required'], 3)


class RegenerateSnapshotEndpointTests(APITestCase):
    """Phase 2 Bloque 2.A.4 — POST /work-orders/<id>/regenerate-snapshot/.

    Lets a PLANNER+ refresh the OT's frozen snapshot against the live
    procedure when an error was found between OT emission and execution
    (typo, bad torque value, missing step). Status conflict (409) once
    the technician started; permission and tenant isolation enforced.
    """

    REASON = 'Detecté error en torque de tornillo 4'

    def setUp(self):
        self.company = Company.objects.create(name='Regen Co', code='REGEN')
        self.other_company = Company.objects.create(name='Other Regen', code='OREGEN')

        self.division = Division.objects.create(
            company=self.company, name='Planta', code='PLT',
        )
        self.area = Area.objects.create(
            division=self.division, name='Molienda', code='MOL',
        )
        other_div = Division.objects.create(
            company=self.other_company, name='OPlanta', code='OPLT',
        )
        other_area = Area.objects.create(
            division=other_div, name='OMolienda', code='OMOL',
        )

        self.planner = User.objects.create_user(
            username='regen_planner', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='regen_tech', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.viewer = User.objects.create_user(
            username='regen_viewer', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.VIEWER,
        )
        self.other_planner = User.objects.create_user(
            username='other_regen_planner', password='secret-12345',
            company=self.other_company,
            role=User.Role.PLANNER,
        )

        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba R', code='REGEN-P-001',
            brand='Flow', model='X1',
        )
        self.other_equipment = Equipment.objects.create(
            area=other_area, name='Other Eq', code='OREG-P-001',
            brand='Flow', model='X1',
        )

        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='PM Regen', code='REGEN-PM-001',
            maintenance_type='PM_TIME', created_by=self.planner,
        )
        self.procedure = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Rutina inicial',
            estimated_duration_minutes=60,
            required_personnel_count=1, version=1,
        )
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.procedure, order=1,
        )
        self.step_a = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=1,
            description='Inspección visual', step_type='CHECK',
            is_required=True,
        )
        self.step_b = ChecklistTemplate.objects.create(
            procedure=self.procedure, order=2,
            description='Torque sello', step_type='TORQUE',
            min_value=Decimal('40.0'), max_value=Decimal('60.0'),
            unit='Nm', is_required=True,
        )

    def _make_wo(self, status_value, with_procedure=True, company=None,
                 division=None, equipment=None):
        company = company or self.company
        division = division or self.division
        equipment = equipment or self.equipment
        now = timezone.now()
        wo = WorkOrder.objects.create(
            number=f'WO-REGEN-{WorkOrder.objects.count() + 1:06d}',
            company=company, division=division, equipment=equipment,
            procedure=(self.procedure if with_procedure else None),
            maintenance_type='PM_TIME', priority='MEDIUM',
            status=status_value,
            title='OT regenerable', description='OT regenerable',
            window_start=now, window_ideal=now, window_end=now + timedelta(hours=2),
            requested_by=self.planner,
        )
        if with_procedure:
            create_or_replace_procedure_snapshot(wo, procedure=self.procedure)
        return wo

    def _bump_procedure_to_v2(self):
        """Mutate the live procedure as a planner would (e.g. fix a typo,
        add a step) so a regeneration produces a meaningfully-different
        payload — tests that compare procedure_version assume v1 → v2."""
        self.procedure.estimated_duration_minutes = 75
        self.procedure.version = 2
        self.procedure.save(update_fields=[
            'estimated_duration_minutes', 'version',
        ])

    def _post_regenerate(self, wo, reason=None):
        body = {} if reason is None else {'reason': reason}
        return self.client.post(
            f'/api/v1/work-orders/{wo.id}/regenerate-snapshot/',
            body, format='json',
        )

    # --- Happy paths -------------------------------------------------------

    def test_happy_path_scheduled_returns_200_with_versions(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self._bump_procedure_to_v2()
        self.client.force_authenticate(self.planner)

        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['procedure_version'], 2)
        self.assertEqual(response.data['previous_procedure_version'], 1)
        self.assertEqual(response.data['regeneration_reason'], self.REASON)
        self.assertEqual(response.data['regenerated_by']['id'], str(self.planner.id))
        self.assertIn('snapshot_id', response.data)

        wo.procedure_snapshot.refresh_from_db()
        self.assertEqual(wo.procedure_snapshot.procedure_version, 2)
        self.assertEqual(
            wo.procedure_snapshot.snapshot_data['procedure_version'], 2,
        )
        self.assertEqual(
            wo.procedure_snapshot.regeneration_reason, self.REASON,
        )
        self.assertEqual(wo.procedure_snapshot.regenerated_by, self.planner)
        self.assertIsNotNone(wo.procedure_snapshot.regenerated_at)

    def test_happy_path_requested(self):
        wo = self._make_wo(WorkOrder.Status.REQUESTED)
        self._bump_procedure_to_v2()
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)

    def test_happy_path_planned(self):
        wo = self._make_wo(WorkOrder.Status.PLANNED)
        self._bump_procedure_to_v2()
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)

    def test_happy_path_rescheduled(self):
        wo = self._make_wo(WorkOrder.Status.RESCHEDULED)
        self._bump_procedure_to_v2()
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)

    # --- Permission denied --------------------------------------------------

    def test_technician_cannot_regenerate(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self.client.force_authenticate(self.technician)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_regenerate(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self.client.force_authenticate(self.viewer)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)

    # --- Multi-tenant isolation --------------------------------------------

    def test_other_tenant_wo_returns_404_not_403(self):
        """Convention: do not leak the existence of a cross-tenant WO."""
        other_wo = self._make_wo(
            WorkOrder.Status.SCHEDULED,
            with_procedure=False,  # avoid snapshotting other-tenant procedure
            company=self.other_company,
            division=Division.objects.get(company=self.other_company),
            equipment=self.other_equipment,
        )
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(other_wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    # --- Reason validation --------------------------------------------------

    def test_empty_reason_rejected(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, '')
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('reason', response.data)

    def test_short_reason_rejected_min_length(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, 'ok')
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('reason', response.data)

    # --- Status conflict (409) ---------------------------------------------

    def _assert_status_conflict(self, status_value):
        wo = self._make_wo(status_value)
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(
            response.status_code, http_status.HTTP_409_CONFLICT,
            f'Expected 409 for status {status_value}, got {response.status_code}',
        )
        self.assertIn(status_value, response.data['detail'])

    def test_in_progress_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.IN_PROGRESS)

    def test_completed_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.COMPLETED)

    def test_verified_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.VERIFIED)

    def test_closed_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.CLOSED)

    def test_cancelled_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.CANCELLED)

    def test_on_hold_returns_409(self):
        self._assert_status_conflict(WorkOrder.Status.ON_HOLD)

    # --- WO without procedure ---------------------------------------------

    def test_wo_without_procedure_returns_400(self):
        wo = self._make_wo(WorkOrder.Status.REQUESTED, with_procedure=False)
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('procedimiento', response.data['detail'])

    # --- Audit log entry ---------------------------------------------------

    def test_audit_log_captures_reason(self):
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        self._bump_procedure_to_v2()
        reason = 'Calibración de torque actualizada según norma BS 7608'
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, reason)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)

        # The explicit log_change call carries the reason as a flat string
        # in changes (the post_save signal also creates an UPDATE entry but
        # with a from/to diff shape — both are valid audit trails).
        entries = AuditLog.objects.filter(
            entity_type='WorkOrderProcedureSnapshot',
            entity_id=str(wo.procedure_snapshot.id),
            action='UPDATE',
        )
        flat = [
            e for e in entries
            if e.changes.get('regeneration_reason') == reason
        ]
        self.assertEqual(len(flat), 1)
        entry = flat[0]
        self.assertEqual(entry.changes['work_order_id'], str(wo.id))
        self.assertEqual(entry.changes['previous_procedure_version'], 1)
        self.assertEqual(entry.changes['new_procedure_version'], 2)
        self.assertEqual(entry.user, self.planner)
        self.assertEqual(entry.company_id, self.company.id)

    # --- Snapshot replacement preserves step UUIDs -------------------------

    def test_regen_keeps_step_ids_so_responses_remain_coherent(self):
        """Steps preserve their UUIDs across regenerations (build_payload
        uses the live ChecklistTemplate id), so a ChecklistResponse that
        was already saved against a step still in v2 stays linked.
        """
        wo = self._make_wo(WorkOrder.Status.SCHEDULED)
        original_step_ids = sorted(
            s['id'] for s in wo.procedure_snapshot.snapshot_data['steps']
        )

        # Planner adds a new step in v2 (e.g. forgot a check) — existing
        # step_a/step_b UUIDs must remain in the new snapshot payload.
        ChecklistTemplate.objects.create(
            procedure=self.procedure, order=3,
            description='Paso C agregado tras corrección',
            step_type='CHECK', is_required=False,
        )
        self._bump_procedure_to_v2()
        self.client.force_authenticate(self.planner)
        response = self._post_regenerate(wo, self.REASON)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)

        wo.procedure_snapshot.refresh_from_db()
        new_step_ids = sorted(
            s['id'] for s in wo.procedure_snapshot.snapshot_data['steps']
        )
        self.assertEqual(len(new_step_ids), 3)
        # Both original UUIDs survive; the new one is added.
        for sid in original_step_ids:
            self.assertIn(sid, new_step_ids)


class DuplicateProcedureEndpointTests(APITestCase):
    """Phase 2 Bloque 2.A.5 — POST /maintenance-procedures/<id>/duplicate/.

    Atomic copy of a procedure under a new name with all checklist
    items, specialties, safety permits and PPE preserved. The new
    procedure starts at version=1, is NOT linked to any plan via
    PlanProcedure, and inherits the legacy FK ``plan`` from the source
    until that FK is dropped in 2.A.6. PLANNER+ only; multi-tenant
    isolated; per-tenant unique name.
    """

    def setUp(self):
        from accounts.models import Specialty

        self.company = Company.objects.create(name='Dup Co', code='DUPCO')
        self.other_company = Company.objects.create(
            name='Other Dup', code='ODUP',
        )

        self.division = Division.objects.create(
            company=self.company, name='Planta', code='PLT',
        )
        self.area = Area.objects.create(
            division=self.division, name='Mol', code='MOL',
        )
        other_div = Division.objects.create(
            company=self.other_company, name='OPlanta', code='OPLT',
        )
        Area.objects.create(division=other_div, name='OMol', code='OMOL')

        self.planner = User.objects.create_user(
            username='dup_planner', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='dup_tech', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.TECHNICIAN,
        )
        self.viewer = User.objects.create_user(
            username='dup_viewer', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.VIEWER,
        )
        self.other_planner = User.objects.create_user(
            username='other_dup_planner', password='secret-12345',
            company=self.other_company, role=User.Role.PLANNER,
        )

        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='PM Dup', code='DUP-PM-001',
            maintenance_type='PM_TIME', created_by=self.planner,
        )
        self.other_plan = MaintenancePlan.objects.create(
            company=self.other_company, name='OPM', code='OPM-DUP-001',
            maintenance_type='PM_TIME',
        )

        self.specialty_mech = Specialty.objects.create(
            company=self.company, code='MEC', name='Mecánica',
        )
        self.specialty_elec = Specialty.objects.create(
            company=self.company, code='ELE', name='Eléctrica',
        )

        self.source = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Mantención mensual bomba B-101',
            estimated_duration_minutes=90,
            required_personnel_count=2,
            safety_permits=['Bloqueo y etiquetado', 'Trabajo en altura'],
            required_ppe=['Casco', 'Lentes', 'Guantes'],
            required_tools='Llave torque 0-100Nm, multímetro',
            version=3,
        )
        self.source.required_specialties.set(
            [self.specialty_mech, self.specialty_elec],
        )

        self.step_a = ChecklistTemplate.objects.create(
            procedure=self.source, order=1,
            description='Inspección visual carcaza',
            step_type='CHECK', is_required=True,
            safety_note='Verificar bloqueo eléctrico antes de inspeccionar',
        )
        self.step_b = ChecklistTemplate.objects.create(
            procedure=self.source, order=2,
            description='Torque pernos sello',
            step_type='TORQUE',
            min_value=Decimal('40.00'), max_value=Decimal('60.00'),
            unit='Nm', is_required=True,
        )
        self.step_c = ChecklistTemplate.objects.create(
            procedure=self.source, order=3,
            description='Foto final',
            step_type='PHOTO', is_required=False,
        )

    def _post_duplicate(self, procedure, body):
        return self.client.post(
            f'/api/v1/maintenance-procedures/{procedure.id}/duplicate/',
            body, format='json',
        )

    # --- T1 happy path ----------------------------------------------------
    def test_happy_path_planner_duplicates_with_all_fields(self):
        self.client.force_authenticate(self.planner)
        new_name = 'Mantención bomba B-101 — variante turno noche'
        response = self._post_duplicate(self.source, {'name': new_name})
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        self.assertEqual(response.data['name'], new_name)
        self.assertEqual(response.data['version'], 1)
        self.assertEqual(response.data['checklist_items_count'], 3)
        self.assertEqual(
            response.data['source_procedure_id'], str(self.source.id),
        )
        self.assertEqual(
            len(response.data['required_specialties']), 2,
        )

        # DB invariants
        new_proc = MaintenanceProcedure.objects.get(id=response.data['id'])
        self.assertNotEqual(new_proc.id, self.source.id)
        self.assertEqual(new_proc.version, 1)
        self.assertEqual(new_proc.checklist_items.count(), 3)
        # Post-2.A.6.c el FK legacy ``plan`` ya no existe; el duplicate
        # nace standalone y la asociación a un plan se hace via el
        # endpoint dedicado plan↔procedure (2.A.7).
        self.assertEqual(new_proc.plan_procedures.count(), 0)
        # required_specialties preserved
        self.assertEqual(new_proc.required_specialties.count(), 2)
        self.assertSetEqual(
            set(new_proc.required_specialties.values_list('id', flat=True)),
            {self.specialty_mech.id, self.specialty_elec.id},
        )
        # checklist_items have fresh UUIDs
        old_ids = {self.step_a.id, self.step_b.id, self.step_c.id}
        new_ids = set(new_proc.checklist_items.values_list('id', flat=True))
        self.assertTrue(old_ids.isdisjoint(new_ids))
        # Order preserved
        new_orders = list(
            new_proc.checklist_items.order_by('order').values_list(
                'order', 'description',
            ),
        )
        self.assertEqual(new_orders, [
            (1, 'Inspección visual carcaza'),
            (2, 'Torque pernos sello'),
            (3, 'Foto final'),
        ])
        # Decimals + units preserved on the torque step
        new_torque = new_proc.checklist_items.get(order=2)
        self.assertEqual(new_torque.min_value, Decimal('40.00'))
        self.assertEqual(new_torque.max_value, Decimal('60.00'))
        self.assertEqual(new_torque.unit, 'Nm')

    # --- T2 depends_on remapped ------------------------------------------
    def test_depends_on_remapped_to_new_step_uuids(self):
        # B depends on A in the source.
        self.step_b.depends_on = self.step_a
        self.step_b.save(update_fields=['depends_on'])

        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'Variante con depends'})
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)

        new_proc = MaintenanceProcedure.objects.get(id=response.data['id'])
        new_a = new_proc.checklist_items.get(order=1)
        new_b = new_proc.checklist_items.get(order=2)
        self.assertIsNotNone(new_b.depends_on_id)
        self.assertEqual(new_b.depends_on_id, new_a.id)
        # NOT pointing to the original A
        self.assertNotEqual(new_b.depends_on_id, self.step_a.id)

    # --- T3 list fields are independent copies ---------------------------
    def test_safety_permits_and_ppe_copied_as_independent_lists(self):
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'Variante listas'})
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)

        new_proc = MaintenanceProcedure.objects.get(id=response.data['id'])
        self.assertEqual(
            new_proc.safety_permits,
            ['Bloqueo y etiquetado', 'Trabajo en altura'],
        )
        self.assertEqual(
            new_proc.required_ppe, ['Casco', 'Lentes', 'Guantes'],
        )

        # Mutating the source list must not affect the duplicate.
        self.source.safety_permits.append('Espacio confinado')
        self.source.save(update_fields=['safety_permits'])
        new_proc.refresh_from_db()
        self.assertNotIn('Espacio confinado', new_proc.safety_permits)

    # --- T4 / T5 permission denied --------------------------------------
    def test_technician_cannot_duplicate(self):
        self.client.force_authenticate(self.technician)
        response = self._post_duplicate(self.source, {'name': 'X'})
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_duplicate(self):
        self.client.force_authenticate(self.viewer)
        response = self._post_duplicate(self.source, {'name': 'X'})
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)

    # --- T6 multi-tenant isolation --------------------------------------
    def test_other_tenant_procedure_returns_404(self):
        other_proc = MaintenanceProcedure.objects.create(
            company=self.other_company,
            name='Other Proc',
            estimated_duration_minutes=30,
        )
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(other_proc, {'name': 'Cross tenant'})
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    # --- T7-T9 name validation ------------------------------------------
    def test_empty_name_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': ''})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)

    def test_short_name_rejected_min_length(self):
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'AB'})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)

    def test_long_name_rejected_max_length(self):
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'X' * 201})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)

    # --- T10 / T11 per-tenant uniqueness ---------------------------------
    def test_duplicate_name_in_same_tenant_rejected(self):
        MaintenanceProcedure.objects.create(
            company=self.company,
            name='Ya existe',
            estimated_duration_minutes=30,
        )
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'Ya existe'})
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)

    def test_same_name_allowed_in_different_tenant(self):
        # Tenant B already has a "Variante" — tenant A planner can still
        # duplicate as "Variante" because uniqueness is per-tenant.
        MaintenanceProcedure.objects.create(
            company=self.other_company,
            name='Variante',
            estimated_duration_minutes=15,
        )
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'Variante'})
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )

    # --- T12 audit log entry --------------------------------------------
    def test_audit_log_records_source_procedure_id(self):
        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(
            self.source, {'name': 'Variante con audit'},
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)

        entry = AuditLog.objects.filter(
            entity_type='MaintenanceProcedure',
            entity_id=response.data['id'],
            action='CREATE',
        ).order_by('-created_at').first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.changes['duplicated_from'], str(self.source.id))
        self.assertEqual(
            entry.changes['duplicated_from_name'], self.source.name,
        )
        self.assertEqual(entry.user, self.planner)
        self.assertEqual(entry.company_id, self.company.id)

    # --- T13 source untouched -------------------------------------------
    def test_source_procedure_unchanged_after_duplicate(self):
        before_step_count = self.source.checklist_items.count()
        before_specialties = set(
            self.source.required_specialties.values_list('id', flat=True),
        )
        before_safety = list(self.source.safety_permits)
        before_version = self.source.version

        self.client.force_authenticate(self.planner)
        response = self._post_duplicate(self.source, {'name': 'Variante src'})
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)

        self.source.refresh_from_db()
        self.assertEqual(self.source.checklist_items.count(), before_step_count)
        self.assertEqual(
            set(self.source.required_specialties.values_list('id', flat=True)),
            before_specialties,
        )
        self.assertEqual(self.source.safety_permits, before_safety)
        self.assertEqual(self.source.version, before_version)


class MaintenanceProcedureUsageIndicatorTests(APITestCase):
    """Phase 2 Bloque 2.A.5 — used_in_plans_count + used_in_plans on
    GET /maintenance-procedures/<id>/.

    Surfaces the M2M Plan↔Procedure association introduced in 2.A.1
    so the planner can see, before editing or deleting a procedure,
    how many maintenance plans are using it.
    """

    def setUp(self):
        self.company = Company.objects.create(name='Use Co', code='USECO')
        self.other_company = Company.objects.create(
            name='Other Use', code='OUSE',
        )

        self.division = Division.objects.create(
            company=self.company, name='Div', code='DIV',
        )
        other_div = Division.objects.create(
            company=self.other_company, name='ODiv', code='ODV',
        )

        self.planner = User.objects.create_user(
            username='use_planner', password='secret-12345',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        self.other_planner = User.objects.create_user(
            username='other_use_planner', password='secret-12345',
            company=self.other_company, role=User.Role.PLANNER,
        )

        self.plan_a = MaintenancePlan.objects.create(
            company=self.company, name='Plan A', code='USE-PA-001',
            maintenance_type='PM_TIME',
        )
        self.plan_b = MaintenancePlan.objects.create(
            company=self.company, name='Plan B', code='USE-PB-001',
            maintenance_type='PM_TIME',
        )
        self.other_plan = MaintenancePlan.objects.create(
            company=self.other_company, name='Other Plan',
            code='OUSE-OP-001', maintenance_type='PM_TIME',
        )

        self.proc_unused = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Procedimiento sin uso',
            estimated_duration_minutes=30,
        )
        self.proc_shared = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Procedimiento compartido',
            estimated_duration_minutes=45,
        )

    def _get_detail(self, procedure):
        return self.client.get(
            f'/api/v1/maintenance-procedures/{procedure.id}/',
        )

    def test_procedure_with_zero_plan_associations_returns_empty(self):
        self.client.force_authenticate(self.planner)
        response = self._get_detail(self.proc_unused)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data['used_in_plans_count'], 0)
        self.assertEqual(response.data['used_in_plans'], [])

    def test_procedure_with_two_plans_lists_both(self):
        # M2M: proc_shared reused by Plan A and Plan B.
        PlanProcedure.objects.create(
            plan=self.plan_a, procedure=self.proc_shared, order=1,
        )
        PlanProcedure.objects.create(
            plan=self.plan_b, procedure=self.proc_shared, order=2,
            frequency_override={'interval_days': 14},
        )
        self.client.force_authenticate(self.planner)
        response = self._get_detail(self.proc_shared)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data['used_in_plans_count'], 2)
        self.assertEqual(len(response.data['used_in_plans']), 2)

        names = {p['name'] for p in response.data['used_in_plans']}
        self.assertSetEqual(names, {'Plan A', 'Plan B'})

        # Order + frequency_override are exposed for the UI.
        plan_b_entry = next(
            p for p in response.data['used_in_plans'] if p['name'] == 'Plan B'
        )
        self.assertEqual(plan_b_entry['code'], 'USE-PB-001')
        self.assertEqual(plan_b_entry['order'], 2)
        self.assertEqual(
            plan_b_entry['frequency_override'], {'interval_days': 14},
        )

    def test_indicator_does_not_leak_other_tenant_plans(self):
        # Even if a malformed PlanProcedure pointed to a cross-tenant
        # plan (it cannot today because of FK + audit + serializer
        # validation, but defense-in-depth): the read endpoint applies
        # the company filter on the procedure itself, so a planner of
        # tenant B cannot retrieve tenant A's procedure to begin with.
        self.client.force_authenticate(self.other_planner)
        response = self._get_detail(self.proc_shared)
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# Phase 2 Bloque 2.A.6.a — direct ``company`` FK on MaintenanceProcedure
# ---------------------------------------------------------------------------

class MaintenanceProcedureCompanyFKTests(TestCase):
    """Direct ``company`` FK on ``MaintenanceProcedure`` (added in 2.A.6.a).

    Cubre los comportamientos del modelo en su estado final post-2.A.6.c:
    la columna ``company`` es la única scoping FK (la legacy ``plan``
    fue eliminada por migración 0016), la NOT NULL constraint
    instalada por 0013 sigue activa, y el reverse manager
    ``Company.maintenance_procedures`` queda intacto.
    """

    def setUp(self):
        self.company_a = Company.objects.create(
            name='Tenant A', code='PROC-CMPA',
        )

    def test_company_not_null_constraint_enforced(self):
        # Sin ``company`` explícito, ``bulk_create`` (que skipea save())
        # expone la NOT NULL constraint a nivel DB.
        from django.db import IntegrityError
        proc = MaintenanceProcedure(
            name='No-company proc',
            estimated_duration_minutes=10,
        )
        with self.assertRaises(IntegrityError):
            MaintenanceProcedure.objects.bulk_create([proc])

    def test_company_reverse_accessor(self):
        proc = MaintenanceProcedure.objects.create(
            company=self.company_a,
            name='Reverse-accessor proc',
            estimated_duration_minutes=10,
        )
        # ``Company.maintenance_procedures`` es el reverse manager
        # introducido por el FK (related_name pluraliza el modelo —
        # misma convención que ``failure_codes``, ``maintenance_plans``,
        # ``work_orders``).
        ids = set(
            self.company_a.maintenance_procedures.values_list('id', flat=True)
        )
        self.assertEqual(ids, {proc.id})


class MaintenanceProcedureCompanyBackfillTests(TestCase):
    """Direct invocation tests for migration 0012's backfill function.

    Tras 2.A.6.c (migración 0016) el field ``MaintenanceProcedure.plan``
    ya no existe en el modelo Python, así que el estado pre-0012 se
    simula con ``MagicMock``. El test ``test_backfill_aborts_on_orphan_plan``
    cubre el camino positivo (orphan + RuntimeError) — el camino no-op
    sobre el modelo real fue removido en 2.A.6.c porque la query
    histórica ``filter(plan__isnull=True)`` ya no resuelve.
    """

    @staticmethod
    def _load_backfill_function():
        # Migration filenames start with a digit so they are not
        # importable via the regular ``import`` statement; load via
        # Django's MigrationLoader instead, which reaches into the
        # disk migrations and exposes the ``RunPython.code`` callable.
        from django.db import connection
        from django.db.migrations.loader import MigrationLoader
        loader = MigrationLoader(connection)
        migration = loader.disk_migrations[
            ('maintenance', '0012_procedure_company_data')
        ]
        return migration.operations[0].code

    def test_backfill_aborts_on_orphan_plan(self):
        # Orphan procedures (``plan_id=NULL``) cannot exist in the
        # current schema, but the defensive abort exists for future
        # schema changes that might allow them. The mocked apps
        # registry simulates one orphan row to prove the abort fires
        # with the offending id surfaced in the error message.
        from unittest.mock import MagicMock
        backfill = self._load_backfill_function()

        orphan_uuid = '00000000-0000-0000-0000-deadbeefcafe'
        fake_apps = MagicMock()
        fake_qs = MagicMock()
        fake_qs.values_list.return_value = [orphan_uuid]
        fake_model = MagicMock()
        fake_model.objects.filter.return_value = fake_qs
        fake_apps.get_model.return_value = fake_model

        with self.assertRaises(RuntimeError) as ctx:
            backfill(fake_apps, schema_editor=None)
        self.assertIn(orphan_uuid, str(ctx.exception))
        self.assertIn('plan_id=NULL', str(ctx.exception))


# ---------------------------------------------------------------------------
# Phase 2 Bloque 2.A.6.b — POST /maintenance-procedures/ sin plan +
# rechazo de plan en body + scoping multi-tenant via company directo
# ---------------------------------------------------------------------------

class MaintenanceProcedureWriteSerializer26bTests(APITestCase):
    """Phase 2 Bloque 2.A.6.b — el WriteSerializer ya no acepta ``plan``.

    Cubre los tres comportamientos que el bloque introdujo:
    - POST sin ``plan`` → 201, ``company`` poblado vía ``perform_create``,
      ``PlanProcedure`` count == 0.
    - POST con ``plan`` en body → 400 con el mensaje del 2.A.6.b.
    - Multi-tenant: PLANNER de tenant A no ve procedures del tenant B
      (vía ``company=`` directo, no ``plan__company=``).
    """

    def setUp(self):
        self.company_a = Company.objects.create(
            name='WS Tenant A', code='WS-CMPA',
        )
        self.company_b = Company.objects.create(
            name='WS Tenant B', code='WS-CMPB',
        )
        self.division_a = Division.objects.create(
            company=self.company_a, name='Div A', code='WSA-D',
        )
        self.planner_a = User.objects.create_user(
            username='ws_planner_a', password='secret-12345',
            company=self.company_a, division=self.division_a,
            role=User.Role.PLANNER,
        )
        self.planner_b = User.objects.create_user(
            username='ws_planner_b', password='secret-12345',
            company=self.company_b, role=User.Role.PLANNER,
        )

    def test_post_sin_plan_returns_201_y_company_poblado(self):
        # Bloque 2.A.6.b — un PLANNER puede crear un procedure sin
        # asociarlo a un plan; el procedure nace huérfano (company
        # FK directo, sin PlanProcedure entries). El endpoint
        # plan↔procedure attach (2.A.7) lo asociará después.
        self.client.force_authenticate(self.planner_a)
        response = self.client.post(
            '/api/v1/maintenance-procedures/',
            {
                'name': 'Procedure standalone',
                'estimated_duration_minutes': 30,
            },
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_201_CREATED,
            response.data,
        )
        proc = MaintenanceProcedure.objects.get(id=response.data['id'])
        self.assertEqual(proc.company_id, self.company_a.id)
        # Post-2.A.6.c el FK ``plan`` ya no existe; un POST sin plan
        # crea un procedure standalone (M2M PlanProcedure vacío).
        self.assertEqual(proc.plan_procedures.count(), 0)

    def test_post_con_plan_en_body_returns_400(self):
        # Aunque el field no esté en el serializer, el cliente que
        # mande ``plan`` recibe 400 (no silent-ignore). Mensaje
        # exacto del prompt 2.A.6.b.
        self.client.force_authenticate(self.planner_a)
        # Plan del mismo tenant para descartar que el rechazo venga
        # del scope multi-tenant en lugar del 400 de plan.
        plan = MaintenancePlan.objects.create(
            company=self.company_a, name='Plan WS',
            code='WS-PLAN-1', maintenance_type='PM_TIME',
        )
        response = self.client.post(
            '/api/v1/maintenance-procedures/',
            {
                'name': 'Con plan en body',
                'plan': str(plan.id),
                'estimated_duration_minutes': 20,
            },
            format='json',
        )
        self.assertEqual(
            response.status_code, http_status.HTTP_400_BAD_REQUEST,
            response.data,
        )
        self.assertIn('plan', response.data)
        msg = response.data['plan']
        if isinstance(msg, list):
            msg = msg[0]
        self.assertIn(
            'Este campo no se acepta en POST '
            '/maintenance-procedures/.',
            str(msg),
        )
        self.assertIn('plan↔procedure', str(msg))

    def test_planner_de_otro_tenant_no_ve_el_procedure(self):
        # Multi-tenant: un procedure creado por planner A no aparece
        # en el queryset de planner B. La scoping se resuelve via
        # ``company=`` directo (Bloque 2.A.6.b), no ``plan__company=``.
        self.client.force_authenticate(self.planner_a)
        create_resp = self.client.post(
            '/api/v1/maintenance-procedures/',
            {
                'name': 'Solo tenant A',
                'estimated_duration_minutes': 10,
            },
            format='json',
        )
        self.assertEqual(
            create_resp.status_code, http_status.HTTP_201_CREATED,
            create_resp.data,
        )
        proc_id = create_resp.data['id']

        self.client.force_authenticate(self.planner_b)
        list_resp = self.client.get('/api/v1/maintenance-procedures/')
        self.assertEqual(list_resp.status_code, http_status.HTTP_200_OK)
        # ``data`` es paginated dict (``{'count', 'next', 'previous',
        # 'results': [...]}``) o lista plana según config — el
        # fallback ``list_resp.data`` que tenía iteraba el dict como
        # secuencia y rompía con TypeError cuando results==[].
        body = list_resp.data
        results = body['results'] if isinstance(body, dict) and 'results' in body else body
        ids = {p['id'] for p in results}
        self.assertNotIn(proc_id, ids)

        detail_resp = self.client.get(
            f'/api/v1/maintenance-procedures/{proc_id}/',
        )
        self.assertEqual(
            detail_resp.status_code, http_status.HTTP_404_NOT_FOUND,
        )


# ---------------------------------------------------------------------------
# Phase 2 Bloque 2.A.6.c.1/2 — verify + backfill (migraciones 0015/0016)
# ---------------------------------------------------------------------------

class PlanProcedureIntegrityVerifyMigrationTests(TestCase):
    """Direct invocation tests for migration 0015's verify function.

    Guard rail que precedía al drop destructivo de la FK
    ``MaintenanceProcedure.plan`` en 0016. Tras ese drop, el field
    ``plan`` ya no existe en el modelo Python — los tests usan
    ``MagicMock`` para simular el estado pre-drop (mismo patrón que
    ``MaintenanceProcedureCompanyBackfillTests``).
    """

    @staticmethod
    def _load_verify_function():
        from django.db import connection
        from django.db.migrations.loader import MigrationLoader
        loader = MigrationLoader(connection)
        migration = loader.disk_migrations[
            ('maintenance', '0015_verify_planprocedure_integrity')
        ]
        return migration.operations[0].code

    def _make_fake_apps(self, procedures, planprocedure_keys):
        """Build a fake apps registry that simulates the pre-drop state.

        ``procedures`` — iterable de ``SimpleNamespace`` con ``id``,
        ``name``, ``plan_id``.
        ``planprocedure_keys`` — set de tuplas ``(plan_id, procedure_id)``
        que existen en la tabla through.
        """
        from unittest.mock import MagicMock

        proc_qs = MagicMock()
        proc_qs.iterator.return_value = iter(procedures)
        proc_qs.count.return_value = len(procedures)
        procedure_model = MagicMock()
        procedure_model.objects.filter.return_value = proc_qs

        def planprocedure_filter(**kwargs):
            key = (kwargs.get('plan_id'), kwargs.get('procedure_id'))
            qs = MagicMock()
            qs.exists.return_value = key in planprocedure_keys
            return qs

        planprocedure_model = MagicMock()
        planprocedure_model.objects.filter.side_effect = planprocedure_filter

        fake_apps = MagicMock()
        fake_apps.get_model.side_effect = lambda app, model: {
            'MaintenanceProcedure': procedure_model,
            'PlanProcedure': planprocedure_model,
        }[model]
        return fake_apps

    def test_no_op_when_db_is_consistent(self):
        # Procedure con plan_id que tiene su PlanProcedure asociado:
        # la verify completa sin error.
        proc = SimpleNamespace(
            id='proc-1', name='Procedimiento consistente', plan_id='plan-1',
        )
        fake_apps = self._make_fake_apps(
            procedures=[proc],
            planprocedure_keys={('plan-1', 'proc-1')},
        )
        verify = self._load_verify_function()
        verify(fake_apps, schema_editor=None)

    def test_no_op_when_no_procedures_have_legacy_plan(self):
        # 0 procedures con plan_id (todos standalone post-2.A.6.b):
        # la verify itera 0 rows y completa sin error.
        fake_apps = self._make_fake_apps(
            procedures=[], planprocedure_keys=set(),
        )
        verify = self._load_verify_function()
        verify(fake_apps, schema_editor=None)

    def test_aborts_on_orphan_procedure(self):
        # Procedure con plan_id pero SIN PlanProcedure correspondiente:
        # RuntimeError con el procedure_id en el mensaje.
        orphan = SimpleNamespace(
            id='proc-orphan-deadbeef',
            name='Procedimiento huérfano',
            plan_id='plan-1',
        )
        fake_apps = self._make_fake_apps(
            procedures=[orphan], planprocedure_keys=set(),
        )
        verify = self._load_verify_function()
        with self.assertRaises(RuntimeError) as ctx:
            verify(fake_apps, schema_editor=None)
        self.assertIn('proc-orphan-deadbeef', str(ctx.exception))
        self.assertIn('sin registro en PlanProcedure', str(ctx.exception))


class PlanProcedureBackfillMigrationTests(TestCase):
    """Direct invocation tests for migration 0016's defensive backfill.

    Mismo enfoque MagicMock — el backfill itera procedures con
    ``plan_id NOT NULL`` y crea el PlanProcedure faltante. Tras la
    migración el field ``plan`` no existe en el modelo Python, así
    que el estado pre-backfill se simula.
    """

    @staticmethod
    def _load_backfill_function():
        from django.db import connection
        from django.db.migrations.loader import MigrationLoader
        loader = MigrationLoader(connection)
        migration = loader.disk_migrations[
            ('maintenance', '0016_drop_procedure_plan_fk_and_rename_m2m')
        ]
        # operations[0] es el RunPython del backfill.
        return migration.operations[0].code

    def _make_fake_apps(self, procedures, existing_keys):
        from unittest.mock import MagicMock

        proc_qs = MagicMock()
        proc_qs.iterator.return_value = iter(procedures)
        procedure_model = MagicMock()
        procedure_model.objects.filter.return_value = proc_qs

        # PlanProcedure stub: aggregate(Max('order')) y get_or_create.
        self.created_keys = []

        def planprocedure_filter(**kwargs):
            qs = MagicMock()
            # Max('order') sobre la tabla simulada (todos los rows existentes).
            existing_orders = [
                k_order for (p, _, k_order) in existing_keys
                if p == kwargs.get('plan_id')
            ]
            qs.aggregate.return_value = {
                'order__max': max(existing_orders) if existing_orders else None,
            }
            return qs

        def planprocedure_get_or_create(**kwargs):
            key = (kwargs.get('plan_id'), kwargs.get('procedure_id'))
            already = any(
                p == key[0] and pr == key[1]
                for (p, pr, _o) in existing_keys
            )
            if already:
                return (MagicMock(), False)
            self.created_keys.append(key)
            return (MagicMock(), True)

        planprocedure_model = MagicMock()
        planprocedure_model.objects.filter.side_effect = planprocedure_filter
        planprocedure_model.objects.get_or_create.side_effect = (
            planprocedure_get_or_create
        )

        fake_apps = MagicMock()
        fake_apps.get_model.side_effect = lambda app, model: {
            'MaintenanceProcedure': procedure_model,
            'PlanProcedure': planprocedure_model,
        }[model]
        return fake_apps

    def test_backfill_no_op_when_consistent(self):
        # Todos los procedures ya tienen su PlanProcedure: 0 creates.
        proc = SimpleNamespace(
            id='proc-1', name='Procedimiento consistente', plan_id='plan-1',
        )
        fake_apps = self._make_fake_apps(
            procedures=[proc],
            existing_keys={('plan-1', 'proc-1', 0)},
        )
        backfill = self._load_backfill_function()
        backfill(fake_apps, schema_editor=None)
        self.assertEqual(self.created_keys, [])

    def test_backfill_creates_missing_planprocedure(self):
        # Procedure orphan: el backfill crea el PlanProcedure faltante
        # antes de que 0016 dropee el field plan.
        orphan = SimpleNamespace(
            id='proc-orphan', name='Procedimiento huérfano',
            plan_id='plan-1',
        )
        fake_apps = self._make_fake_apps(
            procedures=[orphan], existing_keys=set(),
        )
        backfill = self._load_backfill_function()
        backfill(fake_apps, schema_editor=None)
        self.assertEqual(self.created_keys, [('plan-1', 'proc-orphan')])


class MaintenanceProcedureRenamedM2MTests(TestCase):
    """Phase 2 Bloque 2.A.6.c.2 — verifica el estado del modelo tras
    la migración 0016: M2M renamed (``procedures_link`` → ``procedures``),
    related_name reverso ``plan_procedures`` intacto, ``Meta.ordering``
    aplicado.
    """

    def setUp(self):
        self.company = Company.objects.create(
            name='Rename Co', code='RNM-CMP',
        )
        self.plan = MaintenancePlan.objects.create(
            company=self.company, name='Plan rename',
            code='RNM-PLAN-1', maintenance_type='PM_TIME',
        )
        self.proc_zebra = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Zebra inspection',
            estimated_duration_minutes=10,
        )
        self.proc_alpha = MaintenanceProcedure.objects.create(
            company=self.company,
            name='Alpha inspection',
            estimated_duration_minutes=15,
        )

    def test_plan_procedures_m2m_after_rename(self):
        # ``plan.procedures`` (post-rename) devuelve los procedures
        # asociados via PlanProcedure.
        PlanProcedure.objects.create(
            plan=self.plan, procedure=self.proc_zebra, order=1,
        )
        self.assertIn(self.proc_zebra, list(self.plan.procedures.all()))
        # ``procedure.plans`` (reverse del M2M) también funciona.
        self.assertIn(self.plan, list(self.proc_zebra.plans.all()))

    def test_plan_procedures_m2m_add(self):
        # El M2M es escribible vía ``add()`` — Django crea el
        # PlanProcedure intermedio con order/frequency_override default.
        self.plan.procedures.add(self.proc_alpha)
        self.assertEqual(self.plan.procedures.count(), 1)
        # El through-row existe.
        self.assertTrue(
            PlanProcedure.objects.filter(
                plan=self.plan, procedure=self.proc_alpha,
            ).exists(),
        )

    def test_plan_procedures_reverse_related_intact(self):
        # ``procedure.plan_procedures`` (related_name del PlanProcedure
        # FK reverse, no del M2M) sigue siendo el accessor a las
        # through-rows con order y frequency_override.
        link = PlanProcedure.objects.create(
            plan=self.plan, procedure=self.proc_zebra,
            order=7, frequency_override={'interval_days': 30},
        )
        rows = list(self.proc_zebra.plan_procedures.all())
        self.assertEqual(rows, [link])
        self.assertEqual(rows[0].order, 7)
        self.assertEqual(rows[0].frequency_override, {'interval_days': 30})

    def test_meta_ordering_by_name(self):
        # ``Meta.ordering = ['name']`` aplicado en 0016: el queryset
        # default devuelve los procedures alfabéticamente, eliminando
        # la ``UnorderedObjectListWarning`` que detectó la deuda.
        names = list(
            MaintenanceProcedure.objects.filter(
                company=self.company,
            ).values_list('name', flat=True),
        )
        self.assertEqual(names, sorted(names))
        # Concretamente: alpha antes que zebra.
        self.assertEqual(names[0], 'Alpha inspection')
        self.assertEqual(names[-1], 'Zebra inspection')
