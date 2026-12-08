from decimal import Decimal

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from assets.models import Equipment
from core.models import Area, AuditLog, Company, Division

from .models import (
    LubricantCatalog,
    LubricationPoint,
    LubricationRoute,
    LubricationRoutePoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)


class LubricationCRUDEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Lub Co', code='LUBCO')
        self.other_company = Company.objects.create(name='Other Lub', code='OTHLUB')
        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='AR')

        other_div = Division.objects.create(company=self.other_company, name='Div2', code='DV2')
        self.other_area = Area.objects.create(division=other_div, name='Area2', code='AR2')

        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba', code='LUB-BOMB-001', brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=self.other_area, name='Otra', code='LUB-OTR-001', brand='X', model='Y',
        )

        self.user = User.objects.create_user(
            username='lub_super', password='super-secret-123',
            company=self.company, role=User.Role.SUPERVISOR,
        )
        self.lubricant = LubricantCatalog.objects.create(
            company=self.company, name='Shell Omala S2 G220', brand='Shell',
            specification='ISO VG 220', lubricant_type='OIL', base_type='MINERAL',
            application='Reductores',
        )
        self.other_lubricant = LubricantCatalog.objects.create(
            company=self.other_company, name='Other lube', brand='Other',
            specification='X', lubricant_type='OIL', base_type='MINERAL',
            application='x',
        )
        self.client.force_authenticate(self.user)

    # --- LubricantCatalog ---
    def test_create_lubricant(self):
        response = self.client.post(
            '/api/v1/lubrication/lubricants/',
            {
                'name': 'Mobilgear 600 XP 220', 'brand': 'Mobil',
                'specification': 'ISO VG 220', 'lubricant_type': 'OIL',
                'base_type': 'SYNTHETIC', 'application': 'Reductores',
                'operating_temp_min': -20, 'operating_temp_max': 120,
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        lube = LubricantCatalog.objects.get(name='Mobilgear 600 XP 220')
        self.assertEqual(lube.company_id, self.company.id)

    def test_update_lubricant(self):
        response = self.client.patch(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/',
            {'operating_temp_max': 150},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_lubricants_scoped_to_company(self):
        response = self.client.get('/api/v1/lubrication/lubricants/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [item['name'] for item in response.data['results']]
        self.assertIn('Shell Omala S2 G220', names)
        self.assertNotIn('Other lube', names)

    # --- LubricationPoint ---
    def _point_payload(self, **overrides):
        data = {
            'equipment': str(self.equipment.id),
            'name': 'Rodamiento lado motor',
            'code': 'LP-001',
            'lubricant': str(self.lubricant.id),
            'method': 'GREASE_GUN_MANUAL',
            'quantity': '50.00',
            'quantity_unit': 'g',
            'frequency_type': 'WEEKLY',
            'frequency_days': 7,
            'requires_equipment_stopped': False,
            'is_active': True,
        }
        data.update(overrides)
        return data

    def test_create_lubrication_point(self):
        response = self.client.post('/api/v1/lubrication/points/', self._point_payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        point = LubricationPoint.objects.get(code='LP-001')
        self.assertEqual(point.equipment_id, self.equipment.id)

    def test_point_with_equipment_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/lubrication/points/',
            self._point_payload(equipment=str(self.other_equipment.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment', response.data)

    def test_point_with_lubricant_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/lubrication/points/',
            self._point_payload(lubricant=str(self.other_lubricant.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('lubricant', response.data)

    def test_duplicate_point_code_rejected(self):
        LubricationPoint.objects.create(
            equipment=self.equipment, name='x', code='LP-DUP',
            lubricant=self.lubricant, method='DRIP',
            quantity=Decimal('1'), quantity_unit='ml',
            frequency_type='DAILY',
        )
        response = self.client.post(
            '/api/v1/lubrication/points/',
            self._point_payload(code='LP-DUP'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    # --- LubricationRoute with nested points ---
    def test_create_route_with_points(self):
        # Create 2 points first
        p1 = LubricationPoint.objects.create(
            equipment=self.equipment, name='P1', code='LP-R1',
            lubricant=self.lubricant, method='GREASE_GUN_MANUAL',
            quantity=Decimal('10'), quantity_unit='g', frequency_type='WEEKLY',
        )
        p2 = LubricationPoint.objects.create(
            equipment=self.equipment, name='P2', code='LP-R2',
            lubricant=self.lubricant, method='OIL_BATH',
            quantity=Decimal('200'), quantity_unit='ml', frequency_type='WEEKLY',
        )
        response = self.client.post(
            '/api/v1/lubrication/routes/',
            {
                'division': str(self.division.id),
                'name': 'Ruta Chancado Semanal',
                'code': 'LR-WK-01',
                'frequency_type': 'WEEKLY',
                'estimated_duration_minutes': 60,
                'is_active': True,
                'route_points': [
                    {'point': str(p1.id), 'order': 1, 'special_instructions': 'Lado operador'},
                    {'point': str(p2.id), 'order': 2},
                ],
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        route = LubricationRoute.objects.get(code='LR-WK-01')
        self.assertEqual(route.route_points.count(), 2)

    def test_reorder_route_points(self):
        p1 = LubricationPoint.objects.create(
            equipment=self.equipment, name='P1', code='LP-REO1',
            lubricant=self.lubricant, method='DRIP',
            quantity=Decimal('1'), quantity_unit='ml', frequency_type='DAILY',
        )
        p2 = LubricationPoint.objects.create(
            equipment=self.equipment, name='P2', code='LP-REO2',
            lubricant=self.lubricant, method='DRIP',
            quantity=Decimal('1'), quantity_unit='ml', frequency_type='DAILY',
        )
        route = LubricationRoute.objects.create(
            division=self.division, name='R', code='LR-REO',
            frequency_type='DAILY', estimated_duration_minutes=30,
        )
        rp1 = LubricationRoutePoint.objects.create(route=route, point=p1, order=1)
        rp2 = LubricationRoutePoint.objects.create(route=route, point=p2, order=2)

        response = self.client.post(
            f'/api/v1/lubrication/routes/{route.id}/reorder/',
            {'items': [str(rp2.id), str(rp1.id)]},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rp1.refresh_from_db()
        rp2.refresh_from_db()
        self.assertEqual(rp1.order, 2)
        self.assertEqual(rp2.order, 1)


class OilAnalysisThresholdEndpointTests(APITestCase):
    """Contract tests for the oil analysis threshold endpoints (Stage 4).

    Covers the 5 mandatory scenarios (happy, permission denied, multi-tenant
    isolation, validation, audit) plus the cross-validation rules between
    warning and critical bands.
    """

    def setUp(self):
        self.company = Company.objects.create(name='OAT Co', code='OATCO')
        self.other_company = Company.objects.create(name='Other OAT', code='OTHOAT')
        self.division = Division.objects.create(company=self.company, name='Div', code='OATDIV')
        Area.objects.create(division=self.division, name='Area', code='OATAR')

        self.lubricant = LubricantCatalog.objects.create(
            company=self.company, name='Shell Omala S2 G220', brand='Shell',
            specification='ISO VG 220', lubricant_type='OIL', base_type='MINERAL',
            application='Reductores',
        )
        self.other_lubricant = LubricantCatalog.objects.create(
            company=self.other_company, name='Other lube', brand='Other',
            specification='X', lubricant_type='OIL', base_type='MINERAL',
            application='x',
        )

        self.planner = User.objects.create_user(
            username='oat_planner', password='DemoLocal2026!',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='oat_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_super = User.objects.create_user(
            username='oat_other_super', password='DemoLocal2026!',
            company=self.other_company, role=User.Role.SUPERINTENDENT,
        )

    def _valid_payload(self, **overrides):
        data = {
            'parameter': 'TAN',
            'warning_min': '0.50',
            'warning_max': '2.00',
            'critical_min': '0.30',
            'critical_max': '2.50',
            'unit': 'mgKOH/g',
        }
        data.update(overrides)
        return data

    # 1. Happy path ---------------------------------------------------------
    def test_planner_can_create_threshold_via_nested_endpoint(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        threshold = OilAnalysisThreshold.objects.get(parameter='TAN', lubricant=self.lubricant)
        self.assertEqual(str(threshold.lubricant_id), str(self.lubricant.id))
        self.assertEqual(threshold.unit, 'mgKOH/g')

    def test_list_thresholds_for_lubricant(self):
        OilAnalysisThreshold.objects.create(
            lubricant=self.lubricant, parameter='VISCOSITY_40',
            warning_max=Decimal('240'), critical_max=Decimal('260'), unit='cSt',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['parameter'], 'VISCOSITY_40')

    # 2. Permission denied --------------------------------------------------
    def test_technician_cannot_create_threshold(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(OilAnalysisThreshold.objects.filter(lubricant=self.lubricant).exists())

    def test_technician_cannot_create_via_flat_endpoint(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(
            '/api/v1/lubrication/oil-thresholds/',
            self._valid_payload(lubricant=str(self.lubricant.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # 3. Multi-tenant isolation --------------------------------------------
    def test_cannot_create_threshold_for_other_company_lubricant(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.other_lubricant.id}/thresholds/',
            self._valid_payload(), format='json',
        )
        # Nested endpoint relies on get_object() on LubricantCatalog queryset,
        # which is filtered to the caller's company → 404.
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_flat_endpoint_rejects_cross_company_lubricant(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/lubrication/oil-thresholds/',
            self._valid_payload(lubricant=str(self.other_lubricant.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('lubricant', response.data)

    def test_list_scoped_to_company(self):
        OilAnalysisThreshold.objects.create(
            lubricant=self.lubricant, parameter='TAN',
            warning_max=Decimal('2'), unit='mgKOH/g',
        )
        OilAnalysisThreshold.objects.create(
            lubricant=self.other_lubricant, parameter='TAN',
            warning_max=Decimal('2'), unit='mgKOH/g',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/lubrication/oil-thresholds/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = {str(item['lubricant']) for item in response.data['results']}
        self.assertIn(str(self.lubricant.id), returned_ids)
        self.assertNotIn(str(self.other_lubricant.id), returned_ids)

    # 4. Validation ---------------------------------------------------------
    def test_validation_rejects_all_null_thresholds(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            {'parameter': 'TAN', 'unit': 'mgKOH/g'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_validation_rejects_warning_min_greater_than_max(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(warning_min='5.00', warning_max='2.00'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('warning_min', response.data)

    def test_validation_rejects_warning_max_above_critical_max(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(warning_max='3.00', critical_max='2.50'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('warning_max', response.data)

    def test_validation_rejects_warning_min_below_critical_min(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(warning_min='0.10', critical_min='0.30'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('warning_min', response.data)

    def test_validation_rejects_duplicate_parameter(self):
        OilAnalysisThreshold.objects.create(
            lubricant=self.lubricant, parameter='TAN',
            warning_max=Decimal('2'), unit='mgKOH/g',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # 5. Audit log ----------------------------------------------------------
    def test_audit_log_records_create_and_update(self):
        self.client.force_authenticate(self.planner)
        create = self.client.post(
            f'/api/v1/lubrication/lubricants/{self.lubricant.id}/thresholds/',
            self._valid_payload(), format='json',
        )
        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        threshold_id = create.data['id']

        create_entries = AuditLog.objects.filter(
            entity_type='OilAnalysisThreshold', entity_id=str(threshold_id), action='CREATE',
        )
        self.assertEqual(create_entries.count(), 1)
        self.assertEqual(create_entries.first().user_id, self.planner.id)

        update = self.client.patch(
            f'/api/v1/lubrication/oil-thresholds/{threshold_id}/',
            {'warning_max': '2.10'}, format='json',
        )
        self.assertEqual(update.status_code, status.HTTP_200_OK)
        update_entries = AuditLog.objects.filter(
            entity_type='OilAnalysisThreshold', entity_id=str(threshold_id), action='UPDATE',
        )
        self.assertEqual(update_entries.count(), 1)
        self.assertIn('warning_max', update_entries.first().changes)


class LubricationEndpointMultiTenantTests(APITestCase):
    """Phase 1.A.2 — endpoints lubrication refactorizados a HasCompanyAccess.

    Verifica los guards explícitos en function-views que antes filtraban
    por id sin chequear company (compliance/overdue por division,
    oil_analysis_results por sample, oil_analysis_trends por point).
    """

    def setUp(self):
        from datetime import datetime
        from django.utils import timezone

        # Tenant A
        self.company_a = Company.objects.create(name='Lub A', code='LUB-A')
        self.division_a = Division.objects.create(company=self.company_a, name='D-A', code='DA')
        self.area_a = Area.objects.create(division=self.division_a, name='AA', code='AA')
        self.user_a = User.objects.create_user(
            username='lubuser_a', password='x', company=self.company_a,
        )
        self.equipment_a = Equipment.objects.create(
            area=self.area_a, name='Bomba A', code='BMB-A', brand='X', model='Y',
        )
        self.lubricant_a = LubricantCatalog.objects.create(
            company=self.company_a, name='Oil A', brand='X',
            specification='ISO 220', lubricant_type='OIL', base_type='MINERAL',
            application='Reductor',
        )
        self.point_a = LubricationPoint.objects.create(
            equipment=self.equipment_a, name='Punto A', code='LP-A',
            lubricant=self.lubricant_a, method='OIL_BATH', quantity=10,
            quantity_unit='L', frequency_type='MONTHLY', frequency_days=30,
        )
        self.sample_a = OilAnalysisSample.objects.create(
            lubrication_point=self.point_a,
            sample_number='SMPL-A-001',
            sampled_at=timezone.now(),
        )

        # Tenant B
        self.company_b = Company.objects.create(name='Lub B', code='LUB-B')
        self.division_b = Division.objects.create(company=self.company_b, name='D-B', code='DB')
        self.area_b = Area.objects.create(division=self.division_b, name='AB', code='AB')
        self.user_b = User.objects.create_user(
            username='lubuser_b', password='x', company=self.company_b,
        )
        self.equipment_b = Equipment.objects.create(
            area=self.area_b, name='Bomba B', code='BMB-B', brand='X', model='Y',
        )
        self.lubricant_b = LubricantCatalog.objects.create(
            company=self.company_b, name='Oil B', brand='X',
            specification='ISO 220', lubricant_type='OIL', base_type='MINERAL',
            application='Reductor',
        )
        self.point_b = LubricationPoint.objects.create(
            equipment=self.equipment_b, name='Punto B', code='LP-B',
            lubricant=self.lubricant_b, method='OIL_BATH', quantity=10,
            quantity_unit='L', frequency_type='MONTHLY', frequency_days=30,
        )
        self.sample_b = OilAnalysisSample.objects.create(
            lubrication_point=self.point_b,
            sample_number='SMPL-B-001',
            sampled_at=timezone.now(),
        )

    def test_compliance_view_cross_tenant_division_returns_404(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/lubrication/compliance/',
            {'division': str(self.division_b.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_compliance_view_same_tenant_division_returns_200(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/lubrication/compliance/',
            {'division': str(self.division_a.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_overdue_view_cross_tenant_division_returns_404(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/lubrication/overdue/',
            {'division': str(self.division_b.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_oil_analysis_results_cross_tenant_sample_returns_404(self):
        """user_a haciendo POST sobre sample de tenant B debe recibir 404."""
        self.client.force_authenticate(self.user_a)
        response = self.client.post(
            f'/api/v1/oil-analysis/{self.sample_b.id}/results/',
            {}, format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_oil_analysis_trends_cross_tenant_point_returns_404(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/oil-analysis/trends/',
            {'point': str(self.point_b.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_oil_analysis_trends_missing_point_returns_400(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get('/api/v1/oil-analysis/trends/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lubrication_executions_user_without_company_returns_403(self):
        homeless = User.objects.create_user(username='lubhomeless', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/lubrication/executions/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_oil_analysis_samples_user_without_company_returns_403(self):
        homeless = User.objects.create_user(username='lubhomeless2', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/oil-analysis/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_oil_analysis_samples_cross_tenant_isolation(self):
        """user_b no debe ver samples de tenant A."""
        self.client.force_authenticate(self.user_b)
        response = self.client.get('/api/v1/oil-analysis/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        # Debe ver solo su propio sample, no el de tenant A.
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['sample_number'], 'SMPL-B-001')


class LubricationCodeUniquenessTests(TestCase):
    """Phase 1.A.3 — `LubricationPoint.code` ahora es unique-per-equipment
    (unique_together (equipment, code)) y `LubricationRoute.code` es
    unique-per-division (unique_together (division, code)).
    """

    def setUp(self):
        self.company_a = Company.objects.create(name='LubCo A', code='LUBCO-A')
        self.company_b = Company.objects.create(name='LubCo B', code='LUBCO-B')
        self.div_a = Division.objects.create(company=self.company_a, name='D-A', code='DA')
        self.div_b = Division.objects.create(company=self.company_b, name='D-B', code='DB')
        self.area_a = Area.objects.create(division=self.div_a, name='A', code='A1')
        self.area_b = Area.objects.create(division=self.div_b, name='A', code='A1')
        self.eq_a = Equipment.objects.create(
            area=self.area_a, name='EQ', code='EQ-A', brand='X', model='Y',
        )
        self.eq_b = Equipment.objects.create(
            area=self.area_b, name='EQ', code='EQ-B', brand='X', model='Y',
        )
        self.lub_a = LubricantCatalog.objects.create(
            company=self.company_a, name='Oil A', brand='X',
            specification='I', lubricant_type='OIL', base_type='MINERAL',
            application='R',
        )
        self.lub_b = LubricantCatalog.objects.create(
            company=self.company_b, name='Oil B', brand='X',
            specification='I', lubricant_type='OIL', base_type='MINERAL',
            application='R',
        )

    def test_two_tenants_can_have_same_lubrication_point_code(self):
        p_a = LubricationPoint.objects.create(
            equipment=self.eq_a, name='Punto', code='LP-001',
            lubricant=self.lub_a, method='OIL_BATH', quantity=10,
            quantity_unit='L', frequency_type='MONTHLY', frequency_days=30,
        )
        p_b = LubricationPoint.objects.create(
            equipment=self.eq_b, name='Punto', code='LP-001',
            lubricant=self.lub_b, method='OIL_BATH', quantity=10,
            quantity_unit='L', frequency_type='MONTHLY', frequency_days=30,
        )
        self.assertEqual(p_a.code, p_b.code)

    def test_same_equipment_duplicate_point_code_fails(self):
        from django.db import IntegrityError
        LubricationPoint.objects.create(
            equipment=self.eq_a, name='P1', code='LP-001',
            lubricant=self.lub_a, method='OIL_BATH', quantity=10,
            quantity_unit='L', frequency_type='MONTHLY', frequency_days=30,
        )
        with self.assertRaises(IntegrityError):
            LubricationPoint.objects.create(
                equipment=self.eq_a, name='P2', code='LP-001',
                lubricant=self.lub_a, method='GREASE', quantity=5,
                quantity_unit='kg', frequency_type='WEEKLY', frequency_days=7,
            )

    def test_two_tenants_can_have_same_lubrication_route_code(self):
        r_a = LubricationRoute.objects.create(
            division=self.div_a, name='Ruta', code='LR-001',
            frequency_type='MONTHLY', estimated_duration_minutes=60,
        )
        r_b = LubricationRoute.objects.create(
            division=self.div_b, name='Ruta', code='LR-001',
            frequency_type='MONTHLY', estimated_duration_minutes=60,
        )
        self.assertEqual(r_a.code, r_b.code)

    def test_same_division_duplicate_route_code_fails(self):
        from django.db import IntegrityError
        LubricationRoute.objects.create(
            division=self.div_a, name='R1', code='LR-001',
            frequency_type='MONTHLY', estimated_duration_minutes=60,
        )
        with self.assertRaises(IntegrityError):
            LubricationRoute.objects.create(
                division=self.div_a, name='R2', code='LR-001',
                frequency_type='WEEKLY', estimated_duration_minutes=30,
            )
