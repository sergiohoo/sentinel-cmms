"""
Seed data for advanced modules (lubrication, predictive, shutdowns).
Run after seed_demo_data.
Usage: python manage.py seed_advanced_data
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from assets.models import Component, Equipment
from core.models import Company, Division
from maintenance.models import ChecklistTemplate, MaintenanceProcedure, WorkOrder, WorkOrderStatusLog
from shutdowns.models import (
    ExternalProvider,
    PlannedShutdown,
    ShutdownPhase,
    ShutdownResource,
    ShutdownWorkOrder,
)
from predictive.models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRouteExecution,
    PredictiveRoutePoint,
    PredictiveTechnique,
    ScadaAlarmConfig,
)
from lubrication.models import (
    LubricantCatalog,
    LubricationExecution,
    LubricationPoint,
    LubricationRoute,
    LubricationRoutePoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)


class Command(BaseCommand):
    help = 'Seed advanced module data (lubrication, predictive, shutdowns)'

    def handle(self, *args, **options):
        self.stdout.write('Seeding advanced data...')
        self.now = timezone.now()
        self.company = Company.objects.get(code='MCB')
        self.technicians = list(User.objects.filter(role='TECHNICIAN', is_active=True))
        self.supervisors = list(User.objects.filter(role='SUPERVISOR', is_active=True))

        self._create_lubricants()
        self._create_lubrication_points()
        self._create_lubrication_routes()
        self._create_lubrication_history()
        self._create_oil_analysis_data()
        self._create_predictive_data()
        self._create_shutdown_data()
        self._update_checklists_with_dependencies()

        self.stdout.write(self.style.SUCCESS('Advanced data seeded successfully!'))

    # ------------------------------------------------------------------
    # Lubricant Catalog
    # ------------------------------------------------------------------
    def _create_lubricants(self):
        data = [
            ('Shell Omala S4 GX 220', 'Shell', 'ISO VG 220', 'OIL', 'VG 220', 'SYNTHETIC', 'Reductores y cárteres de chancadores', -30, 120),
            ('Shell Rimula R6 LME 5W-30', 'Shell', 'SAE 5W-30', 'OIL', '5W-30', 'SYNTHETIC', 'Motores diesel equipos móviles', -40, 150),
            ('Shell Gadus S3 V220C 2', 'Shell', 'NLGI 2', 'GREASE', 'NLGI 2', 'MINERAL', 'Rodamientos de carga pesada, descansos', -20, 140),
            ('Mobil Gear 600 XP 220', 'Mobil', 'ISO VG 220', 'OIL', 'VG 220', 'MINERAL', 'Reductores industriales', -20, 100),
            ('Mobil SHC 630', 'Mobil', 'ISO VG 220', 'OIL', 'VG 220', 'SYNTHETIC', 'Reductores alta temperatura', -40, 150),
            ('Shell Tellus S4 ME 46', 'Shell', 'ISO VG 46', 'OIL', 'VG 46', 'SYNTHETIC', 'Sistemas hidráulicos', -36, 100),
            ('Castrol Optigear BM 220', 'Castrol', 'ISO VG 220', 'OIL', 'VG 220', 'MINERAL', 'Engranajes abiertos y cerrados', -15, 110),
            ('Shell Spirax S6 AXME 75W-90', 'Shell', 'SAE 75W-90', 'OIL', '75W-90', 'SYNTHETIC', 'Transmisiones y diferenciales', -40, 130),
            ('Molykote G-N Plus', 'Dow', 'MoS2 Paste', 'PASTE', None, 'SYNTHETIC', 'Roscas de pernos alta carga, conexiones', -40, 450),
            ('Shell Gadus S2 V100 3', 'Shell', 'NLGI 3', 'GREASE', 'NLGI 3', 'MINERAL', 'Rodamientos de motores eléctricos', -20, 130),
        ]
        self.lubricants = {}
        equivs = {
            'Shell Omala S4 GX 220': ['Mobil Gear 600 XP 220', 'Castrol Optigear BM 220'],
            'Shell Gadus S3 V220C 2': ['Mobil Mobilgrease XHP 222', 'Castrol LMX'],
        }
        for name, brand, spec, ltype, visc, base, app, tmin, tmax in data:
            obj, _ = LubricantCatalog.objects.get_or_create(
                company=self.company, name=name,
                defaults=dict(
                    brand=brand, specification=spec, lubricant_type=ltype,
                    viscosity_grade=visc, base_type=base, application=app,
                    operating_temp_min=tmin, operating_temp_max=tmax,
                    approved_equivalents=equivs.get(name, []),
                ),
            )
            self.lubricants[name] = obj
        self.stdout.write(f'  Lubricants: {len(self.lubricants)}')
        self._create_thresholds()

    def _create_thresholds(self):
        # Thresholds for gear oils (ISO VG 220)
        gear_oil = self.lubricants['Shell Omala S4 GX 220']
        th_data = [
            ('VISCOSITY_40', 198, 242, 180, 264, 'cSt'),
            ('TAN', None, 1.5, None, 2.5, 'mg KOH/g'),
            ('WATER', None, 0.05, None, 0.1, '%'),
            ('FE', None, 100, None, 200, 'ppm'),
            ('CU', None, 50, None, 100, 'ppm'),
            ('SI', None, 20, None, 40, 'ppm'),
            ('CR', None, 10, None, 25, 'ppm'),
        ]
        count = 0
        for param, wmin, wmax, cmin, cmax, unit in th_data:
            OilAnalysisThreshold.objects.get_or_create(
                lubricant=gear_oil, parameter=param,
                defaults=dict(
                    warning_min=wmin, warning_max=wmax,
                    critical_min=cmin, critical_max=cmax, unit=unit,
                ),
            )
            count += 1
        # Same thresholds for Mobil equivalent
        mobil_oil = self.lubricants['Mobil Gear 600 XP 220']
        for param, wmin, wmax, cmin, cmax, unit in th_data:
            OilAnalysisThreshold.objects.get_or_create(
                lubricant=mobil_oil, parameter=param,
                defaults=dict(
                    warning_min=wmin, warning_max=wmax,
                    critical_min=cmin, critical_max=cmax, unit=unit,
                ),
            )
            count += 1
        # Hydraulic oil thresholds
        hyd_oil = self.lubricants['Shell Tellus S4 ME 46']
        hyd_th = [
            ('VISCOSITY_40', 41.4, 50.6, 38, 55, 'cSt'),
            ('WATER', None, 0.03, None, 0.08, '%'),
            ('FE', None, 50, None, 100, 'ppm'),
            ('CU', None, 30, None, 60, 'ppm'),
            ('SI', None, 15, None, 30, 'ppm'),
        ]
        for param, wmin, wmax, cmin, cmax, unit in hyd_th:
            OilAnalysisThreshold.objects.get_or_create(
                lubricant=hyd_oil, parameter=param,
                defaults=dict(
                    warning_min=wmin, warning_max=wmax,
                    critical_min=cmin, critical_max=cmax, unit=unit,
                ),
            )
            count += 1
        self.stdout.write(f'  Thresholds: {count}')

    # ------------------------------------------------------------------
    # Lubrication Points
    # ------------------------------------------------------------------
    def _create_lubrication_points(self):
        gear_oil = self.lubricants['Shell Omala S4 GX 220']
        grease_heavy = self.lubricants['Shell Gadus S3 V220C 2']
        grease_motor = self.lubricants['Shell Gadus S2 V100 3']
        hyd_oil = self.lubricants['Shell Tellus S4 ME 46']
        engine_oil = self.lubricants['Shell Rimula R6 LME 5W-30']
        paste = self.lubricants['Molykote G-N Plus']

        # (equipment_code, name, code, lubricant, method, qty, unit, capacity, freq_type, freq_days, needs_stop, safety)
        points_data = [
            # Chancador Primario
            ('CH-001', 'Cárter sistema centralizado', 'LP-CH001-001', gear_oil, 'PUMP_CENTRALIZED', 5, 'L/hr', 600, 'DAILY', 1, False, None),
            ('CH-001', 'Excéntrica - rodamiento superior', 'LP-CH001-002', grease_heavy, 'GREASE_GUN_MANUAL', 6, 'bombeadas', None, 'SHIFT', 1, False, 'Punto en zona de alto ruido. Usar protección auditiva.'),
            ('CH-001', 'Excéntrica - rodamiento inferior', 'LP-CH001-003', grease_heavy, 'GREASE_GUN_MANUAL', 6, 'bombeadas', None, 'SHIFT', 1, False, None),
            ('CH-001', 'Sello de polvo spider', 'LP-CH001-004', grease_heavy, 'GREASE_GUN_MANUAL', 4, 'bombeadas', None, 'DAILY', 1, False, None),
            ('CH-001', 'Motor principal - descanso DE', 'LP-CH001-005', grease_motor, 'GREASE_GUN_MANUAL', 3, 'bombeadas', None, 'WEEKLY', 7, True, 'Requiere LOTO. Verificar bloqueo eléctrico.'),
            ('CH-001', 'Motor principal - descanso NDE', 'LP-CH001-006', grease_motor, 'GREASE_GUN_MANUAL', 3, 'bombeadas', None, 'WEEKLY', 7, True, 'Requiere LOTO. Verificar bloqueo eléctrico.'),
            # Molino SAG
            ('MS-001', 'Sistema de lubricación de descansos', 'LP-MS001-001', gear_oil, 'PUMP_CENTRALIZED', 8, 'L/hr', 1200, 'DAILY', 1, False, None),
            ('MS-001', 'Corona - piñón engrase abierto', 'LP-MS001-002', gear_oil, 'SPRAY', 2, 'L/hr', None, 'DAILY', 1, False, 'Sistema automático. Verificar nivel del tanque.'),
            ('MS-001', 'Rodamiento motor ring - lado libre', 'LP-MS001-003', grease_heavy, 'GREASE_GUN_MANUAL', 8, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('MS-001', 'Rodamiento motor ring - lado acoplamiento', 'LP-MS001-004', grease_heavy, 'GREASE_GUN_MANUAL', 8, 'bombeadas', None, 'WEEKLY', 7, True, None),
            # Correa Transportadora
            ('CT-005', 'Polea motriz - descanso lado motor', 'LP-CT005-001', grease_heavy, 'GREASE_GUN_MANUAL', 4, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('CT-005', 'Polea motriz - descanso lado libre', 'LP-CT005-002', grease_heavy, 'GREASE_GUN_MANUAL', 4, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('CT-005', 'Polea de cola - descanso lado motor', 'LP-CT005-003', grease_heavy, 'GREASE_GUN_MANUAL', 3, 'bombeadas', None, 'WEEKLY', 7, False, None),
            ('CT-005', 'Polea de cola - descanso lado libre', 'LP-CT005-004', grease_heavy, 'GREASE_GUN_MANUAL', 3, 'bombeadas', None, 'WEEKLY', 7, False, None),
            ('CT-005', 'Reductor - cambio de aceite', 'LP-CT005-005', gear_oil, 'OIL_BATH', 45, 'L', 45, 'QUARTERLY', 90, True, 'Requiere LOTO y recipiente para aceite usado.'),
            # Generador Diesel
            ('GD-001', 'Cárter motor', 'LP-GD001-001', engine_oil, 'OIL_BATH', 120, 'L', 120, 'QUARTERLY', 90, True, 'Drenar en caliente. Cuidado con temperatura.'),
            ('GD-001', 'Turbocompresor - descansos', 'LP-GD001-002', engine_oil, 'DRIP', 0.5, 'L/hr', None, 'DAILY', 1, False, 'Verificar nivel en mirilla.'),
            # Bomba de Pulpa
            ('BP-001', 'Carcasa de rodamientos', 'LP-BP001-001', grease_heavy, 'GREASE_GUN_MANUAL', 5, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('BP-001', 'Sello mecánico - lubricación', 'LP-BP001-002', hyd_oil, 'DRIP', 0.1, 'L/hr', None, 'DAILY', 1, False, None),
            # Compresor
            ('CP-001', 'Cárter compresor', 'LP-CP001-001', gear_oil, 'OIL_BATH', 80, 'L', 80, 'SEMIANNUAL', 180, True, None),
            # Pala Hidráulica
            ('PH-001', 'Sistema hidráulico principal', 'LP-PH001-001', hyd_oil, 'PUMP_CENTRALIZED', 1200, 'L', 1200, 'QUARTERLY', 90, True, None),
            ('PH-001', 'Rodamiento giro - corona', 'LP-PH001-002', grease_heavy, 'GREASE_GUN_AUTO', 12, 'bombeadas', None, 'DAILY', 1, False, None),
            ('PH-001', 'Pines de pluma y balancín', 'LP-PH001-003', paste, 'BRUSH', 50, 'g', None, 'MONTHLY', 30, True, 'Verificar holgura antes de lubricar.'),
            # Camión Komatsu
            ('CK-001', 'Motor diesel - cárter', 'LP-CK001-001', engine_oil, 'OIL_BATH', 95, 'L', 95, 'QUARTERLY', 90, True, None),
            ('CK-001', 'Sistema hidráulico dirección', 'LP-CK001-002', hyd_oil, 'PUMP_CENTRALIZED', 200, 'L', 200, 'SEMIANNUAL', 180, True, None),
            ('CK-001', 'Articulaciones suspensión', 'LP-CK001-003', grease_heavy, 'GREASE_GUN_MANUAL', 10, 'bombeadas', None, 'WEEKLY', 7, False, None),
            # Transformador
            ('TR-001', 'Aceite dieléctrico', 'LP-TR001-001', gear_oil, 'OIL_BATH', 5000, 'L', 5000, 'ANNUAL', 365, True, 'Solo personal eléctrico calificado.'),
            # Ventilador Principal
            ('VP-001', 'Descanso lado motor', 'LP-VP001-001', grease_heavy, 'GREASE_GUN_MANUAL', 6, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('VP-001', 'Descanso lado ventilador', 'LP-VP001-002', grease_heavy, 'GREASE_GUN_MANUAL', 6, 'bombeadas', None, 'WEEKLY', 7, True, None),
            # Celda de Flotación
            ('CF-001', 'Reductor agitador', 'LP-CF001-001', gear_oil, 'OIL_BATH', 30, 'L', 30, 'SEMIANNUAL', 180, True, None),
            ('CF-001', 'Rodamiento motor agitador', 'LP-CF001-002', grease_motor, 'GREASE_GUN_MANUAL', 4, 'bombeadas', None, 'MONTHLY', 30, True, None),
            # Grúa Puente
            ('GP-001', 'Tambor de izaje - descansos', 'LP-GP001-001', grease_heavy, 'GREASE_GUN_MANUAL', 4, 'bombeadas', None, 'WEEKLY', 7, True, None),
            ('GP-001', 'Cables de acero', 'LP-GP001-002', gear_oil, 'BRUSH', 0.5, 'L', None, 'MONTHLY', 30, True, None),
        ]

        self.lub_points = {}
        for eq_code, name, code, lub, method, qty, unit, cap, freq, fdays, stop, safety in points_data:
            eq = Equipment.objects.filter(code=eq_code).first()
            if not eq:
                continue
            obj, _ = LubricationPoint.objects.get_or_create(
                code=code,
                defaults=dict(
                    equipment=eq, name=name, lubricant=lub, method=method,
                    quantity=Decimal(str(qty)), quantity_unit=unit,
                    total_capacity=Decimal(str(cap)) if cap else None,
                    frequency_type=freq, frequency_days=fdays,
                    requires_equipment_stopped=stop, safety_notes=safety,
                ),
            )
            self.lub_points[code] = obj
        self.stdout.write(f'  Lubrication Points: {len(self.lub_points)}')

    # ------------------------------------------------------------------
    # Lubrication Routes
    # ------------------------------------------------------------------
    def _create_lubrication_routes(self):
        div_pc = Division.objects.get(code='PC')
        div_mra = Division.objects.get(code='MRA')
        div_srv = Division.objects.get(code='SRV')

        routes_data = [
            ('RL-DIA-CHP', 'Ruta lubricación diaria - Chancado', div_pc, 'DAILY', 45,
             ['LP-CH001-001', 'LP-CH001-002', 'LP-CH001-003', 'LP-CH001-004', 'LP-MS001-001', 'LP-MS001-002', 'LP-GD001-002', 'LP-BP001-002']),
            ('RL-SEM-CHP', 'Ruta lubricación semanal - Chancado y Molienda', div_pc, 'WEEKLY', 90,
             ['LP-CH001-005', 'LP-CH001-006', 'LP-MS001-003', 'LP-MS001-004', 'LP-CT005-001', 'LP-CT005-002', 'LP-CT005-003', 'LP-CT005-004', 'LP-BP001-001']),
            ('RL-SEM-MRA', 'Ruta lubricación semanal - Mina', div_mra, 'WEEKLY', 60,
             ['LP-PH001-002', 'LP-CK001-003', 'LP-VP001-001', 'LP-VP001-002']),
            ('RL-MEN-MOT', 'Ruta lubricación mensual - Motores y equipos menores', div_srv, 'MONTHLY', 120,
             ['LP-CF001-002', 'LP-GP001-001', 'LP-GP001-002', 'LP-PH001-003']),
        ]

        self.routes = {}
        for code, name, div, freq, dur, point_codes in routes_data:
            route, _ = LubricationRoute.objects.get_or_create(
                code=code,
                defaults=dict(division=div, name=name, frequency_type=freq, estimated_duration_minutes=dur),
            )
            self.routes[code] = route
            for i, pc in enumerate(point_codes, 1):
                if pc in self.lub_points:
                    LubricationRoutePoint.objects.get_or_create(
                        route=route, point=self.lub_points[pc],
                        defaults=dict(order=i),
                    )
        self.stdout.write(f'  Lubrication Routes: {len(self.routes)}')

    # ------------------------------------------------------------------
    # 3 months of execution history
    # ------------------------------------------------------------------
    def _create_lubrication_history(self):
        if LubricationExecution.objects.exists():
            self.stdout.write('  Lubrication History: already seeded, skipping')
            return

        count = 0
        for point_code, point in self.lub_points.items():
            if not point.frequency_days:
                continue

            # Find which route this point belongs to
            route_assignment = point.route_assignments.first()
            route = route_assignment.route if route_assignment else None

            # Generate executions for last 90 days
            current = self.now - timedelta(days=90)
            while current < self.now:
                # Decide if executed or skipped (90% success rate)
                if random.random() < 0.90:
                    exec_status = 'COMPLETED'
                    skip_reason = None
                    qty = float(point.quantity) * random.uniform(0.9, 1.1)
                else:
                    exec_status = random.choice(['SKIPPED', 'INACCESSIBLE', 'EQUIPMENT_RUNNING'])
                    skip_reason = {
                        'SKIPPED': 'Sin stock de lubricante',
                        'INACCESSIBLE': 'Área bloqueada por trabajos en altura',
                        'EQUIPMENT_RUNNING': 'Equipo en operación, no se puede detener',
                    }.get(exec_status, '')
                    qty = None

                LubricationExecution.objects.create(
                    route=route,
                    point=point,
                    executed_by=random.choice(self.technicians),
                    executed_at=current + timedelta(hours=random.randint(7, 18)),
                    quantity_applied=Decimal(str(round(qty, 2))) if qty else None,
                    lubricant_used=point.lubricant,
                    status=exec_status,
                    skip_reason=skip_reason,
                    synced=True,
                )
                count += 1
                current += timedelta(days=point.frequency_days)

        self.stdout.write(f'  Lubrication Executions: {count}')

    # ------------------------------------------------------------------
    # Oil Analysis
    # ------------------------------------------------------------------
    def _create_oil_analysis_data(self):
        if OilAnalysisSample.objects.exists():
            self.stdout.write('  Oil Analysis: already seeded, skipping')
            return

        # Points with oil baths or centralized systems (candidates for oil analysis)
        oil_points = [p for p in self.lub_points.values()
                      if p.method in ('OIL_BATH', 'PUMP_CENTRALIZED') and p.lubricant.lubricant_type == 'OIL']

        sample_num = 1
        count = 0
        for point in oil_points[:8]:  # Pick 8 points for oil analysis
            # Generate 3-4 samples over 6 months
            for month_offset in [5, 3, 1, 0]:
                sample_date = self.now - timedelta(days=month_offset * 30)
                oil_hrs = random.randint(500, 2000)
                eq_hrs = random.randint(5000, 40000)

                # Normal degradation pattern with some alerts
                is_alert = month_offset == 0 and random.random() < 0.3
                is_critical = month_offset == 0 and random.random() < 0.1

                base_visc = 220 if 'VG 220' in point.lubricant.specification else 46
                visc_40 = base_visc * random.uniform(0.95, 1.05)
                tan_val = 0.3 + month_offset * 0.15 + random.uniform(-0.1, 0.2)
                water = 0.01 + random.uniform(0, 0.02)
                fe = random.randint(10, 60) + (month_offset * 5)
                cu = random.randint(5, 25)
                si = random.randint(3, 15)

                if is_alert:
                    tan_val = random.uniform(1.5, 2.2)
                    fe = random.randint(100, 180)
                if is_critical:
                    tan_val = random.uniform(2.5, 3.5)
                    fe = random.randint(200, 350)
                    water = random.uniform(0.1, 0.2)

                condition = 'NORMAL'
                rec_action = None
                sample_status = 'ANALYZED'
                if is_critical:
                    condition = 'CRITICAL'
                    rec_action = 'Cambio inmediato de aceite. Inspeccionar componentes internos.'
                    sample_status = 'ACTION_REQUIRED'
                elif is_alert:
                    condition = 'ALERT'
                    rec_action = 'Programar cambio de aceite. Aumentar frecuencia de muestreo.'
                    sample_status = 'ACTION_REQUIRED'
                elif tan_val > 1.0:
                    condition = 'WATCH'
                    rec_action = 'Monitorear en próximo muestreo.'

                OilAnalysisSample.objects.create(
                    lubrication_point=point,
                    sample_number=f'MCB-OA-2026-{sample_num:04d}',
                    sampled_by=random.choice(self.technicians),
                    sampled_at=sample_date,
                    sent_to_lab='Laboratorio Análisis Demo',
                    sent_at=sample_date + timedelta(days=1),
                    oil_hours=oil_hrs,
                    equipment_hours=eq_hrs,
                    status=sample_status if month_offset > 0 else ('SAMPLED' if month_offset == 0 and random.random() < 0.3 else sample_status),
                    results_received_at=sample_date + timedelta(days=7) if sample_status != 'SAMPLED' else None,
                    viscosity_40=Decimal(str(round(visc_40, 2))),
                    tan_value=Decimal(str(round(tan_val, 2))),
                    water_content_pct=Decimal(str(round(water, 3))),
                    fe_ppm=fe,
                    cu_ppm=cu,
                    si_ppm=si,
                    cr_ppm=random.randint(1, 8),
                    al_ppm=random.randint(2, 12),
                    overall_condition=condition if sample_status != 'SAMPLED' else None,
                    recommended_action=rec_action,
                )
                sample_num += 1
                count += 1

        self.stdout.write(f'  Oil Analysis Samples: {count}')

    # ------------------------------------------------------------------
    # Predictive Maintenance
    # ------------------------------------------------------------------
    def _create_predictive_data(self):
        self._create_techniques()
        self._create_measurement_points()
        self._create_predictive_routes()
        self._create_predictive_readings()

    def _create_techniques(self):
        data = [
            ('VIB', 'Análisis de Vibraciones', 'ISO 10816-3 Clase III', 'Vibrómetro SKF CMXA 80, acelerómetro triaxial', 'ISO 18436-2 Cat II'),
            ('TERM', 'Termografía Infrarroja', 'ISO 18434-1', 'Cámara FLIR T640, lente estándar', 'ISO 18436-7 Cat I'),
            ('UT', 'Ultrasonido', 'ASTM E797', 'Medidor espesor Olympus 38DL Plus', 'ASNT Level II UT'),
            ('MON', 'Monitoreo en Línea', None, 'Sensores permanentes SKF IMx-8, sistema SCADA', None),
        ]
        self.techniques = {}
        for code, name, std, equip, cert in data:
            obj, _ = PredictiveTechnique.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(name=name, standard_reference=std, required_equipment=equip, required_certification=cert),
            )
            self.techniques[code] = obj
        self.stdout.write(f'  Predictive Techniques: {len(self.techniques)}')

    def _create_measurement_points(self):
        vib = self.techniques['VIB']
        term = self.techniques['TERM']
        ut = self.techniques['UT']

        # (eq_code, name, code, technique, param, unit, direction, n_min, n_max, warn, crit, alarm, freq)
        points_data = [
            # Chancador - Vibración
            ('CH-001', 'Motor principal - DE horizontal', 'VIB-CH001-MOT-DEH', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            ('CH-001', 'Motor principal - DE vertical', 'VIB-CH001-MOT-DEV', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Vertical', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            ('CH-001', 'Motor principal - NDE horizontal', 'VIB-CH001-MOT-NDEH', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            ('CH-001', 'Excéntrica - descanso superior', 'VIB-CH001-EXC-SUP', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 6.0, 9.0, 14.0, 'UPPER', 30),
            ('CH-001', 'Excéntrica - descanso inferior', 'VIB-CH001-EXC-INF', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 6.0, 9.0, 14.0, 'UPPER', 30),
            # Chancador - Termografía
            ('CH-001', 'Motor principal - carcasa', 'TERM-CH001-MOT', term, 'temperature_c', '°C', None, 20, 80, 95, 120, 'UPPER', 60),
            ('CH-001', 'Tablero eléctrico principal', 'TERM-CH001-TAB', term, 'temperature_delta_c', '°C ΔT', None, 0, 10, 20, 35, 'UPPER', 60),
            # Molino SAG - Vibración
            ('MS-001', 'Motor ring - DE horizontal', 'VIB-MS001-MOT-DEH', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 3.5, 5.6, 9.0, 'UPPER', 30),
            ('MS-001', 'Motor ring - NDE axial', 'VIB-MS001-MOT-NDEA', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Axial', 0, 3.5, 5.6, 9.0, 'UPPER', 30),
            ('MS-001', 'Descanso carga lado alimentación', 'VIB-MS001-DESC-ALI', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 5.0, 8.0, 12.0, 'UPPER', 30),
            ('MS-001', 'Descanso carga lado descarga', 'VIB-MS001-DESC-DES', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 5.0, 8.0, 12.0, 'UPPER', 30),
            # Molino - Termografía
            ('MS-001', 'Motor ring - carcasa', 'TERM-MS001-MOT', term, 'temperature_c', '°C', None, 20, 75, 90, 115, 'UPPER', 60),
            # Bomba de Pulpa - Vibración
            ('BP-001', 'Rodamiento lado motor', 'VIB-BP001-MOT', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            ('BP-001', 'Rodamiento lado impulsor', 'VIB-BP001-IMP', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            # Generador - Vibración
            ('GD-001', 'Motor diesel - DE', 'VIB-GD001-MOT-DE', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 7.0, 11.0, 18.0, 'UPPER', 30),
            ('GD-001', 'Alternador - DE', 'VIB-GD001-ALT-DE', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            # Generador - Termografía
            ('GD-001', 'Tablero distribución', 'TERM-GD001-TAB', term, 'temperature_delta_c', '°C ΔT', None, 0, 10, 20, 35, 'UPPER', 60),
            # Correa - Ultrasonido
            ('CT-005', 'Polea motriz - espesor carcasa', 'UT-CT005-POL-MOT', ut, 'thickness_mm', 'mm', None, 15, 25, 12, 10, 'LOWER', 90),
            # Compresor - Vibración
            ('CP-001', 'Motor - DE horizontal', 'VIB-CP001-MOT-DEH', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 3.5, 5.6, 9.0, 'UPPER', 30),
            ('CP-001', 'Compresor - DE horizontal', 'VIB-CP001-COMP-DEH', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            # Pala - Termografía
            ('PH-001', 'Motor principal - carcasa', 'TERM-PH001-MOT', term, 'temperature_c', '°C', None, 20, 85, 100, 130, 'UPPER', 60),
            ('PH-001', 'Sistema hidráulico - manifold', 'TERM-PH001-HID', term, 'temperature_c', '°C', None, 30, 70, 85, 100, 'UPPER', 60),
            # Ventilador - Vibración
            ('VP-001', 'Descanso lado motor', 'VIB-VP001-MOT', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            ('VP-001', 'Descanso lado ventilador', 'VIB-VP001-VEN', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            # Transformador - Termografía
            ('TR-001', 'Bushings AT', 'TERM-TR001-BUSH', term, 'temperature_delta_c', '°C ΔT', None, 0, 8, 15, 25, 'UPPER', 90),
            ('TR-001', 'Conexiones BT', 'TERM-TR001-CONN', term, 'temperature_delta_c', '°C ΔT', None, 0, 8, 15, 25, 'UPPER', 90),
            # Celda Flotación - Vibración
            ('CF-001', 'Motor agitador - DE', 'VIB-CF001-MOT', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 4.5, 7.1, 11.2, 'UPPER', 30),
            # Espesador - Vibración
            ('ES-001', 'Motor reductor', 'VIB-ES001-MOT', vib, 'velocity_mm_s_rms', 'mm/s RMS', 'Horizontal', 0, 3.5, 5.6, 9.0, 'UPPER', 30),
            # Grúa - Ultrasonido
            ('GP-001', 'Tambor de izaje - espesor', 'UT-GP001-TAMB', ut, 'thickness_mm', 'mm', None, 18, 30, 15, 12, 'LOWER', 180),
        ]

        self.meas_points = {}
        for eq_code, name, code, tech, param, unit, direction, nmin, nmax, warn, crit, alarm, freq in points_data:
            eq = Equipment.objects.filter(code=eq_code).first()
            if not eq:
                continue
            obj, _ = MeasurementPoint.objects.get_or_create(
                code=code,
                defaults=dict(
                    equipment=eq, technique=tech, name=name,
                    location_description=f'Punto de medición en {name}',
                    parameter=param, unit=unit, direction=direction,
                    normal_min=Decimal(str(nmin)) if nmin is not None else None,
                    normal_max=Decimal(str(nmax)) if nmax is not None else None,
                    warning_value=Decimal(str(warn)),
                    critical_value=Decimal(str(crit)),
                    alarm_type=alarm, measurement_frequency_days=freq,
                ),
            )
            self.meas_points[code] = obj
        self.stdout.write(f'  Measurement Points: {len(self.meas_points)}')

    def _create_predictive_routes(self):
        div_pc = Division.objects.get(code='PC')
        div_mra = Division.objects.get(code='MRA')
        div_srv = Division.objects.get(code='SRV')
        vib = self.techniques['VIB']
        term = self.techniques['TERM']

        routes_data = [
            ('RPD-VIB-CHP', 'Ruta vibraciones mensual - Chancado y Molienda', div_pc, vib, 30, 120,
             [c for c in self.meas_points if c.startswith('VIB-CH') or c.startswith('VIB-MS') or c.startswith('VIB-BP') or c.startswith('VIB-CF') or c.startswith('VIB-ES')]),
            ('RPD-VIB-MRA', 'Ruta vibraciones mensual - Mina y Servicios', div_mra, vib, 30, 90,
             [c for c in self.meas_points if c.startswith('VIB-GD') or c.startswith('VIB-CP') or c.startswith('VIB-VP')]),
            ('RPD-TERM-PC', 'Ruta termografía bimestral - Planta', div_pc, term, 60, 90,
             [c for c in self.meas_points if c.startswith('TERM-CH') or c.startswith('TERM-MS') or c.startswith('TERM-TR')]),
            ('RPD-TERM-MRA', 'Ruta termografía bimestral - Mina', div_mra, term, 60, 60,
             [c for c in self.meas_points if c.startswith('TERM-GD') or c.startswith('TERM-PH')]),
        ]

        self.pred_routes = {}
        for code, name, div, tech, freq, dur, point_codes in routes_data:
            route, _ = PredictiveRoute.objects.get_or_create(
                code=code,
                defaults=dict(division=div, technique=tech, name=name, frequency_days=freq, estimated_duration_minutes=dur),
            )
            self.pred_routes[code] = route
            for i, pc in enumerate(point_codes, 1):
                if pc in self.meas_points:
                    PredictiveRoutePoint.objects.get_or_create(
                        route=route, point=self.meas_points[pc], defaults=dict(order=i),
                    )
        self.stdout.write(f'  Predictive Routes: {len(self.pred_routes)}')

    def _create_predictive_readings(self):
        if PredictiveReading.objects.exists():
            self.stdout.write('  Predictive Readings: already seeded, skipping')
            return

        count = 0
        wo_generated = 0

        for code, point in self.meas_points.items():
            freq = point.measurement_frequency_days
            is_degrading = random.random() < 0.15  # 15% of points show degradation

            for month_offset in range(6, -1, -1):
                reading_date = self.now - timedelta(days=month_offset * freq)

                # Base value within normal range
                if point.alarm_type == 'UPPER':
                    base = float(point.normal_max or 3) * random.uniform(0.4, 0.85)
                    if is_degrading:
                        # Gradual increase toward warning
                        degradation = (6 - month_offset) * float(point.normal_max or 3) * 0.08
                        base += degradation
                elif point.alarm_type == 'LOWER':
                    base = float(point.normal_min or 15) * random.uniform(1.0, 1.3)
                    if is_degrading:
                        degradation = (6 - month_offset) * float(point.normal_min or 15) * 0.03
                        base -= degradation
                else:
                    base = (float(point.normal_min or 0) + float(point.normal_max or 10)) / 2
                    base *= random.uniform(0.8, 1.2)

                # Add noise
                value = base + random.uniform(-0.3, 0.3)
                if value < 0:
                    value = abs(value) + 0.1

                # Evaluate condition
                condition = 'NORMAL'
                if point.alarm_type == 'UPPER':
                    if point.critical_value and value >= float(point.critical_value):
                        condition = 'CRITICAL'
                    elif point.warning_value and value >= float(point.warning_value):
                        condition = 'WARNING'
                    elif point.normal_max and value > float(point.normal_max):
                        condition = 'ALERT'
                elif point.alarm_type == 'LOWER':
                    if point.critical_value and value <= float(point.critical_value):
                        condition = 'CRITICAL'
                    elif point.warning_value and value <= float(point.warning_value):
                        condition = 'WARNING'

                reading = PredictiveReading.objects.create(
                    point=point,
                    value=Decimal(str(round(value, 3))),
                    reading_date=reading_date,
                    recorded_by=random.choice(self.technicians),
                    condition=condition,
                    synced=True,
                )

                # Generate WO for critical readings (only for recent ones)
                if condition == 'CRITICAL' and month_offset <= 1:
                    from predictive.services import _generate_corrective_wo
                    wo = _generate_corrective_wo(reading)
                    if wo:
                        wo_generated += 1

                count += 1

        self.stdout.write(f'  Predictive Readings: {count} ({wo_generated} WOs generated)')

    # ------------------------------------------------------------------
    # Shutdowns
    # ------------------------------------------------------------------
    def _create_shutdown_data(self):
        if PlannedShutdown.objects.exists():
            self.stdout.write('  Shutdowns: already seeded, skipping')
            return

        self._create_providers()
        self._create_shutdowns()

    def _create_providers(self):
        providers_data = [
            ('OEM Chancadores Demo', 'Contacto OEM', 'oem@demo.example.com', '+56 9 8765 4321', 'OEM Chancadores y Molinos', 'OC-2025-MCB-001'),
            ('Servicios Rodamientos Demo', 'Contacto Rodamientos', 'rodamientos@demo.example.com', '+56 9 7654 3210', 'Rodamientos y monitoreo de condición', 'OC-2025-MCB-002'),
            ('Grúas Demo SpA', 'Contacto Grúas', 'gruas@demo.example.com', '+56 9 6543 2109', 'Grúas de alto tonelaje (50-200 ton)', None),
            ('Laboratorio Análisis Demo', 'Contacto Laboratorio', 'laboratorio@demo.example.com', '+56 9 5432 1098', 'Laboratorio análisis de aceite y NDT', 'OC-2025-MCB-003'),
        ]
        self.providers = {}
        for name, contact, email, phone, spec, contract in providers_data:
            obj, _ = ExternalProvider.objects.get_or_create(
                company=self.company, name=name,
                defaults=dict(
                    contact_name=contact, contact_email=email, contact_phone=phone,
                    specialty=spec, contract_reference=contract,
                ),
            )
            self.providers[name] = obj
        self.stdout.write(f'  Providers: {len(self.providers)}')

    def _create_shutdowns(self):
        div_pc = Division.objects.get(code='PC')
        superintendent = User.objects.filter(role='SUPERINTENDENT').first()
        supervisor_pc = User.objects.filter(role='SUPERVISOR', division=div_pc).first()
        ch001 = Equipment.objects.get(code='CH-001')
        ms001 = Equipment.objects.get(code='MS-001')
        ct005 = Equipment.objects.get(code='CT-005')

        # --- Shutdown 1: Completed 3 months ago ---
        sd1_start = self.now - timedelta(days=90)
        sd1 = PlannedShutdown.objects.create(
            company=self.company, division=div_pc,
            name='Parada Semestral Chancado Primario - Ene 2026',
            code='SD-2026-001', shutdown_type='SEMIANNUAL',
            status='COMPLETED',
            planned_start=sd1_start, planned_end=sd1_start + timedelta(hours=48),
            actual_start=sd1_start, actual_end=sd1_start + timedelta(hours=52),
            planning_deadline=(sd1_start - timedelta(days=30)).date(),
            notification_date=(sd1_start - timedelta(days=30)).date(),
            estimated_man_hours=Decimal('240'), actual_man_hours=Decimal('268'),
            estimated_cost=Decimal('85000'), actual_cost=Decimal('92500'),
            coordinator=supervisor_pc, approved_by=superintendent,
            external_resources=['Grúa 100 ton', 'Representante OEM Metso'],
            special_permits=['LOCKOUT_TAGOUT', 'CONFINED_SPACE', 'HEIGHT'],
        )
        sd1.equipment.set([ch001, ct005])

        # Phases for SD1
        phases_sd1 = [
            ('Preparación y Seguridad', sd1_start, sd1_start + timedelta(hours=4), 'COMPLETED'),
            ('Desmontaje', sd1_start + timedelta(hours=4), sd1_start + timedelta(hours=16), 'COMPLETED'),
            ('Inspección', sd1_start + timedelta(hours=16), sd1_start + timedelta(hours=24), 'COMPLETED'),
            ('Reparación y Reemplazo', sd1_start + timedelta(hours=24), sd1_start + timedelta(hours=40), 'COMPLETED'),
            ('Montaje y Comisionamiento', sd1_start + timedelta(hours=40), sd1_start + timedelta(hours=48), 'COMPLETED'),
        ]
        sd1_phases = []
        for i, (name, ps, pe, st) in enumerate(phases_sd1, 1):
            p = ShutdownPhase.objects.create(
                shutdown=sd1, name=name, order=i,
                planned_start=ps, planned_end=pe,
                actual_start=ps + timedelta(minutes=random.randint(-30, 60)),
                actual_end=pe + timedelta(minutes=random.randint(-30, 120)),
                status=st,
            )
            sd1_phases.append(p)

        # Create WOs for SD1 and link them
        wo_counter_base = WorkOrder.objects.count() + 1
        sd1_swos = []
        wo_data_sd1 = [
            (0, 1, 'Bloqueo LOTO y preparación de área', 2, 'CLOSED'),
            (1, 1, 'Desmontaje de guardas y protecciones', 4, 'CLOSED'),
            (1, 2, 'Desmontaje de revestimientos mandíbula', 8, 'CLOSED'),
            (2, 1, 'Inspección de excéntrica y descansos', 4, 'CLOSED'),
            (2, 2, 'Inspección de estructura y pernos', 3, 'CLOSED'),
            (2, 3, 'Medición de desgaste de revestimientos', 2, 'CLOSED'),
            (3, 1, 'Reemplazo de revestimientos mandíbula fija', 8, 'CLOSED'),
            (3, 2, 'Reemplazo de revestimientos mandíbula móvil', 8, 'CLOSED'),
            (3, 3, 'Cambio de aceite sistema centralizado', 4, 'CLOSED'),
            (3, 4, 'Reparación de sellos de polvo', 3, 'CLOSED'),
            (4, 1, 'Montaje de guardas y protecciones', 4, 'CLOSED'),
            (4, 2, 'Pruebas en vacío y comisionamiento', 4, 'CLOSED'),
            (4, 3, 'Prueba con carga y liberación', 3, 'CLOSED'),
        ]
        for phase_idx, seq, title, hours, wo_status in wo_data_sd1:
            wo_num = f'WO-2026-{wo_counter_base:06d}'
            wo_counter_base += 1
            phase = sd1_phases[phase_idx]
            wo = WorkOrder.objects.create(
                number=wo_num, company=self.company, division=div_pc,
                equipment=ch001, maintenance_type='PM_TIME',
                priority='HIGH', status=wo_status, title=title,
                description=f'Parada SD-2026-001: {title}',
                window_start=phase.planned_start, window_ideal=phase.planned_start,
                window_end=phase.planned_end,
                assigned_to=random.choice(self.technicians),
                estimated_hours=Decimal(str(hours)),
                actual_hours=Decimal(str(hours * random.uniform(0.8, 1.3))),
                started_at=phase.actual_start, completed_at=phase.actual_end,
                closed_at=phase.actual_end + timedelta(hours=2), closed_by=supervisor_pc,
                requested_by=supervisor_pc,
            )
            swo = ShutdownWorkOrder.objects.create(
                shutdown=sd1, phase=phase, work_order=wo, sequence=seq,
            )
            sd1_swos.append(swo)

        # Set dependencies: each phase depends on previous phase's last task
        for i in range(1, len(sd1_swos)):
            prev_phase_idx = wo_data_sd1[i - 1][0]
            curr_phase_idx = wo_data_sd1[i][0]
            if curr_phase_idx > prev_phase_idx:
                # Find last swo of previous phase
                prev_swos = [s for j, s in enumerate(sd1_swos) if wo_data_sd1[j][0] == prev_phase_idx]
                if prev_swos:
                    sd1_swos[i].depends_on.add(prev_swos[-1])

        # Mark critical path tasks
        critical_indices = [0, 2, 3, 6, 7, 11, 12]  # longest chain
        for idx in critical_indices:
            if idx < len(sd1_swos):
                sd1_swos[idx].is_critical_path = True
                sd1_swos[idx].save(update_fields=['is_critical_path'])

        # Resources for SD1
        ShutdownResource.objects.create(
            shutdown=sd1, resource_type='CRANE', description='Grúa telescópica 100 ton',
            provider=self.providers['Grúas Demo SpA'], quantity=1,
            required_from=sd1_start + timedelta(hours=4), required_until=sd1_start + timedelta(hours=44),
            confirmed=True, cost_estimate=Decimal('15000'),
        )
        ShutdownResource.objects.create(
            shutdown=sd1, resource_type='OEM_REPRESENTATIVE', description='Representante Metso - Especialista excéntricas',
            provider=self.providers['OEM Chancadores Demo'], quantity=1,
            required_from=sd1_start + timedelta(hours=16), required_until=sd1_start + timedelta(hours=40),
            confirmed=True, cost_estimate=Decimal('8000'),
        )
        ShutdownResource.objects.create(
            shutdown=sd1, resource_type='INTERNAL_CREW', description='Cuadrilla mecánica refuerzo (4 personas)',
            quantity=4, required_from=sd1_start, required_until=sd1_start + timedelta(hours=48),
            confirmed=True,
        )

        self.stdout.write(f'  Shutdown SD-2026-001 (completed): {len(sd1_swos)} WOs, {len(sd1_phases)} phases')

        # --- Shutdown 2: Planning for 2 months from now ---
        sd2_start = self.now + timedelta(days=60)
        sd2 = PlannedShutdown.objects.create(
            company=self.company, division=div_pc,
            name='Parada Semestral Chancado y Molienda - Jul 2026',
            code='SD-2026-002', shutdown_type='SEMIANNUAL',
            status='PLANNING',
            planned_start=sd2_start, planned_end=sd2_start + timedelta(hours=72),
            planning_deadline=(sd2_start - timedelta(days=30)).date(),
            notification_date=(sd2_start - timedelta(days=30)).date(),
            estimated_man_hours=Decimal('360'),
            estimated_cost=Decimal('125000'),
            coordinator=supervisor_pc,
            external_resources=['Grúa 100 ton', 'Representante OEM Metso', 'Camión pluma 30 ton'],
            special_permits=['LOCKOUT_TAGOUT', 'CONFINED_SPACE', 'HEIGHT', 'HOT_WORK'],
        )
        sd2.equipment.set([ch001, ms001, ct005])

        # Phases for SD2
        sd2_phases_data = [
            ('Preparación, Bloqueo y Seguridad', sd2_start, sd2_start + timedelta(hours=6)),
            ('Desmontaje Chancador', sd2_start + timedelta(hours=6), sd2_start + timedelta(hours=18)),
            ('Desmontaje Molino SAG', sd2_start + timedelta(hours=6), sd2_start + timedelta(hours=20)),
            ('Inspección y Mediciones', sd2_start + timedelta(hours=20), sd2_start + timedelta(hours=30)),
            ('Reparaciones y Reemplazos', sd2_start + timedelta(hours=30), sd2_start + timedelta(hours=54)),
            ('Montaje y Armado', sd2_start + timedelta(hours=54), sd2_start + timedelta(hours=66)),
            ('Comisionamiento y Pruebas', sd2_start + timedelta(hours=66), sd2_start + timedelta(hours=72)),
        ]
        for i, (name, ps, pe) in enumerate(sd2_phases_data, 1):
            ShutdownPhase.objects.create(shutdown=sd2, name=name, order=i, planned_start=ps, planned_end=pe)

        # Resources for SD2 (some not yet confirmed)
        ShutdownResource.objects.create(
            shutdown=sd2, resource_type='CRANE', description='Grúa telescópica 100 ton',
            provider=self.providers['Grúas Demo SpA'], quantity=1,
            required_from=sd2_start + timedelta(hours=6), required_until=sd2_start + timedelta(hours=66),
            confirmed=False, cost_estimate=Decimal('22000'),
        )
        ShutdownResource.objects.create(
            shutdown=sd2, resource_type='OEM_REPRESENTATIVE', description='Representante Metso - Chancador + Molino',
            provider=self.providers['OEM Chancadores Demo'], quantity=2,
            required_from=sd2_start + timedelta(hours=20), required_until=sd2_start + timedelta(hours=54),
            confirmed=True, cost_estimate=Decimal('16000'),
        )
        ShutdownResource.objects.create(
            shutdown=sd2, resource_type='CONTRACTOR', description='Empresa soldadura estructural',
            quantity=3, required_from=sd2_start + timedelta(hours=30), required_until=sd2_start + timedelta(hours=54),
            confirmed=False, cost_estimate=Decimal('12000'),
        )
        ShutdownResource.objects.create(
            shutdown=sd2, resource_type='SPECIAL_TOOL', description='Llave de torque hidráulica 2500 Nm',
            quantity=1, required_from=sd2_start + timedelta(hours=54), required_until=sd2_start + timedelta(hours=66),
            confirmed=True,
        )

        self.stdout.write(f'  Shutdown SD-2026-002 (planning): 7 phases, 4 resources')

    # ------------------------------------------------------------------
    # Update existing checklists with groups and dependencies
    # ------------------------------------------------------------------
    def _update_checklists_with_dependencies(self):
        # Update the PM-SEM-002 overhaul procedure with groups and dependencies
        # Post-2.A.6.c: lookup via M2M reverse ``plans`` (renombrado
        # de ``plans_link`` en migración 0016).
        proc = MaintenanceProcedure.objects.filter(plans__code='PM-SEM-002').first()
        if not proc:
            self.stdout.write('  Checklist dependencies: PM-SEM-002 not found, skipping')
            return

        steps = list(proc.checklist_items.order_by('order'))
        if not steps or steps[0].group_name:
            self.stdout.write('  Checklist dependencies: already updated, skipping')
            return

        # Assign groups based on the overhaul procedure phases
        group_map = {
            1: 'Preparación y Seguridad',
            2: 'Preparación y Seguridad',
            3: 'Inspección Mecánica',
            4: 'Inspección Mecánica',
            5: 'Inspección Mecánica',
            6: 'Inspección Mecánica',
            7: 'Inspección Mecánica',
            8: 'Inspección Mecánica',
            9: 'Inspección Eléctrica',
            10: 'Evidencia y Documentación',
            11: 'Evidencia y Documentación',
            12: 'Informe Final',
            13: 'Informe Final',
        }

        prev_step = None
        for step in steps:
            step.group_name = group_map.get(step.order, None)

            # Steps 3+ depend on step 1 (LOTO)
            if step.order >= 3 and steps[0]:
                step.depends_on = steps[0]

            # Inspection step with WO generation
            if step.order == 3:  # "Medir desgaste de revestimientos"
                step.can_generate_work_order = True
                step.wo_generation_condition = 'OUT_OF_SPEC'
                step.wo_template_title = 'Reemplazo de revestimientos - Desgaste fuera de especificación'
                step.wo_template_priority = 'HIGH'
                step.wo_template_type = 'CM_PLANNED'

            if step.order == 4:  # Torque check
                step.can_generate_work_order = True
                step.wo_generation_condition = 'OUT_OF_SPEC'
                step.wo_template_title = 'Retorqueo de pernos de anclaje - Valores fuera de rango'
                step.wo_template_priority = 'MEDIUM'
                step.wo_template_type = 'CM_PLANNED'

            # Selection step (estado general) — manual WO generation
            if step.order == len(steps) and step.step_type == 'SELECTION':
                step.can_generate_work_order = True
                step.wo_generation_condition = 'MANUAL'
                step.wo_template_title = 'Acción correctiva post-overhaul'
                step.wo_template_priority = 'MEDIUM'
                step.wo_template_type = 'CM_PLANNED'

            # Add estimated durations
            duration_map = {1: 15, 2: 10, 3: 30, 4: 20, 5: 15, 6: 20, 7: 20, 8: 20, 9: 30, 10: 10, 11: 10, 12: 20, 13: 15}
            step.estimated_duration_minutes = duration_map.get(step.order, 15)

            step.save()

        self.stdout.write(f'  Checklist dependencies: updated {len(steps)} steps in PM-SEM-002')
