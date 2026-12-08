from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from assets.models import Equipment
from core.models import Alert, Area, AuditLog, Company, Division

from .models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRouteExecution,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaIngestionToken,
    ScadaReading,
    ScadaSourceSystem,
    ScadaTag,
    UnitOfMeasure,
)
from .services import evaluate_reading


class PredictiveAlertSignalTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sentinel Demo Mining', code='SEN-PRED')
        self.division = Division.objects.create(company=self.company, name='Predictiva', code='PRED')
        self.area = Area.objects.create(division=self.division, name='Área 1', code='A1')
        self.user = User.objects.create_user(username='predictive_user', password='secret', company=self.company)
        self.equipment = Equipment.objects.create(
            area=self.area,
            name='Ventilador 1',
            code='FAN-001',
            brand='ACME',
            model='F-9',
        )
        self.technique = PredictiveTechnique.objects.create(
            company=self.company,
            name='Vibración',
            code='VIB',
        )
        self.point = MeasurementPoint.objects.create(
            equipment=self.equipment,
            technique=self.technique,
            name='Rodamiento DE',
            code='MP-001',
            location_description='Punto de prueba',
            parameter='RMS',
            unit='mm/s',
            normal_max=4,
            warning_value=6,
            critical_value=8,
            measurement_frequency_days=7,
            alarm_type=MeasurementPoint.AlarmType.UPPER,
        )

    def test_critical_predictive_reading_creates_dashboard_alert(self):
        reading = PredictiveReading.objects.create(
            point=self.point,
            value='8.500',
            reading_date=timezone.now(),
            recorded_by=self.user,
        )

        condition = evaluate_reading(reading)
        reading.refresh_from_db()

        self.assertEqual(condition, PredictiveReading.Condition.CRITICAL)
        self.assertIsNotNone(reading.generated_work_order)

        alert = Alert.objects.get(source_type='predictive_reading', source_id=reading.id)
        self.assertEqual(alert.category, Alert.Category.PREDICTIVE)
        self.assertEqual(alert.severity, Alert.Severity.CRITICAL)
        self.assertFalse(alert.is_resolved)


class PredictiveRangeEvaluationTests(TestCase):
    """Semantic RANGE alarms (symmetric bounds around a normal band)."""

    def setUp(self):
        self.company = Company.objects.create(name='Range Co', code='RNGCO')
        self.division = Division.objects.create(company=self.company, name='D', code='D1')
        self.area = Area.objects.create(division=self.division, name='A', code='A1')
        self.user = User.objects.create_user(
            username='range_user', password='secret-123', company=self.company,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Oil Pump', code='OP-01', brand='X', model='Y',
        )
        self.technique = PredictiveTechnique.objects.create(
            company=self.company, name='Temperatura', code='TEMP',
        )
        self.point = MeasurementPoint.objects.create(
            equipment=self.equipment,
            technique=self.technique,
            name='Aceite reductor',
            code='MP-RNG-01',
            location_description='',
            parameter='TEMP',
            unit='C',
            normal_min=Decimal('40'),
            normal_max=Decimal('60'),
            warning_low=Decimal('30'),
            warning_high=Decimal('70'),
            critical_low=Decimal('20'),
            critical_high=Decimal('80'),
            alarm_type=MeasurementPoint.AlarmType.RANGE,
            measurement_frequency_days=7,
        )

    def _read(self, value):
        reading = PredictiveReading.objects.create(
            point=self.point,
            value=Decimal(str(value)),
            reading_date=timezone.now(),
            recorded_by=self.user,
        )
        return evaluate_reading(reading)

    def test_value_inside_normal_band_is_normal(self):
        self.assertEqual(self._read(50), PredictiveReading.Condition.NORMAL)

    def test_value_between_normal_and_warning_high_is_alert(self):
        self.assertEqual(self._read(65), PredictiveReading.Condition.ALERT)

    def test_value_at_warning_high_is_warning(self):
        self.assertEqual(self._read(70), PredictiveReading.Condition.WARNING)

    def test_value_at_warning_low_is_warning(self):
        self.assertEqual(self._read(30), PredictiveReading.Condition.WARNING)

    def test_value_at_critical_high_is_critical(self):
        self.assertEqual(self._read(80), PredictiveReading.Condition.CRITICAL)

    def test_value_below_critical_low_is_critical(self):
        self.assertEqual(self._read(15), PredictiveReading.Condition.CRITICAL)


