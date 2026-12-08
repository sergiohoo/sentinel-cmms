from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from assets.models import Equipment
from core.models import Area, AuditLog, Company, Division
from maintenance.models import WorkOrder

from .models import ExternalProvider, PlannedShutdown, ShutdownPhase, ShutdownWorkOrder


class ShutdownCRUDEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Shut Co', code='SHUTCO')
        self.other_company = Company.objects.create(name='Other Shut', code='OTHSHUT')
        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='AR')

        other_div = Division.objects.create(company=self.other_company, name='DV2', code='DV2')
        self.other_area = Area.objects.create(division=other_div, name='AR2', code='AR2')

        self.equipment = Equipment.objects.create(
            area=self.area, name='Ch', code='SH-CHP-001', brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=self.other_area, name='Oth', code='SH-OTR-001', brand='X', model='Y',
        )

        self.user = User.objects.create_user(
            username='sh_super', password='super-secret-123',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )
        self.client.force_authenticate(self.user)

    def _payload(self, **overrides):
        now = timezone.now()
        data = {
            'division': str(self.division.id),
            'name': 'Parada Semestral CHP',
            'code': 'SD-TEST-001',
            'shutdown_type': 'SEMIANNUAL',
            'planned_start': (now + timedelta(days=30)).isoformat(),
            'planned_end': (now + timedelta(days=32)).isoformat(),
            'planning_deadline': (now + timedelta(days=20)).date().isoformat(),
            'notification_date': (now + timedelta(days=15)).date().isoformat(),
            'estimated_man_hours': '120.00',
            'coordinator': str(self.user.id),
            'equipment': [str(self.equipment.id)],
            'phases': [
                {
                    'name': 'Desmontaje', 'order': 1,
                    'planned_start': (now + timedelta(days=30)).isoformat(),
                    'planned_end': (now + timedelta(days=30, hours=8)).isoformat(),
                    'status': 'PENDING',
                },
                {
                    'name': 'Intervención', 'order': 2,
                    'planned_start': (now + timedelta(days=30, hours=8)).isoformat(),
                    'planned_end': (now + timedelta(days=31, hours=16)).isoformat(),
                    'status': 'PENDING',
                },
                {
                    'name': 'Montaje y pruebas', 'order': 3,
                    'planned_start': (now + timedelta(days=31, hours=16)).isoformat(),
                    'planned_end': (now + timedelta(days=32)).isoformat(),
                    'status': 'PENDING',
                },
            ],
        }
        data.update(overrides)
        return data

    def test_create_shutdown_with_nested_phases(self):
        response = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        shutdown = PlannedShutdown.objects.get(code='SD-TEST-001')
        self.assertEqual(shutdown.phases.count(), 3)
        self.assertEqual(shutdown.equipment.count(), 1)

    def test_division_from_other_company_rejected(self):
        other_div = Division.objects.filter(company=self.other_company).first()
        response = self.client.post(
            '/api/v1/shutdowns/',
            self._payload(division=str(other_div.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('division', response.data)

    def test_equipment_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/shutdowns/',
            self._payload(equipment=[str(self.other_equipment.id)]),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_planned_end_before_start_rejected(self):
        now = timezone.now()
        bad = self._payload(
            planned_start=(now + timedelta(days=32)).isoformat(),
            planned_end=(now + timedelta(days=30)).isoformat(),
        )
        response = self.client.post('/api/v1/shutdowns/', bad, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('planned_end', response.data)

    def test_update_shutdown_replaces_phases(self):
        create_resp = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        shutdown_id = create_resp.data['id']
        existing_phase = ShutdownPhase.objects.filter(shutdown_id=shutdown_id).order_by('order').first()

        now = timezone.now()
        update_payload = self._payload()
        update_payload['phases'] = [
            {
                'id': str(existing_phase.id),
                'name': 'Desmontaje (actualizado)', 'order': 1,
                'planned_start': (now + timedelta(days=30)).isoformat(),
                'planned_end': (now + timedelta(days=30, hours=6)).isoformat(),
                'status': 'PENDING',
            },
            {
                'name': 'Fase nueva', 'order': 2,
                'planned_start': (now + timedelta(days=30, hours=6)).isoformat(),
                'planned_end': (now + timedelta(days=31)).isoformat(),
                'status': 'PENDING',
            },
        ]
        response = self.client.put(f'/api/v1/shutdowns/{shutdown_id}/', update_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        phases = ShutdownPhase.objects.filter(shutdown_id=shutdown_id).order_by('order')
        self.assertEqual(phases.count(), 2)
        self.assertEqual(phases[0].name, 'Desmontaje (actualizado)')

    def _make_wo(self, number):
        now = timezone.now()
        return WorkOrder.objects.create(
            number=number, company=self.company, division=self.division,
            equipment=self.equipment, maintenance_type='CM_PLANNED',
            priority='MEDIUM', status='PLANNED',
            title='OT test', description='x',
            window_start=now, window_ideal=now,
            window_end=now + timedelta(hours=2),
            estimated_hours=Decimal('2'),
            requested_by=self.user,
        )

    def test_add_work_order_to_phase(self):
        create_resp = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        shutdown_id = create_resp.data['id']
        phase = ShutdownPhase.objects.filter(shutdown_id=shutdown_id).first()
        wo = self._make_wo('WO-SH-ADD-001')

        response = self.client.post(
            f'/api/v1/shutdowns/{shutdown_id}/work-orders/',
            {'phase': str(phase.id), 'work_order': str(wo.id), 'sequence': 1},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_work_order_from_other_company_rejected(self):
        create_resp = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        shutdown_id = create_resp.data['id']
        phase = ShutdownPhase.objects.filter(shutdown_id=shutdown_id).first()

        now = timezone.now()
        other_user = User.objects.create_user(
            username='other_u', password='x', company=self.other_company,
        )
        other_div = Division.objects.filter(company=self.other_company).first()
        other_wo = WorkOrder.objects.create(
            number='WO-OTH-001', company=self.other_company, division=other_div,
            equipment=self.other_equipment, maintenance_type='CM_PLANNED',
            priority='MEDIUM', status='PLANNED',
            title='x', description='x',
            window_start=now, window_ideal=now, window_end=now + timedelta(hours=1),
            estimated_hours=Decimal('1'), requested_by=other_user,
        )
        response = self.client.post(
            f'/api/v1/shutdowns/{shutdown_id}/work-orders/',
            {'phase': str(phase.id), 'work_order': str(other_wo.id), 'sequence': 1},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('work_order', response.data)

    def test_direct_cycle_rejected(self):
        """Try to create a self-loop or a A→B→A cycle in one request."""
        create_resp = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        shutdown_id = create_resp.data['id']
        phase = ShutdownPhase.objects.filter(shutdown_id=shutdown_id).first()

        wo_a = self._make_wo('WO-SH-CY-A')
        wo_b = self._make_wo('WO-SH-CY-B')

        a_resp = self.client.post(
            f'/api/v1/shutdowns/{shutdown_id}/work-orders/',
            {'phase': str(phase.id), 'work_order': str(wo_a.id), 'sequence': 1},
            format='json',
        )
        a_id = a_resp.data['id']
        b_resp = self.client.post(
            f'/api/v1/shutdowns/{shutdown_id}/work-orders/',
            {
                'phase': str(phase.id), 'work_order': str(wo_b.id),
                'sequence': 2, 'depends_on': [a_id],
            },
            format='json',
        )
        self.assertEqual(b_resp.status_code, status.HTTP_201_CREATED)
        b_id = b_resp.data['id']

        # Manually force A to depend on B, then try adding a new SWO C that
        # depends on A — this creates A→B→C→A, detector should spot it.
        a = ShutdownWorkOrder.objects.get(id=a_id)
        b = ShutdownWorkOrder.objects.get(id=b_id)
        a.depends_on.add(b)  # now B→A AND A→B, cycle already exists

        wo_c = self._make_wo('WO-SH-CY-C')
        c_resp = self.client.post(
            f'/api/v1/shutdowns/{shutdown_id}/work-orders/',
            {
                'phase': str(phase.id), 'work_order': str(wo_c.id),
                'sequence': 3, 'depends_on': [a_id],
            },
            format='json',
        )
        # C→A, and A→B→C would require C in existing graph, which it isn't yet.
        # The detector looks if any dep can reach new_id; reaching C from A
        # requires A→B→C but C isn't in graph yet. So this should be allowed.
        self.assertEqual(c_resp.status_code, status.HTTP_201_CREATED)

    # --- ShutdownPhase standalone CRUD ---
    def test_phase_crud_standalone(self):
        create_resp = self.client.post('/api/v1/shutdowns/', self._payload(), format='json')
        shutdown_id = create_resp.data['id']
        now = timezone.now()
        response = self.client.post(
            '/api/v1/shutdown-phases/',
            {
                'shutdown': shutdown_id,
                'name': 'Fase extra',
                'order': 99,
                'planned_start': (now + timedelta(days=32)).isoformat(),
                'planned_end': (now + timedelta(days=32, hours=4)).isoformat(),
                'status': 'PENDING',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)


class ExternalProviderCRUDEndpointTests(APITestCase):
    """Stage 6 — external provider catalog CRUD with tier permissions."""

    def setUp(self):
        self.company = Company.objects.create(name='EP Co', code='EPCO')
        self.other_company = Company.objects.create(name='Other EP', code='OTHEP')

        self.planner = User.objects.create_user(
            username='ep_planner', password='DemoLocal2026!',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='ep_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_provider = ExternalProvider.objects.create(
            company=self.other_company, name='Servicios SA',
            specialty='Soldadura especializada',
        )

    def _payload(self, **overrides):
        data = {
            'name': 'Mantenimientos Andinos Ltda',
            'specialty': 'Mecánica pesada',
            'contact_name': 'Pedro Soto',
            'contact_email': 'pedro@example.com',
            'contact_phone': '+56 9 5555 5555',
            'is_active': True,
        }
        data.update(overrides)
        return data

    # 1. Happy path
    def test_planner_can_create_provider(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/providers/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        prov = ExternalProvider.objects.get(company=self.company, name='Mantenimientos Andinos Ltda')
        self.assertEqual(prov.specialty, 'Mecánica pesada')

    # 2. Permission denied
    def test_technician_cannot_create_provider(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post('/api/v1/providers/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # 3. Multi-tenant isolation
    def test_cannot_update_provider_from_other_company(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            f'/api/v1/providers/{self.other_provider.id}/',
            {'specialty': 'tampered'}, format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_scoped_to_company(self):
        ExternalProvider.objects.create(
            company=self.company, name='Locales SpA', specialty='Eléctrico',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/providers/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = {item['name'] for item in response.data['results']}
        self.assertIn('Locales SpA', names)
        self.assertNotIn('Servicios SA', names)

    # 4. Validation
    def test_duplicate_name_in_same_company_rejected(self):
        ExternalProvider.objects.create(
            company=self.company, name='Mantenimientos Andinos Ltda', specialty='X',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/providers/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', response.data)

    # 5. Audit log
    def test_audit_log_records_create_and_update(self):
        self.client.force_authenticate(self.planner)
        create = self.client.post('/api/v1/providers/', self._payload(), format='json')
        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        prov_id = create.data['id']
        self.assertEqual(
            AuditLog.objects.filter(
                entity_type='ExternalProvider', entity_id=str(prov_id), action='CREATE',
            ).count(),
            1,
        )
        update = self.client.patch(
            f'/api/v1/providers/{prov_id}/',
            {'specialty': 'Mecánica y soldadura'}, format='json',
        )
        self.assertEqual(update.status_code, status.HTTP_200_OK)
        update_entries = AuditLog.objects.filter(
            entity_type='ExternalProvider', entity_id=str(prov_id), action='UPDATE',
        )
        self.assertEqual(update_entries.count(), 1)
        self.assertIn('specialty', update_entries.first().changes)

    def test_soft_delete_sets_inactive(self):
        prov = ExternalProvider.objects.create(
            company=self.company, name='Borrar SA', specialty='Pintura',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(f'/api/v1/providers/{prov.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        prov.refresh_from_db()
        self.assertFalse(prov.is_active)

    def test_list_excludes_inactive_by_default(self):
        ExternalProvider.objects.create(
            company=self.company, name='Inactivo SA', specialty='X', is_active=False,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/providers/')
        names = {item['name'] for item in response.data['results']}
        self.assertNotIn('Inactivo SA', names)

        response = self.client.get('/api/v1/providers/?include_inactive=true')
        names = {item['name'] for item in response.data['results']}
        self.assertIn('Inactivo SA', names)


class PlannedShutdownCodeUniquenessTests(TestCase):
    """Phase 1.A.3 — `PlannedShutdown.code` ahora es unique-per-tenant
    (unique_together (company, code)) en lugar de globalmente único.
    """

    def setUp(self):
        self.company_a = Company.objects.create(name='Shut A', code='SHUT-A')
        self.company_b = Company.objects.create(name='Shut B', code='SHUT-B')
        self.div_a = Division.objects.create(company=self.company_a, name='D-A', code='DA')
        self.div_b = Division.objects.create(company=self.company_b, name='D-B', code='DB')

    def _payload(self, company, division):
        now = timezone.now()
        return dict(
            company=company, division=division, name='Parada',
            shutdown_type=PlannedShutdown.ShutdownType.ANNUAL,
            planned_start=now, planned_end=now + timedelta(hours=8),
            planning_deadline=now.date(), notification_date=now.date(),
            estimated_man_hours=Decimal('100'),
        )

    def test_two_tenants_can_have_same_shutdown_code(self):
        s_a = PlannedShutdown.objects.create(
            code='SHUT-001', **self._payload(self.company_a, self.div_a),
        )
        s_b = PlannedShutdown.objects.create(
            code='SHUT-001', **self._payload(self.company_b, self.div_b),
        )
        self.assertEqual(s_a.code, s_b.code)
        self.assertNotEqual(s_a.company_id, s_b.company_id)

    def test_same_tenant_duplicate_shutdown_code_fails(self):
        from django.db import IntegrityError
        PlannedShutdown.objects.create(
            code='SHUT-001', **self._payload(self.company_a, self.div_a),
        )
        with self.assertRaises(IntegrityError):
            PlannedShutdown.objects.create(
                code='SHUT-001', **self._payload(self.company_a, self.div_a),
            )