class _ThresholdTestBase(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Pred Co', code='PREDCO')
        self.other_company = Company.objects.create(name='Other Pred', code='OTHPRED')

        self.division = Division.objects.create(company=self.company, name='D', code='DP')
        self.area = Area.objects.create(division=self.division, name='A', code='AP')
        self.equipment = Equipment.objects.create(
            area=self.area, name='Crusher', code='CR-PRED-01', brand='X', model='Y',
        )
        self.technique = PredictiveTechnique.objects.create(
            company=self.company, name='Vibración', code='VIB',
        )

        other_div = Division.objects.create(company=self.other_company, name='D2', code='D2')
        other_area = Area.objects.create(division=other_div, name='A2', code='A2')
        self.other_equipment = Equipment.objects.create(
            area=other_area, name='Other', code='CR-OTH-01', brand='X', model='Y',
        )
        self.other_technique = PredictiveTechnique.objects.create(
            company=self.other_company, name='Vib2', code='VIB2',
        )

        # Stage F — global unit + per-tenant source systems + default tags
        # usable by both MeasurementPoint and ScadaAlarmConfig tests.
        self.unit_c = UnitOfMeasure.objects.create(
            code='deg_c_test', symbol='°C', name='Celsius',
            category=UnitOfMeasure.Category.TEMPERATURE,
        )
        self.unit_bar = UnitOfMeasure.objects.create(
            code='bar_test', symbol='bar', name='Bar',
            category=UnitOfMeasure.Category.PRESSURE,
        )
        self.source = ScadaSourceSystem.objects.create(
            company=self.company, code='METSO_TEST', name='Metso Test',
            vendor='Metso', protocol=ScadaSourceSystem.Protocol.OPC_UA,
        )
        self.other_source = ScadaSourceSystem.objects.create(
            company=self.other_company, code='METSO_OTHER', name='Metso Other',
            vendor='Metso', protocol=ScadaSourceSystem.Protocol.OPC_UA,
        )
        self.tag = ScadaTag.objects.create(
            company=self.company, equipment=self.equipment, source_system=self.source,
            tag_name='oil_temp', description='Aceite reductor',
            measurement_type=ScadaTag.MeasurementType.TEMPERATURE,
            unit_of_measure=self.unit_c,
        )
        self.other_tag = ScadaTag.objects.create(
            company=self.other_company, equipment=self.other_equipment,
            source_system=self.other_source,
            tag_name='oil_temp', description='Aceite',
            measurement_type=ScadaTag.MeasurementType.TEMPERATURE,
            unit_of_measure=self.unit_c,
        )

        self.planner = User.objects.create_user(
            username='planner_u', password='planner-123',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='tech_u', password='tech-123',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_planner = User.objects.create_user(
            username='other_planner', password='other-123',
            company=self.other_company, role=User.Role.PLANNER,
        )


class MeasurementPointCRUDTests(_ThresholdTestBase):
    def _payload(self, **overrides):
        data = {
            'equipment': str(self.equipment.id),
            'technique': str(self.technique.id),
            'name': 'Rodamiento LOA',
            'code': 'MP-NEW-01',
            'location_description': 'Lado operador',
            'parameter': 'RMS',
            'unit': 'mm/s',
            'normal_min': '0',
            'normal_max': '2.8',
            'warning_value': '4.5',
            'critical_value': '7.1',
            'alarm_type': 'UPPER',
            'measurement_frequency_days': 30,
            'is_active': True,
        }
        data.update(overrides)
        return data

    def test_planner_can_create_measurement_point(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/predictive/points/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        mp = MeasurementPoint.objects.get(code='MP-NEW-01')
        self.assertEqual(mp.equipment_id, self.equipment.id)

    def test_technician_cannot_create(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post('/api/v1/predictive/points/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_update_point_from_other_company(self):
        other_point = MeasurementPoint.objects.create(
            equipment=self.other_equipment,
            technique=self.other_technique,
            name='Otro', code='MP-OTHER-01', location_description='',
            parameter='RMS', unit='mm/s',
            alarm_type=MeasurementPoint.AlarmType.UPPER,
            measurement_frequency_days=30,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            f'/api/v1/predictive/points/{other_point.id}/',
            {'warning_value': '999'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_upper_rejects_inverted_threshold_order(self):
        self.client.force_authenticate(self.planner)
        bad = self._payload(warning_value='10', critical_value='5')
        response = self.client.post('/api/v1/predictive/points/', bad, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('critical_value', response.data)

    def test_range_rejects_inverted_order(self):
        self.client.force_authenticate(self.planner)
        bad = self._payload(
            code='MP-RNG-BAD',
            alarm_type='RANGE',
            warning_value=None, critical_value=None,
            normal_min='40', normal_max='60',
            warning_low='50', warning_high='55',  # inverted
            critical_low='20', critical_high='80',
        )
        response = self.client.post('/api/v1/predictive/points/', bad, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_range_rejects_legacy_scalar_fields(self):
        self.client.force_authenticate(self.planner)
        bad = self._payload(
            code='MP-RNG-MIX',
            alarm_type='RANGE',
            warning_value='5',  # should be null on RANGE
            normal_min='40', normal_max='60',
            warning_low='30', warning_high='70',
            critical_low='20', critical_high='80',
        )
        response = self.client.post('/api/v1/predictive/points/', bad, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_fk_from_other_company_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/predictive/points/',
            self._payload(equipment=str(self.other_equipment.id), code='MP-FK-BAD'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment', response.data)

    def test_update_writes_audit_log(self):
        mp = MeasurementPoint.objects.create(
            equipment=self.equipment,
            technique=self.technique,
            name='A', code='MP-AUDIT-01', location_description='',
            parameter='RMS', unit='mm/s',
            normal_min=Decimal('0'), normal_max=Decimal('2'),
            warning_value=Decimal('3'), critical_value=Decimal('5'),
            alarm_type=MeasurementPoint.AlarmType.UPPER,
            measurement_frequency_days=30,
        )
        AuditLog.objects.all().delete()

        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            f'/api/v1/predictive/points/{mp.id}/',
            {'warning_value': '3.5'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        entries = AuditLog.objects.filter(entity_type='MeasurementPoint', entity_id=str(mp.id))
        self.assertTrue(entries.filter(action='UPDATE').exists())

    def test_soft_delete_sets_inactive(self):
        mp = MeasurementPoint.objects.create(
            equipment=self.equipment, technique=self.technique,
            name='SD', code='MP-SD-01', location_description='',
            parameter='RMS', unit='mm/s',
            alarm_type=MeasurementPoint.AlarmType.UPPER,
            measurement_frequency_days=30,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(f'/api/v1/predictive/points/{mp.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        mp.refresh_from_db()
        self.assertFalse(mp.is_active)


class ScadaAlarmConfigCRUDTests(_ThresholdTestBase):
    def _payload(self, **overrides):
        data = {
            'scada_tag': str(self.tag.id),
            'description': 'Temperatura aceite reductor',
            'alarm_value': '70',
            'trip_value': '85',
            'alarm_type': 'HIGH',
            'is_active': True,
        }
        data.update(overrides)
        return data

    def test_planner_can_create_scada_alarm(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/predictive/scada-alarms/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        alarm = ScadaAlarmConfig.objects.get(scada_tag=self.tag)
        # Equipment + parameter are derived from the tag by the serializer.
        self.assertEqual(alarm.equipment_id, self.equipment.id)
        self.assertEqual(alarm.parameter, self.tag.tag_name)
        self.assertEqual(alarm.alarm_type, 'HIGH')
        # The derived shortcuts surface the tag's unit symbol.
        self.assertEqual(response.data['unit_symbol'], '°C')
        self.assertEqual(response.data['source_system'], 'Metso Test')

    def test_technician_cannot_create(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post('/api/v1/predictive/scada-alarms/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_access_alarm_from_other_company(self):
        other_alarm = ScadaAlarmConfig.objects.create(
            equipment=self.other_equipment, scada_tag=self.other_tag,
            parameter=self.other_tag.tag_name, description='x',
            alarm_value=Decimal('10'), alarm_type='HIGH',
            unit_of_measure=self.unit_bar,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get(f'/api/v1/predictive/scada-alarms/{other_alarm.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_high_rejects_trip_below_alarm(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/predictive/scada-alarms/',
            self._payload(alarm_type='HIGH', alarm_value='90', trip_value='80'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('trip_value', response.data)

    def test_low_rejects_trip_above_alarm(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/predictive/scada-alarms/',
            self._payload(alarm_type='LOW', alarm_value='5', trip_value='10'),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('trip_value', response.data)

    def test_tag_from_other_company_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/predictive/scada-alarms/',
            self._payload(scada_tag=str(self.other_tag.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('scada_tag', response.data)

    def test_missing_tag_is_rejected(self):
        self.client.force_authenticate(self.planner)
        payload = self._payload()
        payload.pop('scada_tag')
        response = self.client.post('/api/v1/predictive/scada-alarms/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('scada_tag', response.data)

    def test_create_writes_audit_log(self):
        AuditLog.objects.all().delete()
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            '/api/v1/predictive/scada-alarms/', self._payload(), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            AuditLog.objects.filter(
                entity_type='ScadaAlarmConfig', action='CREATE',
            ).exists(),
        )

    def test_soft_delete_sets_inactive(self):
        alarm = ScadaAlarmConfig.objects.create(
            equipment=self.equipment, scada_tag=self.tag,
            parameter=self.tag.tag_name, description='p',
            alarm_value=Decimal('10'), alarm_type='HIGH',
            unit_of_measure=self.unit_c,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(f'/api/v1/predictive/scada-alarms/{alarm.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        alarm.refresh_from_db()
        self.assertFalse(alarm.is_active)


class PredictiveTechniqueCRUDTests(APITestCase):
    """Stage 6 — predictive technique catalog CRUD."""

    def setUp(self):
        self.company = Company.objects.create(name='PT Co', code='PTCO')
        self.other_company = Company.objects.create(name='Other PT', code='OTHPT')
        self.division = Division.objects.create(company=self.company, name='D', code='PTD')
        Area.objects.create(division=self.division, name='A', code='PTA')

        self.planner = User.objects.create_user(
            username='pt_planner', password='DemoLocal2026!',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='pt_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_planner = User.objects.create_user(
            username='pt_other_planner', password='DemoLocal2026!',
            company=self.other_company, role=User.Role.PLANNER,
        )
        self.other_technique = PredictiveTechnique.objects.create(
            company=self.other_company, code='VIB', name='Vibración (otra)',
        )

    def _payload(self, **overrides):
        data = {
            'code': 'VIB',
            'name': 'Análisis de vibración',
            'description': 'Vibración de rodamientos y carcasa',
            'standard_reference': 'ISO 10816-3',
            'is_active': True,
        }
        data.update(overrides)
        return data

    # 1. Happy path
    def test_planner_can_create_technique(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/predictive/techniques/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        tech = PredictiveTechnique.objects.get(company=self.company, code='VIB')
        self.assertEqual(tech.name, 'Análisis de vibración')

    # 2. Permission denied
    def test_technician_cannot_create_technique(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post('/api/v1/predictive/techniques/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # 3. Multi-tenant isolation
    def test_cannot_update_technique_from_other_company(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            f'/api/v1/predictive/techniques/{self.other_technique.id}/',
            {'name': 'tampered'}, format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_scoped_to_company(self):
        PredictiveTechnique.objects.create(company=self.company, code='TERM', name='Termografía')
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/predictive/techniques/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('TERM', codes)
        self.assertNotIn('VIB', codes)  # other company's technique

    # 4. Validation
    def test_duplicate_code_in_same_company_rejected(self):
        PredictiveTechnique.objects.create(company=self.company, code='VIB', name='Existente')
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/predictive/techniques/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_same_code_allowed_in_different_companies(self):
        # other_company already has VIB; planner of self.company creates VIB too
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/predictive/techniques/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    # 5. Audit log
    def test_audit_log_records_create_and_update(self):
        self.client.force_authenticate(self.planner)
        create = self.client.post('/api/v1/predictive/techniques/', self._payload(), format='json')
        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        tech_id = create.data['id']
        self.assertEqual(
            AuditLog.objects.filter(
                entity_type='PredictiveTechnique', entity_id=str(tech_id), action='CREATE',
            ).count(),
            1,
        )
        update = self.client.patch(
            f'/api/v1/predictive/techniques/{tech_id}/',
            {'name': 'Vibración mecánica'}, format='json',
        )
        self.assertEqual(update.status_code, status.HTTP_200_OK)
        update_entries = AuditLog.objects.filter(
            entity_type='PredictiveTechnique', entity_id=str(tech_id), action='UPDATE',
        )
        self.assertEqual(update_entries.count(), 1)
        self.assertIn('name', update_entries.first().changes)

    def test_soft_delete_sets_inactive(self):
        tech = PredictiveTechnique.objects.create(
            company=self.company, code='ULT', name='Ultrasonido',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(f'/api/v1/predictive/techniques/{tech.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        tech.refresh_from_db()
        self.assertFalse(tech.is_active)

    def test_list_excludes_inactive_by_default(self):
        PredictiveTechnique.objects.create(
            company=self.company, code='OFF', name='Apagada', is_active=False,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/predictive/techniques/')
        codes = {item['code'] for item in response.data['results']}
        self.assertNotIn('OFF', codes)

        response = self.client.get('/api/v1/predictive/techniques/?include_inactive=true')
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('OFF', codes)


class PredictiveRouteExecutionHistoryTests(APITestCase):
    """Stage 8 — read-only browsable predictive route executions."""

    def setUp(self):
        self.company = Company.objects.create(name='Exec Co', code='EXCO')
        self.other_company = Company.objects.create(name='Other Exec', code='OEXCO')

        self.division = Division.objects.create(company=self.company, name='D', code='EXD')
        self.area = Area.objects.create(division=self.division, name='A', code='EXA')
        other_div = Division.objects.create(company=self.other_company, name='D2', code='OEXD')
        other_area = Area.objects.create(division=other_div, name='A2', code='OEXA')

        self.superintendent = User.objects.create_user(
            username='exec_super', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )

        self.technique = PredictiveTechnique.objects.create(
            company=self.company, code='VIB', name='Vibración',
        )
        other_technique = PredictiveTechnique.objects.create(
            company=self.other_company, code='VIB', name='Vibración (otra)',
        )
        self.route = PredictiveRoute.objects.create(
            division=self.division, technique=self.technique,
            name='Ruta A', code='RT-A', frequency_days=7, estimated_duration_minutes=60,
        )
        self.other_route = PredictiveRoute.objects.create(
            division=other_div, technique=other_technique,
            name='Ruta externa', code='RT-OTH', frequency_days=7, estimated_duration_minutes=60,
        )

        self.equipment = Equipment.objects.create(
            area=self.area, name='Eq', code='EXC-EQ-1', brand='X', model='Y',
        )
        self.point = MeasurementPoint.objects.create(
            equipment=self.equipment, technique=self.technique,
            name='RDE', code='MP-EXC-1', location_description='-', parameter='RMS', unit='mm/s',
            normal_max=4, warning_value=6, critical_value=8,
            measurement_frequency_days=7, alarm_type=MeasurementPoint.AlarmType.UPPER,
        )

        now = timezone.now()
        self.execution = PredictiveRouteExecution.objects.create(
            route=self.route, executed_by=self.superintendent,
            started_at=now, status=PredictiveRouteExecution.Status.COMPLETED,
            points_measured=1, points_total=1, completed_at=now,
        )
        PredictiveReading.objects.create(
            point=self.point, route_execution=self.execution,
            value=Decimal('3.000'), reading_date=now,
        )
        self.other_execution = PredictiveRouteExecution.objects.create(
            route=self.other_route,
            started_at=now, status=PredictiveRouteExecution.Status.COMPLETED,
            points_measured=0, points_total=0,
        )

    # 1. Happy path
    def test_superintendent_can_list_executions(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/predictive/route-executions/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = {item['id'] for item in response.data['results']}
        self.assertIn(str(self.execution.id), ids)
        # Etapa 5 compliance: readings_summary must include alarm_type
        entry = next(item for item in response.data['results'] if item['id'] == str(self.execution.id))
        self.assertTrue(entry['readings_summary'])
        self.assertEqual(entry['readings_summary'][0]['alarm_type'], 'UPPER')

    # 2. Permission denied (anonymous)
    def test_anonymous_denied(self):
        response = self.client.get('/api/v1/predictive/route-executions/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # 3. Multi-tenant isolation
    def test_cross_company_execution_excluded(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get('/api/v1/predictive/route-executions/')
        ids = {item['id'] for item in response.data['results']}
        self.assertNotIn(str(self.other_execution.id), ids)

    def test_cross_company_retrieve_is_404(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(
            f'/api/v1/predictive/route-executions/{self.other_execution.id}/',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # 4. Filter (validation of query semantics)
    def test_filter_by_route(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(
            f'/api/v1/predictive/route-executions/?route={self.route.id}',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {item['route_code'] for item in response.data['results']}
        self.assertEqual(codes, {self.route.code})

    # 5. Audit — reads don't produce audit entries
    def test_list_does_not_audit(self):
        baseline = AuditLog.objects.filter(entity_type='PredictiveRouteExecution').count()
        self.client.force_authenticate(self.superintendent)
        self.client.get('/api/v1/predictive/route-executions/')
        self.assertEqual(
            AuditLog.objects.filter(entity_type='PredictiveRouteExecution').count(),
            baseline,
        )


# ---------------------------------------------------------------------------
# Etapa C — SCADA ingestion tests
# ---------------------------------------------------------------------------

class ScadaIngestionTests(APITestCase):
    url = '/api/v1/scada/readings/'

    def setUp(self):
        # Company A (target)
        self.company = Company.objects.create(name='Minera Don Norte', code='MDN')
        self.division = Division.objects.create(company=self.company, name='Chancado', code='CH')
        self.area = Area.objects.create(division=self.division, name='Primario', code='PR')
        self.equipment = Equipment.objects.create(
            area=self.area, name='Chancador Primario', code='CH-001', brand='Metso', model='SG60',
        )
        self.unit_mm_s = UnitOfMeasure.objects.create(
            code='mm_s_test', symbol='mm/s', name='Milímetros por segundo',
            category=UnitOfMeasure.Category.VIBRATION,
        )
        self.source = ScadaSourceSystem.objects.create(
            company=self.company, code='METSO_IC50_TEST', name='Metso IC50 Test',
            vendor='Metso', protocol=ScadaSourceSystem.Protocol.OPC_UA,
        )
        self.tag_vib = ScadaTag.objects.create(
            company=self.company, equipment=self.equipment, source_system=self.source,
            tag_name='VIB_RMS', description='Vibración rodamiento',
            measurement_type=ScadaTag.MeasurementType.VIBRATION,
            unit_of_measure=self.unit_mm_s,
        )
        self.alarm_high = ScadaAlarmConfig.objects.create(
            equipment=self.equipment,
            scada_tag=self.tag_vib,
            parameter='VIB_RMS',
            description='Vibración rodamiento',
            alarm_value=Decimal('15'),
            trip_value=Decimal('25'),
            alarm_type=ScadaAlarmConfig.AlarmType.HIGH,
            unit_of_measure=self.unit_mm_s,
            is_active=True,
        )

        self.user = User.objects.create_user(
            username='mdn_super', password='secret-1', company=self.company,
            role=User.Role.SUPERINTENDENT,
        )

        self.token = ScadaIngestionToken.objects.create(
            company=self.company, name='Primary bridge',
        )

        # Company B — for cross-company defense tests
        self.other_company = Company.objects.create(name='Otra', code='OTRA')
        self.other_division = Division.objects.create(company=self.other_company, name='D', code='D2')
        self.other_area = Area.objects.create(division=self.other_division, name='A', code='A2')
        self.other_equipment = Equipment.objects.create(
            area=self.other_area, name='Otro', code='OTHER-1', brand='X', model='Y',
        )
        self.other_token = ScadaIngestionToken.objects.create(
            company=self.other_company, name='Other bridge',
        )

    def _post(self, payload, token=None):
        headers = {}
        if token is not None:
            headers['HTTP_X_SCADA_TOKEN'] = token
        return self.client.post(self.url, payload, format='json', **headers)

    # 1. Happy — value below threshold: 201, no Alert, severity=None
    def test_reading_below_threshold_creates_no_alert(self):
        response = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '5.000', 'unit': 'mm/s'},
            token=self.token.token,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIsNone(response.data['severity'])
        self.assertFalse(Alert.objects.filter(source_type='scada_reading').exists())

    # 2. WARNING — value crosses alarm_value
    def test_reading_crossing_alarm_creates_warning(self):
        response = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '18.000', 'unit': 'mm/s'},
            token=self.token.token,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['severity'], 'WARNING')
        alert = Alert.objects.get(source_type='scada_reading', source_id=response.data['id'])
        self.assertEqual(alert.category, Alert.Category.SCADA)
        self.assertEqual(alert.severity, Alert.Severity.WARNING)
        self.assertEqual(alert.equipment_id, self.equipment.id)

    # 3. CRITICAL — value crosses trip_value
    def test_reading_crossing_trip_creates_critical(self):
        response = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '30.000', 'unit': 'mm/s'},
            token=self.token.token,
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['severity'], 'CRITICAL')
        alert = Alert.objects.get(source_type='scada_reading', source_id=response.data['id'])
        self.assertEqual(alert.severity, Alert.Severity.CRITICAL)

    # 4. Auth — missing / inactive token
    def test_missing_token_is_unauthorized(self):
        response = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '5.0'},
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_token_is_rejected(self):
        self.token.is_active = False
        self.token.save(update_fields=['is_active'])
        response = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '5.0'},
            token=self.token.token,
        )
        self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    # 5. Isolation — equipment belongs to another company
    def test_cross_company_equipment_rejected(self):
        response = self._post(
            {'equipment_code': self.other_equipment.code, 'tag_name': 'VIB_RMS', 'value': '5.0'},
            token=self.token.token,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment_code', response.data)

    # 6. Validation — missing tag_name
    def test_missing_tag_name_is_400(self):
        response = self._post(
            {'equipment_code': self.equipment.code, 'value': '5.0'},
            token=self.token.token,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('tag_name', response.data)

    # 7. Idempotency — two readings with same timestamp produce two rows,
    # alert is updated (not duplicated) per reading.
    def test_same_timestamp_creates_two_readings_distinct_alerts(self):
        ts = timezone.now().isoformat()
        r1 = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '18.0', 'timestamp': ts},
            token=self.token.token,
        )
        r2 = self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '19.0', 'timestamp': ts},
            token=self.token.token,
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(r1.data['id'], r2.data['id'])
        # Each reading has its own alert (update_or_create keyed by source_id).
        self.assertEqual(
            Alert.objects.filter(source_type='scada_reading', equipment=self.equipment).count(),
            2,
        )
        # Re-POST with the same payload for reading r1's id would be a new
        # insert too (time is not the key, id is). The point: Alerts match
        # source_id, so posting the same value twice for a reading would
        # just update-or-create the same alert. Covered by design.

    # 8. Audit — ingestion token creation is audited; reading creation is not.
    def test_token_creation_is_audited_reading_is_not(self):
        token_entries = AuditLog.objects.filter(entity_type='ScadaIngestionToken').count()
        self.assertGreaterEqual(token_entries, 2)  # setUp created two tokens

        baseline_reading = AuditLog.objects.filter(entity_type='ScadaReading').count()
        self._post(
            {'equipment_code': self.equipment.code, 'tag_name': 'VIB_RMS', 'value': '5.0'},
            token=self.token.token,
        )
        self.assertEqual(
            AuditLog.objects.filter(entity_type='ScadaReading').count(),
            baseline_reading,
        )

    # Read-back smoke: GET scoped to user's company
    def test_list_is_company_scoped(self):
        ScadaReading.objects.create(
            equipment=self.equipment, tag_name='VIB_RMS', value=Decimal('5.0'),
            unit='mm/s', timestamp=timezone.now(),
        )
        ScadaReading.objects.create(
            equipment=self.other_equipment, tag_name='VIB_RMS', value=Decimal('5.0'),
            unit='mm/s', timestamp=timezone.now(),
        )
        self.client.force_authenticate(self.user)
        response = self.client.get(f'{self.url}?equipment={self.equipment.id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = {str(item['equipment']) for item in response.data}
        self.assertEqual(ids, {str(self.equipment.id)})


# ---------------------------------------------------------------------------
# Etapa F — SCADA master catalogs: UnitOfMeasure, ScadaSourceSystem, ScadaTag
# ---------------------------------------------------------------------------

class UnitOfMeasureCatalogTests(APITestCase):
    """Global catalog — only PLATFORM_ADMIN can CUD. Tenant users can read."""

    url = '/api/v1/units-of-measure/'

    def setUp(self):
        self.company = Company.objects.create(name='UCo', code='UCO')
        self.division = Division.objects.create(company=self.company, name='D', code='UCD')
        Area.objects.create(division=self.division, name='A', code='UCA')

        self.admin = User.objects.create_user(
            username='u_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.superintendent = User.objects.create_user(
            username='u_super', password='x',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )
        self.existing = UnitOfMeasure.objects.create(
            code='deg_c_uom', symbol='°C', name='Celsius',
            category=UnitOfMeasure.Category.TEMPERATURE,
        )

    def _payload(self, **overrides):
        data = {
            'code': 'bar_uom', 'symbol': 'bar', 'name': 'Bar',
            'category': 'PRESSURE', 'is_active': True,
        }
        data.update(overrides)
        return data

    def test_platform_admin_can_create(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(UnitOfMeasure.objects.filter(code='bar_uom').exists())

    def test_superintendent_cannot_create(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_tenant_user_can_list_catalog(self):
        self.client.force_authenticate(self.superintendent)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('deg_c_uom', codes)

    def test_duplicate_code_rejected(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            self.url, self._payload(code='deg_c_uom'), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_audit_log_records_create(self):
        AuditLog.objects.filter(entity_type='UnitOfMeasure').delete()
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            AuditLog.objects.filter(entity_type='UnitOfMeasure', action='CREATE').exists(),
        )

    def test_soft_delete_sets_inactive(self):
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f'{self.url}{self.existing.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.existing.refresh_from_db()
        self.assertFalse(self.existing.is_active)


class ScadaSourceSystemCatalogTests(APITestCase):
    """Per-tenant SCADA source systems — SUPERINTENDENT/PLANNER can CUD."""

    url = '/api/v1/predictive/scada-sources/'

    def setUp(self):
        self.company = Company.objects.create(name='SCo', code='SCOX')
        self.other_company = Company.objects.create(name='SOther', code='SCOO')
        self.division = Division.objects.create(company=self.company, name='D', code='SCD')
        Area.objects.create(division=self.division, name='A', code='SCA')

        self.planner = User.objects.create_user(
            username='sp_planner', password='x',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='sp_tech', password='x',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_source = ScadaSourceSystem.objects.create(
            company=self.other_company, code='OTHER_SRC', name='Other',
            protocol=ScadaSourceSystem.Protocol.OTHER,
        )

    def _payload(self, **overrides):
        data = {
            'code': 'METSO_X', 'name': 'Metso IC50 X', 'vendor': 'Metso',
            'protocol': 'OPC_UA', 'host': '10.0.0.1',
            'input_port': 4840, 'output_port': 4841,
            'description': 'Primary bridge', 'is_active': True,
        }
        data.update(overrides)
        return data

    def test_planner_can_create(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        src = ScadaSourceSystem.objects.get(company=self.company, code='METSO_X')
        self.assertEqual(src.input_port, 4840)
        self.assertEqual(src.protocol, 'OPC_UA')

    def test_technician_cannot_create(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_access_other_company_source(self):
        self.client.force_authenticate(self.planner)
        response = self.client.get(f'{self.url}{self.other_source.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_duplicate_code_in_same_company_rejected(self):
        ScadaSourceSystem.objects.create(
            company=self.company, code='METSO_X', name='Existing',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_audit_log_records_create(self):
        AuditLog.objects.filter(entity_type='ScadaSourceSystem').delete()
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            AuditLog.objects.filter(
                entity_type='ScadaSourceSystem', action='CREATE',
            ).exists(),
        )

    def test_platform_admin_can_create_with_company_query_param(self):
        admin = User.objects.create_user(
            username='sp_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            f'{self.url}?company={self.company.id}',
            self._payload(code='ADMIN_SRC'), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        src = ScadaSourceSystem.objects.get(code='ADMIN_SRC')
        self.assertEqual(src.company_id, self.company.id)

    def test_platform_admin_list_without_company_is_empty(self):
        ScadaSourceSystem.objects.create(
            company=self.company, code='ABC', name='Abc',
        )
        admin = User.objects.create_user(
            username='sp_admin2', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data.get('count', 0), 0)

    def test_platform_admin_list_with_company_returns_scoped(self):
        ScadaSourceSystem.objects.create(
            company=self.company, code='ABC', name='Abc',
        )
        admin = User.objects.create_user(
            username='sp_admin3', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get(f'{self.url}?company={self.company.id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('ABC', codes)


class ScadaTagCatalogTests(APITestCase):
    """Per-tenant SCADA tag dictionary. Inline creation on demand is expected."""

    url = '/api/v1/predictive/scada-tags/'

    def setUp(self):
        self.company = Company.objects.create(name='TCo', code='TCOX')
        self.other_company = Company.objects.create(name='TOther', code='TCOO')
        self.division = Division.objects.create(company=self.company, name='D', code='TCD')
        self.area = Area.objects.create(division=self.division, name='A', code='TCA')
        self.equipment = Equipment.objects.create(
            area=self.area, code='CH-TAG-01', name='Crusher', brand='X', model='Y',
        )

        other_div = Division.objects.create(company=self.other_company, name='D2', code='TCD2')
        other_area = Area.objects.create(division=other_div, name='A2', code='TCA2')
        self.other_equipment = Equipment.objects.create(
            area=other_area, code='CH-TAG-OTHER', name='Other', brand='X', model='Y',
        )

        self.source = ScadaSourceSystem.objects.create(
            company=self.company, code='METSO_TAGS', name='Metso Tags',
            protocol=ScadaSourceSystem.Protocol.OPC_UA,
        )
        self.other_source = ScadaSourceSystem.objects.create(
            company=self.other_company, code='OTHER_TAGS', name='Other Tags',
        )
        self.unit = UnitOfMeasure.objects.create(
            code='mm_s_tag', symbol='mm/s', name='Milímetros por segundo',
            category=UnitOfMeasure.Category.VIBRATION,
        )
        self.planner = User.objects.create_user(
            username='tp_planner', password='x',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='tp_tech', password='x',
            company=self.company, role=User.Role.TECHNICIAN,
        )

    def _payload(self, **overrides):
        data = {
            'equipment': str(self.equipment.id),
            'source_system': str(self.source.id),
            'tag_name': 'vib_rms',
            'description': 'Vibración RMS',
            'measurement_type': 'VIBRATION',
            'unit_of_measure': str(self.unit.id),
            'is_active': True,
        }
        data.update(overrides)
        return data

    def test_planner_can_create_tag(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        tag = ScadaTag.objects.get(company=self.company, tag_name='vib_rms')
        self.assertEqual(tag.source_system_id, self.source.id)

    def test_technician_cannot_create(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_equipment_from_other_company_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self.url, self._payload(equipment=str(self.other_equipment.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment', response.data)

    def test_source_from_other_company_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            self.url, self._payload(source_system=str(self.other_source.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('source_system', response.data)

    def test_duplicate_tag_name_per_equipment_rejected(self):
        ScadaTag.objects.create(
            company=self.company, equipment=self.equipment,
            source_system=self.source, tag_name='vib_rms',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('tag_name', response.data)

    def test_audit_log_records_create(self):
        AuditLog.objects.filter(entity_type='ScadaTag').delete()
        self.client.force_authenticate(self.planner)
        response = self.client.post(self.url, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(
            AuditLog.objects.filter(entity_type='ScadaTag', action='CREATE').exists(),
        )

    def test_platform_admin_can_create_tag_with_company_query_param(self):
        admin = User.objects.create_user(
            username='tp_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            f'{self.url}?company={self.company.id}',
            self._payload(tag_name='admin_tag'), format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        tag = ScadaTag.objects.get(company=self.company, tag_name='admin_tag')
        self.assertEqual(tag.equipment_id, self.equipment.id)

    def test_platform_admin_cross_tenant_equipment_rejected_via_serializer(self):
        """PLATFORM_ADMIN targeting company A cannot attach company B's equipment."""
        admin = User.objects.create_user(
            username='tp_admin2', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            f'{self.url}?company={self.company.id}',
            self._payload(equipment=str(self.other_equipment.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('equipment', response.data)


class PredictiveEndpointMultiTenantTests(APITestCase):
    """Phase 1.A.1 — endpoints refactorizados de IsAuthenticated puro
    a HasCompanyAccess. Verifica aislamiento cross-tenant y que los
    function views con guard explícito (predictive_trends_view) rechacen
    equipment IDs de otra empresa.
    """

    def setUp(self):
        # Tenant A
        self.company_a = Company.objects.create(name='Empresa A', code='EMP-A')
        self.division_a = Division.objects.create(company=self.company_a, name='D-A', code='DA')
        self.area_a = Area.objects.create(division=self.division_a, name='Area A', code='AA')
        self.user_a = User.objects.create_user(
            username='user_a', password='x', company=self.company_a,
        )
        self.equipment_a = Equipment.objects.create(
            area=self.area_a, name='Bomba A', code='BMB-A', brand='ACME', model='X',
        )
        self.technique_a = PredictiveTechnique.objects.create(
            company=self.company_a, name='Vibración', code='VIB',
        )
        self.point_a = MeasurementPoint.objects.create(
            equipment=self.equipment_a, technique=self.technique_a,
            name='MP-A', code='MP-A',
            location_description='loc',
            parameter='RMS', unit='mm/s',
            normal_max=4, warning_value=6, critical_value=8,
            measurement_frequency_days=7,
            alarm_type=MeasurementPoint.AlarmType.UPPER,
        )

        # Tenant B
        self.company_b = Company.objects.create(name='Empresa B', code='EMP-B')
        self.division_b = Division.objects.create(company=self.company_b, name='D-B', code='DB')
        self.area_b = Area.objects.create(division=self.division_b, name='Area B', code='AB')
        self.user_b = User.objects.create_user(
            username='user_b', password='x', company=self.company_b,
        )
        self.equipment_b = Equipment.objects.create(
            area=self.area_b, name='Bomba B', code='BMB-B', brand='ACME', model='X',
        )

    def test_trends_view_cross_tenant_equipment_returns_404(self):
        """user_a pidiendo trends de equipment_b debe recibir 404, no datos."""
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/predictive/trends/',
            {'equipment': str(self.equipment_b.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_trends_view_same_tenant_equipment_returns_200(self):
        """user_a pidiendo trends de equipment_a debe recibir 200 con datos."""
        self.client.force_authenticate(self.user_a)
        response = self.client.get(
            '/api/v1/predictive/trends/',
            {'equipment': str(self.equipment_a.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Al menos el measurement point definido en setUp.
        self.assertTrue(any(p['point_code'] == 'MP-A' for p in response.data))

    def test_trends_view_missing_equipment_param_returns_400(self):
        self.client.force_authenticate(self.user_a)
        response = self.client.get('/api/v1/predictive/trends/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_routes_viewset_user_without_company_returns_403(self):
        """User autenticado pero sin company_id debe ser rechazado por HasCompanyAccess."""
        homeless = User.objects.create_user(username='homeless', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/predictive/routes/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_routes_viewset_cross_tenant_isolation(self):
        """user_b no debe ver routes de tenant A (queryset ya scopeado)."""
        PredictiveRoute.objects.create(
            division=self.division_a, technique=self.technique_a,
            name='Ruta A', code='RTA-A',
            frequency_days=7, estimated_duration_minutes=60,
        )
        self.client.force_authenticate(self.user_b)
        response = self.client.get('/api/v1/predictive/routes/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        self.assertEqual(len(results), 0)

    def test_predictive_alerts_view_user_without_company_returns_403(self):
        homeless = User.objects.create_user(username='homeless2', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/predictive/alerts/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_predictive_dashboard_view_user_without_company_returns_403(self):
        homeless = User.objects.create_user(username='homeless3', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/predictive/dashboard/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_predictive_readings_viewset_cross_tenant_isolation(self):
        """user_b no debe ver readings de tenant A."""
        PredictiveReading.objects.create(
            point=self.point_a, value=Decimal('5.0'),
            reading_date=timezone.now(), recorded_by=self.user_a,
        )
        self.client.force_authenticate(self.user_b)
        response = self.client.get('/api/v1/predictive/readings/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        self.assertEqual(len(results), 0)


class PredictiveRouteCodeUniquenessTests(TestCase):
    """Phase 1.A.3 — `PredictiveRoute.code` ahora es unique-per-division
    (unique_together (division, code)) en lugar de globalmente único.
    """

    def setUp(self):
        self.company_a = Company.objects.create(name='PR A', code='PR-A')
        self.company_b = Company.objects.create(name='PR B', code='PR-B')
        self.div_a = Division.objects.create(company=self.company_a, name='D', code='DA')
        self.div_b = Division.objects.create(company=self.company_b, name='D', code='DB')
        self.tech_a = PredictiveTechnique.objects.create(
            company=self.company_a, name='Vib', code='VIB',
        )
        self.tech_b = PredictiveTechnique.objects.create(
            company=self.company_b, name='Vib', code='VIB',
        )

    def test_two_tenants_can_have_same_route_code(self):
        r_a = PredictiveRoute.objects.create(
            division=self.div_a, technique=self.tech_a, name='R',
            code='PR-001', frequency_days=7, estimated_duration_minutes=60,
        )
        r_b = PredictiveRoute.objects.create(
            division=self.div_b, technique=self.tech_b, name='R',
            code='PR-001', frequency_days=7, estimated_duration_minutes=60,
        )
        self.assertEqual(r_a.code, r_b.code)

    def test_same_division_duplicate_route_code_fails(self):
        from django.db import IntegrityError
        PredictiveRoute.objects.create(
            division=self.div_a, technique=self.tech_a, name='R1',
            code='PR-001', frequency_days=7, estimated_duration_minutes=60,
        )
        with self.assertRaises(IntegrityError):
            PredictiveRoute.objects.create(
                division=self.div_a, technique=self.tech_a, name='R2',
                code='PR-001', frequency_days=14, estimated_duration_minutes=30,
            )
