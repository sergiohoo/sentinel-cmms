"""
Management command that seeds a realistic crushing-plant maintenance demo
for Sentinel CMMS.

This dataset mirrors the structure of a Chilean copper mining crushing plant
(primary gyratory + 3 secondary cones + 4 tertiary cones + screens + conveyors)
following industry-standard practices: Metso/FLSmidth equipment models,
ISO 10816-3 vibration thresholds, ISO 14224 failure taxonomy, NLGI grease
specifications, and the typical KPIs that maintenance superintendents
report (DM, MTBF, MTTR, PMP compliance).

All data is fictional. The fictional company "Minera Demo Norte S.A." and
its facilities are used for demonstration only.

Usage:
    python manage.py seed_chancado_demo
    python manage.py seed_chancado_demo --reset   # wipe & reseed

After running, log in as one of the seeded users (password: DemoLocal2026!):
    admin          - Platform Admin (tenant/SAP configuration)
    carlos.munoz   - Superintendent
    patricia.vega  - Planner
    ana.riquelme   - Supervisor (turn A)
    juan.perez     - Mechanical technician
    roberto.salinas- Predictive analyst
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import CrewAssignment, Shift, Specialty, User
from assets.models import (
    Component,
    Equipment,
    EquipmentDocument,
    EquipmentMeter,
    MeterReading,
    SystemCategory,
)
from core.models import Alert, Area, Company, Division
from inventory.models import SparePart, StockLevel, StockMovement, Warehouse
from lubrication.models import (
    LubricantCatalog,
    LubricationExecution,
    LubricationPoint,
    LubricationRoute,
    LubricationRoutePoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)
from maintenance.models import (
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    MaintenanceType,
    PlanProcedure,
    RemedyCode,
    WorkOrder,
    WorkOrderStatusLog,
)
from maintenance.services import create_or_replace_procedure_snapshot
from predictive.models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRoutePoint,
    PredictiveRouteExecution,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaReading,
    ScadaSourceSystem,
    ScadaTag,
    UnitOfMeasure,
)
from predictive.services import evaluate_scada_reading
from shutdowns.models import (
    ExternalProvider,
    PlannedShutdown,
    ShutdownPhase,
    ShutdownResource,
    ShutdownWorkOrder,
)


from core.demo import DEMO_PASSWORD  # noqa: E402  (env DEMO_PASSWORD)
COMPANY_CODE = 'MDN'


class Command(BaseCommand):
    help = 'Seed the database with a realistic crushing-plant demo (Sentinel CMMS).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Wipe the demo company and reseed from scratch.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        self.now = timezone.now()
        random.seed(42)  # deterministic demo data

        # Silence the audit-log signals during seeding. Cascading deletes from
        # Company.delete() in _reset() would otherwise enqueue AuditLog rows
        # that reference the just-deleted company, breaking the COMMIT with an
        # IntegrityError. Seeding is a non-interactive admin operation that
        # legitimately bypasses audit; restored at the end.
        from core import audit as _audit
        _saved_write = _audit._write_entry
        _audit._write_entry = lambda *a, **kw: None
        try:
            self._seed(options)
        finally:
            _audit._write_entry = _saved_write

    def _seed(self, options):
        if options['reset']:
            self._reset()

        self.stdout.write(self.style.NOTICE('Seeding crushing-plant demo...'))

        self._create_company()
        self._seed_unit_of_measure_catalog()
        self._create_specialties()
        self._create_division_and_areas()
        self._create_users()
        self._create_shifts_and_crews()
        self._create_system_categories()
        self._create_equipment_hierarchy()
        self._create_meters_and_readings()
        self._create_scada_source_systems()
        self._create_scada_tags()
        self._create_scada_alarms()
        self._create_failure_taxonomy()
        self._create_maintenance_plans()
        self._create_lubrication_program()
        self._create_oil_thresholds()
        self._create_predictive_program()
        self._create_range_measurement_point()
        self._create_warehouses_and_inventory()
        self._create_work_orders()
        self._create_corrective_closed_work_orders()
        self._create_shutdowns()
        self._create_checklist_responses()
        self._create_oil_analysis_samples()
        self._create_equipment_documents()
        self._create_predictive_executions()
        self._create_scada_readings()
        self._link_spares_to_equipment()
        self._link_stock_movements_to_work_orders()
        self._create_alerts()

        self.stdout.write(self.style.SUCCESS(
            f'Crushing-plant demo seeded. Login with any user / password: {DEMO_PASSWORD}'
        ))

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------
    def _reset(self):
        self.stdout.write(self.style.WARNING('Resetting demo company...'))
        company = Company.objects.filter(code=COMPANY_CODE).first()
        if company is None:
            return
        # Some lubrication FKs are PROTECT, so cascading from Company would
        # raise ProtectedError. Delete the protected branches first in the
        # right order, then let Company.delete() cascade the rest.
        # Filter by lubricant catalog company (not by point's equipment chain)
        # so orphaned executions/points from a prior failed reset also get
        # captured — equipment may be gone while their lubrication FKs remain.
        LubricationExecution.objects.filter(
            lubricant_used__company=company,
        ).delete()
        LubricationPoint.objects.filter(
            lubricant__company=company,
        ).delete()
        LubricantCatalog.objects.filter(company=company).delete()
        company.delete()

    # ------------------------------------------------------------------
    # Company / structure
    # ------------------------------------------------------------------
    def _create_company(self):
        self.company, _ = Company.objects.get_or_create(
            code=COMPANY_CODE,
            defaults=dict(
                name='Minera Demo Norte S.A.',
                industry=Company.Industry.MINING,
                industry_profile=Company.IndustryProfile.MINING_CRUSHING,
                timezone='America/Santiago',
                language='es',
            ),
        )
        # Always force the profile in case the demo company already exists
        # from an older seed run.
        if self.company.industry_profile != Company.IndustryProfile.MINING_CRUSHING:
            self.company.industry_profile = Company.IndustryProfile.MINING_CRUSHING
            self.company.save(update_fields=['industry_profile'])
        self.stdout.write(f'  Company: {self.company}')

    def _create_specialties(self):
        from accounts.specialties import ensure_default_specialties
        self.specialties = ensure_default_specialties(self.company)

    def _create_division_and_areas(self):
        self.division, _ = Division.objects.get_or_create(
            company=self.company,
            code='FDN',
            defaults=dict(
                name='Faena Demo Norte',
                location_description='Sierra Gorda, Región de Antofagasta (ficticio)',
                latitude=Decimal('-22.8870'),
                longitude=Decimal('-69.3210'),
            ),
        )
        area_specs = [
            ('CHP', 'Chancado Primario'),
            ('CHS', 'Chancado Secundario'),
            ('CHT', 'Chancado Terciario'),
            ('AUX', 'Sistemas Auxiliares (Lubricación e Hidráulica)'),
            ('HCC', 'Harneros y Cintas'),
        ]
        self.areas = {}
        for code, name in area_specs:
            area, _ = Area.objects.get_or_create(
                division=self.division,
                code=code,
                defaults=dict(name=name),
            )
            self.areas[code] = area
        self.stdout.write(f'  Division + areas: {len(self.areas)}')

    # ------------------------------------------------------------------
    # Users / shifts / crews
    # ------------------------------------------------------------------
    def _create_users(self):
        # Platform admin is not scoped to a company/division — it can manage
        # every tenant from the /admin panel (companies, divisions, users, SAP).
        admin, admin_created = User.objects.get_or_create(
            username='admin',
            defaults=dict(
                first_name='Platform',
                last_name='Admin',
                email='admin@sentinel-cmms.local',
                company=None,
                division=None,
                role=User.Role.PLATFORM_ADMIN,
                employee_code='ADMIN-0000',
                is_staff=True,
                is_superuser=True,
                preferred_language='es',
            ),
        )
        if admin_created:
            admin.set_password(DEMO_PASSWORD)
            admin.save()

        user_specs = [
            ('carlos.munoz', 'Carlos', 'Muñoz', User.Role.SUPERINTENDENT, 'EMP-0001', None),
            ('patricia.vega', 'Patricia', 'Vega', User.Role.PLANNER, 'EMP-0002', None),
            ('ana.riquelme', 'Ana', 'Riquelme', User.Role.SUPERVISOR, 'EMP-0003', 'MECHANICAL'),
            ('diego.torres', 'Diego', 'Torres', User.Role.SUPERVISOR, 'EMP-0004', 'ELECTRICAL'),
            ('juan.perez', 'Juan', 'Pérez', User.Role.TECHNICIAN, 'EMP-0010', 'MECHANICAL'),
            ('maria.soto', 'María', 'Soto', User.Role.TECHNICIAN, 'EMP-0011', 'MECHANICAL'),
            ('pedro.munoz', 'Pedro', 'Muñoz', User.Role.TECHNICIAN, 'EMP-0012', 'HYDRAULIC'),
            ('carlos.lagos', 'Carlos', 'Lagos', User.Role.TECHNICIAN, 'EMP-0013', 'ELECTRICAL'),
            ('roberto.salinas', 'Roberto', 'Salinas', User.Role.TECHNICIAN, 'EMP-0014', 'INSTRUMENTATION'),
            ('felipe.reyes', 'Felipe', 'Reyes', User.Role.TECHNICIAN, 'EMP-0015', 'GENERAL'),
        ]
        self.users = {}
        for username, first, last, role, code, specialty in user_specs:
            user, created = User.objects.get_or_create(
                username=username,
                defaults=dict(
                    first_name=first,
                    last_name=last,
                    email=f'{username}@demo.example.com',
                    company=self.company,
                    division=self.division,
                    role=role,
                    employee_code=code,
                    is_field_worker=role == User.Role.TECHNICIAN,
                    preferred_language='es',
                ),
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            if specialty and specialty in self.specialties:
                user.specialties.add(self.specialties[specialty])
            self.users[username] = user
        self.users['admin'] = admin
        self.stdout.write(f'  Users: {len(self.users)} (incl. platform admin)')

    def _create_shifts_and_crews(self):
        shift_specs = [
            ('Turno A (día)', '07:00', '19:00', 7, 7),
            ('Turno B (noche)', '19:00', '07:00', 7, 7),
            ('Administrativo', '08:00', '17:00', 5, 2),
        ]
        self.shifts = {}
        for name, start, end, days_on, days_off in shift_specs:
            shift, _ = Shift.objects.get_or_create(
                division=self.division,
                name=name,
                defaults=dict(
                    start_time=start,
                    end_time=end,
                    days_on=days_on,
                    days_off=days_off,
                ),
            )
            self.shifts[name] = shift

        crew_assignments = [
            ('juan.perez', 'Turno A (día)', 'ana.riquelme'),
            ('maria.soto', 'Turno A (día)', 'ana.riquelme'),
            ('pedro.munoz', 'Turno A (día)', 'ana.riquelme'),
            ('carlos.lagos', 'Turno B (noche)', 'diego.torres'),
            ('roberto.salinas', 'Administrativo', None),
            ('felipe.reyes', 'Turno B (noche)', 'diego.torres'),
        ]
        for username, shift_name, supervisor_name in crew_assignments:
            CrewAssignment.objects.get_or_create(
                user=self.users[username],
                shift=self.shifts[shift_name],
                defaults=dict(
                    supervisor=self.users.get(supervisor_name) if supervisor_name else None,
                    start_date=date.today() - timedelta(days=180),
                ),
            )

    # ------------------------------------------------------------------
    # Equipment hierarchy (mirrors PDF section 1)
    # ------------------------------------------------------------------
    def _create_system_categories(self):
        cats = [
            ('CRSH', 'Chancado'),
            ('LUBR', 'Lubricación e Hidráulica'),
            ('CONV', 'Transporte de Material'),
            ('SCRN', 'Clasificación / Harneros'),
            ('ELEC', 'Eléctricos / Motores'),
            # Etapa D upgrade — extra catalog entries exercised in demo.
            ('HYD',  'Sistema Hidráulico'),
            ('EMT',  'Sistema Eléctrico MT'),
        ]
        self.cats = {}
        for code, name in cats:
            obj, _ = SystemCategory.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(name=name),
            )
            self.cats[code] = obj

    def _create_equipment_hierarchy(self):
        self.equipment = {}

        # ---- Chancado Primario ----
        primary_components = [
            ('MT', 'Motor principal (600 kW)'),
            ('HID', 'Sistema hidráulico CSS y trampas'),
            ('LUB', 'Sistema centralizado de lubricación'),
            ('SPI', 'Araña (spider) y bujes'),
            ('MAN', 'Manto de trituración'),
            ('CON', 'Cóncavos superiores e inferiores'),
            ('EJE', 'Eje principal (main shaft)'),
            ('EXC', 'Conjunto excéntrica + buje'),
            ('TLV', 'Tolva de gruesos y blindajes'),
            ('AF',  'Apron feeder'),
        ]
        self._mk_equipment(
            code='CHP-001',
            name='Chancador Giratorio Primario',
            area='CHP',
            category='CRSH',
            brand='Metso',
            model='Superior MKIII 60-89',
            criticality=Equipment.Criticality.A_CRITICAL,
            rated_power='600 kW',
            rated_capacity='4500 t/h',
            operating='Apertura ~1370 mm. CSS de descarga 130-160 mm.',
            components=primary_components,
        )

        # ---- Chancado Secundario (3 unidades) ----
        cone_components = [
            ('MT',  'Motor principal (750 kW)'),
            ('HID', 'Sistema hidráulico CSS y trampas'),
            ('LUB', 'Sistema centralizado de lubricación'),
            ('MAN', 'Manto de trituración'),
            ('CON', 'Cóncavos'),
            ('EXC', 'Excéntrica + buje principal'),
            ('CTJ', 'Contraeje y rodamientos'),
            ('BWL', 'Anillo bowl y ring gear'),
            ('SLP', 'Sello de polvo / laberinto'),
        ]
        for n in (201, 202, 203):
            self._mk_equipment(
                code=f'CHS-{n}',
                name=f'Chancador Cono Secundario CHS-{n}',
                area='CHS',
                category='CRSH',
                brand='Metso',
                model='Nordberg MP1000',
                criticality=Equipment.Criticality.A_CRITICAL,
                rated_power='750 kW',
                rated_capacity='1800 t/h',
                operating='CSS ajustable 25-45 mm. Bowl giratorio para alimentación uniforme.',
                components=cone_components,
            )

        # ---- Chancado Terciario (4 unidades) ----
        for n in (301, 302, 303, 304):
            model = 'Nordberg MP1000' if n in (301, 302) else 'Nordberg HP800'
            self._mk_equipment(
                code=f'CHT-{n}',
                name=f'Chancador Cono Terciario CHT-{n}',
                area='CHT',
                category='CRSH',
                brand='Metso',
                model=model,
                criticality=Equipment.Criticality.B_IMPORTANT,
                rated_power='600 kW',
                rated_capacity='1200 t/h',
                operating='CSS 10-20 mm. Circuito cerrado con harneros vibratorios. Mantos Mn 18-22%.',
                components=cone_components,
            )

        # ---- Harneros vibratorios ----
        for n in (401, 402, 403):
            self._mk_equipment(
                code=f'HRV-{n}',
                name=f'Harnero Vibratorio HRV-{n}',
                area='HCC',
                category='SCRN',
                brand='Metso',
                model='ES-303',
                criticality=Equipment.Criticality.B_IMPORTANT,
                rated_power='75 kW',
                rated_capacity='Mallas 12 y 19 mm',
                operating='Mantas de poliuretano. Monitoreo de vibración en línea.',
                components=[
                    ('MT', 'Motor vibrador 1'),
                    ('VIB', 'Vibrador 2'),
                    ('RES', 'Resortes y aisladores'),
                    ('MAL', 'Mallas / mantas de cribado'),
                ],
            )

        # ---- Cintas transportadoras ----
        belts = [
            ('CIN-501', 'Cinta Alimentación Primario',  '1800 mm', '2.5 m/s'),
            ('CIN-502', 'Cinta Descarga Primario',      '1800 mm', '3.0 m/s'),
            ('CIN-503', 'Cinta Alimentación Secund.',   '1500 mm', '3.0 m/s'),
            ('CIN-504', 'Cinta Oversize Terciario',     '1200 mm', '2.5 m/s'),
            ('CIN-505', 'Cinta Producto Final',         '1500 mm', '3.5 m/s'),
        ]
        for code, name, ancho, vel in belts:
            self._mk_equipment(
                code=code,
                name=name,
                area='HCC',
                category='CONV',
                brand='Continental',
                model='Steel Cord ST-1600',
                criticality=Equipment.Criticality.B_IMPORTANT,
                rated_power='250 kW',
                rated_capacity=f'Ancho {ancho}, vel {vel}',
                operating='Monitoreo de desalineación, temperatura rodamiento y rotura.',
                components=[
                    ('MT',  'Motor de accionamiento'),
                    ('RED', 'Reductor'),
                    ('TAM', 'Tambor motriz / cola'),
                    ('ROD', 'Rodillos portantes y de retorno'),
                    ('ESC', 'Scrapers / raspadores'),
                ],
            )

        self.stdout.write(f'  Equipment: {len(self.equipment)}')

    def _mk_equipment(
        self,
        *,
        code,
        name,
        area,
        category,
        brand,
        model,
        criticality,
        rated_power,
        rated_capacity,
        operating,
        components,
    ):
        # Scope get_or_create por area (tenant): Equipment.code dejó de ser
        # unique=True global (anti-pattern multi-tenant), así que filtrar
        # solo por code podía retornar un equipo de OTRO tenant con mismo
        # código (ej. ANDINA.CHP-001 vs MDN.CHP-001) y dejaba el reseed
        # de MDN con cero equipos. Ver LOG-DEBUG entrada 2026-05-04.
        eq, _ = Equipment.objects.get_or_create(
            area=self.areas[area],
            code=code,
            defaults=dict(
                system_category=self.cats[category],
                name=name,
                brand=brand,
                model=model,
                manufacturer=brand,
                criticality=criticality,
                status=Equipment.Status.OPERATIONAL,
                rated_power=rated_power,
                rated_capacity=rated_capacity,
                operating_conditions=operating,
                qr_code=f'QR-{code}',
                year_installed=2018,
            ),
        )
        for comp_code, comp_name in components:
            Component.objects.get_or_create(
                equipment=eq,
                code=f'{code}-{comp_code}',
                defaults=dict(name=comp_name),
            )
        self.equipment[code] = eq

    # ------------------------------------------------------------------
    # Meters & readings (90-day history with realistic trends)
    # ------------------------------------------------------------------
    def _create_meters_and_readings(self):
        # Define meter templates per equipment family
        crusher_meters = [
            ('horas_operacion', 'h'),
            ('toneladas_procesadas', 't'),
            ('temp_aceite_lub_entrada', '°C'),
            ('temp_aceite_lub_salida', '°C'),
            ('presion_aceite_lub', 'bar'),
            ('temp_cojinete_excentrica', '°C'),
            ('vibracion_rms', 'mm/s'),
            ('css_actual', 'mm'),
        ]
        belt_meters = [
            ('horas_operacion', 'h'),
            ('temp_rodamiento_motriz', '°C'),
            ('vibracion_rms', 'mm/s'),
        ]
        self.meters = {}
        crusher_codes = [c for c in self.equipment if c.startswith(('CHP', 'CHS', 'CHT'))]
        belt_codes = [c for c in self.equipment if c.startswith('CIN')]

        for code in crusher_codes:
            for mname, unit in crusher_meters:
                m, _ = EquipmentMeter.objects.get_or_create(
                    equipment=self.equipment[code],
                    name=mname,
                    defaults=dict(unit=unit),
                )
                self.meters[(code, mname)] = m

        for code in belt_codes:
            for mname, unit in belt_meters:
                m, _ = EquipmentMeter.objects.get_or_create(
                    equipment=self.equipment[code],
                    name=mname,
                    defaults=dict(unit=unit),
                )
                self.meters[(code, mname)] = m

        # Generate readings (daily for last 90 days = 90 readings/meter).
        # Wipe existing readings for these meters first so the seed is
        # fully idempotent on repeated runs without --reset.
        MeterReading.objects.filter(meter__in=self.meters.values()).delete()
        days = 90
        for (eq_code, mname), meter in self.meters.items():
            base, daily_step, noise = self._meter_baseline(eq_code, mname)
            for d in range(days, 0, -1):
                ts = self.now - timedelta(days=d, hours=random.randint(0, 23))
                value = base + daily_step * (days - d) + random.uniform(-noise, noise)
                # Inject anomaly windows for the demo storyline
                value = self._inject_anomaly(eq_code, mname, d, value)
                MeterReading.objects.create(
                    meter=meter,
                    value=Decimal(str(round(value, 2))),
                    reading_date=ts,
                    source=MeterReading.Source.AUTOMATIC,
                )
            # Update current_reading on the meter
            last = MeterReading.objects.filter(meter=meter).order_by('-reading_date').first()
            if last:
                meter.current_reading = last.value
                meter.last_reading_date = last.reading_date
                meter.save(update_fields=['current_reading', 'last_reading_date'])
        self.stdout.write(f'  Meters: {len(self.meters)} (with {days}d history)')

    @staticmethod
    def _meter_baseline(eq_code: str, mname: str):
        """Return (base_value, per_day_increment, noise) for a meter."""
        if mname == 'horas_operacion':
            # CHP-001 close to 10000h overhaul; others vary
            if eq_code == 'CHP-001':
                return (8500.0, 22.0, 0.5)
            return (random.uniform(4000, 7000), 22.0, 0.5)
        if mname == 'toneladas_procesadas':
            return (random.uniform(2_000_000, 4_000_000), 25_000.0, 1500.0)
        if mname in ('temp_aceite_lub_entrada',):
            return (40.0, 0.0, 2.5)
        if mname == 'temp_aceite_lub_salida':
            return (55.0, 0.0, 3.0)
        if mname == 'presion_aceite_lub':
            return (3.0, 0.0, 0.3)
        if mname == 'temp_cojinete_excentrica':
            return (62.0, 0.0, 3.5)
        if mname == 'vibracion_rms':
            return (3.0, 0.0, 0.4)
        if mname == 'css_actual':
            return (35.0, 0.0, 0.5)
        if mname == 'temp_rodamiento_motriz':
            return (58.0, 0.0, 3.0)
        return (0.0, 0.0, 0.0)

    @staticmethod
    def _inject_anomaly(eq_code: str, mname: str, day_back: int, value: float) -> float:
        """Inject demo storyline anomalies."""
        # CHS-202: vibration trending up over the last 15 days
        if eq_code == 'CHS-202' and mname == 'vibracion_rms' and day_back <= 15:
            return value + (15 - day_back) * 0.06
        # CHT-303: oil temperature spikes intermittently last 7 days
        if eq_code == 'CHT-303' and mname == 'temp_aceite_lub_salida' and day_back <= 7:
            if day_back % 2 == 0:
                return value + 12.0
        # CHS-201: rising filter dP would not be a meter; skip
        return value

    # ------------------------------------------------------------------
    # Unit of measure catalog (global) — invoked once at the top of the
    # pipeline so tenant data below can FK into it.
    # ------------------------------------------------------------------
    def _seed_unit_of_measure_catalog(self):
        from django.core.management import call_command
        call_command('seed_units_of_measure', verbosity=0)
        self.stdout.write('  Unit of measure catalog: ensured')

    # ------------------------------------------------------------------
    # SCADA source systems (per tenant) — describe the upstream PLCs /
    # historians the bridge will connect to. Values are illustrative; the
    # real connection details would be filled in by the plant admin.
    # ------------------------------------------------------------------
    def _create_scada_source_systems(self):
        specs = [
            # (code, name, vendor, protocol, host, input_port, output_port, description)
            ('METSO_IC50', 'Metso IC50 / MCP', 'OEM Chancadores', 'OPC_UA',
             '10.20.0.10', 4840, 4841,
             'Controlador principal de chancadores primario/secundario.'),
            ('ABB_800XA', 'ABB 800xA DCS', 'ABB', 'OPC_UA',
             '10.20.0.20', 4840, 4841,
             'DCS planta concentradora (correas, alimentadores, motores).'),
            ('SIEMENS_S7', 'Siemens S7-1500 Lubricación', 'Siemens', 'PROFINET',
             '10.20.0.30', 102, None,
             'PLC dedicado al sistema de lubricación terciario.'),
        ]
        created = 0
        self.scada_sources = {}
        for code, name, vendor, protocol, host, in_port, out_port, desc in specs:
            obj, was_new = ScadaSourceSystem.objects.update_or_create(
                company=self.company, code=code,
                defaults=dict(
                    name=name, vendor=vendor, protocol=protocol,
                    host=host, input_port=in_port, output_port=out_port,
                    description=desc, is_active=True,
                ),
            )
            self.scada_sources[code] = obj
            if was_new:
                created += 1
        self.stdout.write(f'  SCADA source systems: {created} new / {len(specs)} total')

    # ------------------------------------------------------------------
    # SCADA tags (per tenant) — the master point dictionary the
    # ScadaAlarmConfig rows below reference. Tags are declared once per
    # (equipment, tag_name) so the superintendent selects them from a
    # combobox instead of retyping the parameter on every alarm.
    # ------------------------------------------------------------------
    def _create_scada_tags(self):
        # Resolve units once via the global catalog (seeded above).
        units = {u.code: u for u in UnitOfMeasure.objects.filter(code__in=(
            'deg_c', 'bar', 'mm_s', 'rpm', 'kwatt', 'ampere',
        ))}
        metso = self.scada_sources['METSO_IC50']
        siemens = self.scada_sources['SIEMENS_S7']

        # Tags common to every crusher (mirror _create_scada_alarms specs).
        per_crusher = [
            # (tag_name, description, measurement_type, unit_code, source)
            ('temp_aceite_lub_entrada', 'Temperatura aceite lubricación entrada',
             'TEMPERATURE', 'deg_c', siemens),
            ('temp_aceite_lub_salida', 'Temperatura aceite lubricación salida',
             'TEMPERATURE', 'deg_c', siemens),
            ('presion_aceite_lub', 'Presión aceite lubricación',
             'PRESSURE', 'bar', siemens),
            ('temp_cojinete_excentrica', 'Temperatura cojinete excéntrica',
             'TEMPERATURE', 'deg_c', metso),
            ('vibracion_rms', 'Vibración RMS rodamientos (ISO 10816-3)',
             'VIBRATION', 'mm_s', metso),
        ]
        # Extra tags for A_CRITICAL assets only (mirror _create_extra_scada_alarms).
        per_critical = [
            ('vibracion_casing', 'Vibración carcasa (envolvente)',
             'VIBRATION', 'mm_s', metso),
            ('temp_rodamiento_motor', 'Temperatura rodamiento motor principal',
             'TEMPERATURE', 'deg_c', metso),
        ]
        critical_codes = {'CHP-001', 'CHS-201', 'CHS-202', 'CHS-203'}

        created = 0
        self.scada_tags = {}
        crusher_codes = [c for c in self.equipment if c.startswith(('CHP', 'CHS', 'CHT'))]
        for code in crusher_codes:
            eq = self.equipment[code]
            specs = list(per_crusher)
            if code in critical_codes:
                specs.extend(per_critical)
            for tag_name, desc, mtype, unit_code, source in specs:
                obj, was_new = ScadaTag.objects.update_or_create(
                    company=self.company, equipment=eq, tag_name=tag_name,
                    defaults=dict(
                        source_system=source,
                        description=desc,
                        measurement_type=mtype,
                        unit_of_measure=units.get(unit_code),
                        is_active=True,
                    ),
                )
                self.scada_tags[(code, tag_name)] = obj
                if was_new:
                    created += 1
        self.stdout.write(f'  SCADA tags: {created} new / {len(self.scada_tags)} total')

    # ------------------------------------------------------------------
    # SCADA alarm thresholds (mirrors PDF section 5.5)
    # ------------------------------------------------------------------
    def _create_scada_alarms(self):
        crusher_codes = [c for c in self.equipment if c.startswith(('CHP', 'CHS', 'CHT'))]
        for code in crusher_codes:
            specs = [
                ('temp_aceite_lub_salida', 'Temperatura aceite lubricación', 65, 75, 'HIGH'),
                ('presion_aceite_lub', 'Presión aceite lubricación', 1.0, 0.7, 'LOW'),
                ('temp_cojinete_excentrica', 'Temperatura cojinete excéntrica', 75, 85, 'HIGH'),
                ('vibracion_rms', 'Vibración RMS rodamientos (ISO 10816-3)', 4.5, 7.1, 'HIGH'),
            ]
            for param, desc, alarm, trip, atype in specs:
                tag = self.scada_tags.get((code, param))
                if tag is None:
                    continue
                ScadaAlarmConfig.objects.get_or_create(
                    equipment=self.equipment[code],
                    parameter=param,
                    defaults=dict(
                        description=desc,
                        alarm_value=Decimal(str(alarm)),
                        trip_value=Decimal(str(trip)),
                        alarm_type=atype,
                        scada_tag=tag,
                        unit_of_measure=tag.unit_of_measure,
                    ),
                )

    # ------------------------------------------------------------------
    # Failure / cause / remedy taxonomy (mirrors PDF section 7)
    # ------------------------------------------------------------------
    def _create_failure_taxonomy(self):
        failure_specs = [
            ('FM-001', 'Sobrecalentamiento aceite lubricación (>65°C)', 'MECHANICAL'),
            ('FM-002', 'Presión baja aceite lubricación (<1.2 bar)', 'MECHANICAL'),
            ('FM-003', 'Ruido metálico en cámara de chancado', 'MECHANICAL'),
            ('FM-004', 'Fluctuación excesiva de potencia del motor', 'ELECTRICAL'),
            ('FM-005', 'Partículas metálicas en análisis de aceite', 'MECHANICAL'),
            ('FM-006', 'Vibración excesiva en carcasa (>8 mm/s)', 'MECHANICAL'),
            ('FM-007', 'CSS abre solo durante operación (bowl drift)', 'MECHANICAL'),
            ('FM-008', 'Trampas no liberan material no chancable', 'MECHANICAL'),
            ('FM-009', 'Fuga de aceite por sello de polvos', 'MECHANICAL'),
            ('FM-010', 'Motor no arranca / disparo en arranque', 'ELECTRICAL'),
            ('FM-011', 'Desgaste de manto fuera de especificación', 'MECHANICAL'),
            ('FM-012', 'Fractura visible en cóncavo', 'MECHANICAL'),
        ]
        self.failure_codes = {}
        for code, desc, cat in failure_specs:
            obj, _ = FailureCode.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(description=desc, category=cat),
            )
            self.failure_codes[code] = obj

        cause_specs = [
            ('CC-001', 'Enfriador sucio o tapado'),
            ('CC-002', 'Filtro obstruido (dP > 2 bar)'),
            ('CC-003', 'Bomba de lubricación desgastada'),
            ('CC-004', 'Material no chancable atrapado'),
            ('CC-005', 'Revestimiento suelto'),
            ('CC-006', 'Fuga interna en bujes'),
            ('CC-007', 'Desgaste asimétrico de revestimiento'),
            ('CC-008', 'Sello de laberinto desgastado'),
            ('CC-009', 'Solenoide hidráulica falla'),
            ('CC-010', 'Vida útil del componente cumplida'),
            ('CC-011', 'Aceite contaminado con agua o partículas'),
        ]
        self.cause_codes = {}
        for code, desc in cause_specs:
            obj, _ = CauseCode.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(description=desc),
            )
            self.cause_codes[code] = obj

        remedy_specs = [
            ('RM-001', 'Limpieza de enfriador y verificación de caudal'),
            ('RM-002', 'Cambio de filtro de aceite'),
            ('RM-003', 'Reemplazo de bujes de bronce'),
            ('RM-004', 'Cambio de aceite de lubricación'),
            ('RM-005', 'Cambio de revestimientos manto y cóncavos'),
            ('RM-006', 'Apriete de pernos a torque especificado'),
            ('RM-007', 'Reemplazo de solenoide hidráulico'),
            ('RM-008', 'Reemplazo de sellos hidráulicos'),
            ('RM-009', 'Limpieza interna y flush del sistema'),
            ('RM-010', 'Inspección y alineación láser'),
        ]
        self.remedy_codes = {}
        for code, desc in remedy_specs:
            obj, _ = RemedyCode.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(description=desc),
            )
            self.remedy_codes[code] = obj

    # ------------------------------------------------------------------
    # Maintenance plans (mirrors PDF section 3)
    # ------------------------------------------------------------------
    def _create_maintenance_plans(self):
        plan_specs = [
            # (code, name, mtype, interval_days, equipment filter, procedure name, dur_min, ppe, checklist items)
            (
                'PMP-DIAR-CHANC',
                'Inspección diaria chancadores',
                MaintenanceType.PM_TIME,
                1,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Inspección diaria por turno',
                30,
                ['Casco', 'Lentes', 'Guantes inspección', 'Zapatos seguridad'],
                self._daily_checklist(),
            ),
            (
                'PMP-DIAR-HRV',
                'Inspección diaria harneros y cintas',
                MaintenanceType.PM_TIME,
                1,
                lambda c: c.startswith(('HRV', 'CIN')),
                'Inspección diaria harneros y cintas por turno',
                25,
                ['Casco', 'Lentes', 'Guantes inspección', 'Zapatos seguridad', 'Protección auditiva'],
                self._daily_hrv_cin_checklist(),
            ),
            (
                'PMP-SEM-CHANC',
                'Mantenimiento semanal chancadores',
                MaintenanceType.PM_TIME,
                7,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Inspección y muestreo semanal',
                90,
                ['Casco', 'Lentes', 'Guantes', 'Zapatos seguridad', 'Protección auditiva'],
                self._weekly_checklist(),
            ),
            (
                'PMP-SEM-HRV',
                'Mantenimiento semanal harneros y cintas',
                MaintenanceType.PM_TIME,
                7,
                lambda c: c.startswith(('HRV', 'CIN')),
                'Inspección y engrase semanal harneros y cintas',
                120,
                ['Casco', 'Lentes', 'Guantes', 'Zapatos seguridad', 'Protección auditiva'],
                self._weekly_hrv_cin_checklist(),
            ),
            (
                'PMP-MENS-CHANC',
                'Mantenimiento mensual chancadores',
                MaintenanceType.PM_TIME,
                30,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Mantenimiento mensual integral',
                240,
                ['EPP completo', 'Termógrafo FLIR', 'Vibrómetro'],
                self._monthly_checklist(),
            ),
            (
                'PMP-SEMSTRL-CHANC',
                'Parada programada semestral chancadores',
                MaintenanceType.PM_TIME,
                180,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Parada programada semestral (LOTO + OEM)',
                2880,
                ['EPP completo', 'Arnés', 'Línea de vida', 'Bloqueo LOTO personal'],
                self._semestral_checklist(),
            ),
            (
                'PMP-CMBO-MANTO',
                'Cambio de revestimientos manto y cóncavos',
                MaintenanceType.PM_USAGE,
                None,
                lambda c: c.startswith(('CHS', 'CHT')),
                'Procedimiento cambio de revestimientos',
                1440,
                ['EPP completo', 'Bloqueo LOTO', 'Grúa puente certificada'],
                self._mantle_change_checklist(),
            ),
            # --- Planes adicionales (cobertura ampliada para demo comercial) ---
            (
                'PMP-LUB-VIB',
                'Lubricación predictiva rodamientos',
                MaintenanceType.PM_TIME,
                14,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Lubricación rodamientos críticos con análisis de vibración',
                60,
                ['Casco', 'Lentes', 'Guantes nitrilo', 'Auditiva'],
                self._lub_vib_checklist(),
            ),
            (
                'PMP-OIL-ANUAL',
                'Análisis de aceite anual y cambio',
                MaintenanceType.PM_TIME,
                365,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Toma de muestra ASTM + cambio aceite hidráulico/lubricación',
                480,
                ['EPP completo', 'Bandeja contención derrames', 'Frasco muestra ASTM'],
                self._oil_annual_checklist(),
            ),
            (
                'PMP-TERM-ELEC',
                'Termografía mensual tableros eléctricos',
                MaintenanceType.PM_TIME,
                30,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT', 'AUX')),
                'Inspección termográfica con cámara FLIR',
                90,
                ['Casco dieléctrico', 'Guantes Clase 0', 'Cámara FLIR'],
                self._termography_checklist(),
            ),
            (
                'PMP-MOTOR-INSP',
                'Inspección trimestral motores eléctricos',
                MaintenanceType.PM_TIME,
                90,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT', 'HRV')),
                'Inspección motores: aislamiento, bobinas, cojinetes',
                180,
                ['EPP completo', 'Megóhmetro', 'Multímetro CAT IV'],
                self._motor_inspection_checklist(),
            ),
            (
                'PMP-HID-PRESION',
                'Hidráulica — prueba de presión semestral',
                MaintenanceType.PM_TIME,
                180,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Test de presión hidráulica + cambio filtros',
                240,
                ['EPP completo', 'Bloqueo LOTO', 'Manómetro patrón'],
                self._hydraulic_test_checklist(),
            ),
            (
                'PMP-CORREAS',
                'Inspección correas y poleas trimestral',
                MaintenanceType.PM_TIME,
                90,
                lambda c: c.startswith(('CHS', 'CHT', 'CIN')),
                'Inspección y ajuste de correas trapezoidales y poleas',
                120,
                ['Casco', 'Lentes', 'Guantes', 'Tensiómetro de correas'],
                self._belts_checklist(),
            ),
            (
                'PMP-BOWL-AJUST',
                'Ajuste anual bowl/ring chancadores cono',
                MaintenanceType.PM_TIME,
                365,
                lambda c: c.startswith(('CHS', 'CHT')),
                'Ajuste de bowl liner y ring assembly',
                720,
                ['EPP completo', 'Arnés', 'LOTO', 'Galga de ajuste OEM'],
                self._bowl_adjust_checklist(),
            ),
            (
                'PMP-ALIN-LASER',
                'Alineación láser semestral acoplamientos',
                MaintenanceType.PM_TIME,
                180,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT', 'CIN')),
                'Alineación láser eje motor-reductor',
                240,
                ['EPP completo', 'Equipo láser de alineación', 'LOTO'],
                self._laser_alignment_checklist(),
            ),
            (
                'PMP-FILTROS',
                'Cambio bimestral filtros (aire/aceite/hidráulica)',
                MaintenanceType.PM_TIME,
                60,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Reemplazo programado de filtros',
                90,
                ['EPP', 'Guantes nitrilo', 'Bandeja contención'],
                self._filters_checklist(),
            ),
            (
                'PMP-SELLOS',
                'Inspección trimestral sellos y retenes',
                MaintenanceType.PM_TIME,
                90,
                lambda c: c.startswith(('CHP', 'CHS', 'CHT')),
                'Inspección y reemplazo preventivo de sellos',
                150,
                ['EPP', 'Bloqueo LOTO', 'Extractor sellos'],
                self._seals_checklist(),
            ),
            (
                'PMP-POLVO-LIMPIA',
                'Limpieza polvo y suciedad acumulada',
                MaintenanceType.PM_TIME,
                45,
                lambda c: c.startswith(('HRV', 'CIN', 'AUX')),
                'Limpieza estructural y retiro de finos acumulados',
                180,
                ['EPP', 'Mascarilla N95', 'Aire comprimido portátil'],
                self._dust_cleaning_checklist(),
            ),
            (
                'PMP-HRV-RESORTS',
                'Inspección resortes harneros (cuatrimestral)',
                MaintenanceType.PM_TIME,
                120,
                lambda c: c.startswith('HRV'),
                'Inspección y cambio preventivo de resortes',
                240,
                ['EPP completo', 'LOTO', 'Comparador de longitud'],
                self._springs_checklist(),
            ),
            (
                'PMP-CIN-RODILLOS',
                'Recambio rodillos cintas semestral',
                MaintenanceType.PM_TIME,
                180,
                lambda c: c.startswith('CIN'),
                'Recambio rodillos portantes y de retorno desgastados',
                300,
                ['EPP completo', 'LOTO', 'Tecle 1 ton'],
                self._rollers_checklist(),
            ),
        ]

        self.plans = {}
        for code, name, mtype, interval, eq_filter, proc_name, dur_min, ppe, items in plan_specs:
            plan, _ = MaintenancePlan.objects.get_or_create(
                code=code,
                defaults=dict(
                    company=self.company,
                    name=name,
                    description=name,
                    maintenance_type=mtype,
                    is_active=True,
                    created_by=self.users['patricia.vega'],
                ),
            )
            self.plans[code] = plan

            # Attach equipment matching the filter
            for eq_code, eq in self.equipment.items():
                if eq_filter(eq_code):
                    MaintenancePlanEquipment.objects.get_or_create(
                        plan=plan, equipment=eq,
                    )

            # Trigger
            if interval is not None:
                MaintenanceTrigger.objects.get_or_create(
                    plan=plan,
                    trigger_type=MaintenanceTrigger.TriggerType.CALENDAR,
                    defaults=dict(
                        interval_days=interval,
                        next_due=self.now + timedelta(days=interval),
                    ),
                )

            # Procedure + checklist — lookup per-tenant (company, name).
            # Si distintos plans del mismo company piden el mismo
            # proc_name, se reusa la fila y se asocia vía PlanProcedure
            # (M2M reusable post-2.A.6.c).
            proc, _ = MaintenanceProcedure.objects.get_or_create(
                company=plan.company,
                name=proc_name,
                defaults=dict(
                    estimated_duration_minutes=dur_min,
                    required_personnel_count=2,
                    required_ppe=ppe,
                    safety_permits=['LOTO'] if interval and interval >= 30 else [],
                ),
            )
            PlanProcedure.objects.get_or_create(
                plan=plan, procedure=proc,
                defaults={'order': 1, 'frequency_override': None},
            )
            for order, (text, step_type, options) in enumerate(items, start=1):
                ChecklistTemplate.objects.get_or_create(
                    procedure=proc,
                    order=order,
                    defaults=dict(
                        description=text,
                        step_type=step_type,
                        is_required=True,
                        options=options,
                    ),
                )

        self.stdout.write(f'  Maintenance plans: {len(self.plans)}')

    @staticmethod
    def _daily_checklist():
        return [
            ('Inspección visual de sellos de polvo y retenes (sin fuga visible).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar nivel de aceite cárter (entre marcas MIN-MAX).', ChecklistTemplate.StepType.CHECK, None),
            ('Temperatura aceite lubricación entrada (35-45 °C).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Temperatura aceite lubricación salida (máx 60 °C).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Presión aceite lubricación (Primario 2.5-4.5 bar / Cono 1.5-3.5 bar).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección estado correas transportadoras (sin desviación >50 mm).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar funcionamiento raspadores (scrapers) en correas.', ChecklistTemplate.StepType.CHECK, None),
            ('Revisar nivel aceite hidráulico (sin turbidez ni espuma).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpiar sensor de velocidad cero (anti-atasco).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar alarmas SCADA activas (sin bypass no autorizado).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspeccionar correas en V de contraeje (sin grietas, tensión uniforme).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar pernos de fijación de placas de desgaste visibles.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _weekly_checklist():
        return [
            ('Toma de muestra de aceite de lubricación para análisis SGS/Bureau Veritas.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza/reemplazo de filtros aceite lubricación si dP > 2 bar.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Lubricar rodamientos contraeje (grasa NLGI-2 EP, 2-4 bombeadas).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar manto y cóncavos por mirilla de inspección.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspeccionar cono de cabeza y araña del primario.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ajuste de CSS con galga (±3 mm de diseño).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Revisar mangueras y conexiones hidráulicas (sin fugas, sin abrasión).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpiar rejillas de protección en motores eléctricos.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspeccionar apron feeder / vibroalimentador.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar calibración sensores de temperatura aceite (±2°C).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Revisar estado sello de polvos en base del chancador.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspeccionar rodillos portantes y de retorno en cintas.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _monthly_checklist():
        return [
            ('Cambio de aceite si TAN >2.5 mg KOH/g o viscosidad fuera ±15%.', ChecklistTemplate.StepType.CHECK, None),
            ('Medición espesor revestimientos manto y cóncavos (residual >30 mm).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar holgura entre manto y cóncavo (setting check completo).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspeccionar excéntrica, buje excéntrico y plato de desgaste.', ChecklistTemplate.StepType.CHECK, None),
            ('Revisar y ajustar tensión correas en V contraeje (10-15 mm/kg).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspeccionar pernos de fijación cóncavos superiores e inferiores (100%).', ChecklistTemplate.StepType.CHECK, None),
            ('Prueba funcional sistema de liberación hidráulica trampa (<30s ciclo).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección interna de la araña del primario (bujes y apriete).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar placa giratoria (wearing plate) bajo el manto (>20 mm).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Revisar interior estanque aceite (sedimentos, agua emulsionada).', ChecklistTemplate.StepType.CHECK, None),
            ('Análisis de vibraciones rodamientos motor y contraeje (<4.5 mm/s RMS).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección tolva de gruesos y blindajes (>50% espesor original).', ChecklistTemplate.StepType.CHECK, None),
            ('Revisión sistema control IC50/MCP (sin alarmas no justificadas).', ChecklistTemplate.StepType.CHECK, None),
            ('Termografía infrarroja tableros eléctricos y motores (<30°C sobre ambiente).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    @staticmethod
    def _semestral_checklist():
        return [
            ('Cambio revestimientos manto y cóncavos (Mn 18-22%).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición holguras conjunto excéntrico (radial <1.5 mm).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección END (ultrasonido o MT) carcasa principal y soldaduras.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo bujes de bronce cubo principal y excéntrica si desgaste >0.5 mm.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Cambio de juntas y sellos en sistema hidráulico.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección y limpieza bomba de lubricación (caudal nominal ±10%).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección motor principal: bobinas, rodamientos, ventilación (>100 MΩ).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Alineación láser contraeje – motor principal (<0.05 mm/100 mm angular).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Reemplazo correas en V contraeje (juego completo, mismo lote).', ChecklistTemplate.StepType.CHECK, None),
            ('Revisión placa giratoria primario (perno central / hidrostático).', ChecklistTemplate.StepType.CHECK, None),
            ('Prueba presión hidráulica (1.5x nominal, sin pérdida en 30 min).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Cambio filtros absolutos de aceite (10 micrones) y respiraderos.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación y calibración de instrumentos de proceso (incertidumbre <0.5%).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección estructuras de soporte y anclajes (torque pernos fundación).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _mantle_change_checklist():
        return [
            ('Bloqueo y aislamiento (LOTO) - desenergizar motor, bloquear alimentación.', ChecklistTemplate.StepType.CHECK, None),
            ('Vaciado de cámara - operar en vacío hasta limpiar toda la cámara.', ChecklistTemplate.StepType.CHECK, None),
            ('Desmontaje del cóncavo superior - aflojar pernos, levantar con grúa.', ChecklistTemplate.StepType.CHECK, None),
            ('Extracción del manto - usar botón hidráulico, levantar conjunto cabeza-manto.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección componentes base - cabeza trituración, cubo, plato desgaste.', ChecklistTemplate.StepType.CHECK, None),
            ('Instalación de nuevos revestimientos - pasta epoxi, apretar pernos al torque.', ChecklistTemplate.StepType.CHECK, None),
            ('Asentamiento - operar a 50% carga durante 4h, re-apretar pernos.', ChecklistTemplate.StepType.CHECK, None),
            ('Retorno a producción - verificar lubricación, retirar bloqueos, monitorear 1h.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _daily_hrv_cin_checklist():
        return [
            ('Inspección visual malla / tela harnero (sin roturas, tensión uniforme).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ausencia de rocas atascadas en chutes y tolvas.', ChecklistTemplate.StepType.CHECK, None),
            ('Temperatura rodamientos motriz cinta (<65 °C al tacto con termómetro IR).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual empalme de cinta (sin desgarros, sin delaminación).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar alineación de cinta (desviación lateral <50 mm en todo el tramo).', ChecklistTemplate.StepType.CHECK, None),
            ('Revisar rodillos portantes y de retorno (sin atascamientos ni ruido anormal).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar tensión de resortes del harnero (sin fracturas visibles).', ChecklistTemplate.StepType.CHECK, None),
            ('Prueba funcional pull-cord (cuerda de emergencia) y sensor velocidad cero.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección raspadores (scrapers) primario y secundario de cinta.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar nivel de vibración del harnero (movimiento elíptico sin golpeteo).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _weekly_hrv_cin_checklist():
        return [
            ('Engrase rodamientos motriz cinta (grasa NLGI 2, 2 bombeadas).', ChecklistTemplate.StepType.CHECK, None),
            ('Engrase rodamientos harnero vibratorio (NLGI 2 vibraciones, 3 bombeadas).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición vibración rodamientos harnero (<7.1 mm/s RMS).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección detallada malla harnero: medir % de área abierta efectiva.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Revisar tensión correas transmisión motor-harnero.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ajuste contrapesos excitadores del harnero.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección visual estructura soporte harnero (fisuras soldaduras).', ChecklistTemplate.StepType.CHECK, None),
            ('Cambio rodillos cinta con temperatura o ruido anormal detectados.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar funcionamiento tolvas de carga y descarga (sin obstrucciones).', ChecklistTemplate.StepType.CHECK, None),
            ('Revisar enclavamientos eléctricos cinta–chancador aguas abajo.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza general área de rodillos y base estructural.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección desgaste poleas de cabeza y cola (con galga).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    # ------------------------------------------------------------------
    # Checklists adicionales (cobertura ampliada para demo comercial)
    # ------------------------------------------------------------------
    @staticmethod
    def _lub_vib_checklist():
        return [
            ('Engrase rodamientos motriz con grasa NLGI 2 (3 bombeadas).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición vibración rodamiento lado acople (ISO 10816 zona A/B).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Medición vibración rodamiento lado libre.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar temperatura rodamientos por IR (<70 °C).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual fugas grasa o derrames.', ChecklistTemplate.StepType.CHECK, None),
            ('Registro nivel ruido carcasa motor con sonómetro.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Validar etiqueta lubricación al día.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _oil_annual_checklist():
        return [
            ('Toma de muestra aceite bajo norma ASTM D4057 (250 ml frasco etiquetado).', ChecklistTemplate.StepType.CHECK, None),
            ('Drenaje completo aceite usado a tambor de residuos certificado.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza interna depósito y filtro de succión.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo elemento filtrante de retorno.', ChecklistTemplate.StepType.CHECK, None),
            ('Llenado con aceite nuevo según especificación OEM.', ChecklistTemplate.StepType.CHECK, None),
            ('Registro volumen exacto cargado (litros).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test de funcionamiento 30 min y verificación de fugas.', ChecklistTemplate.StepType.CHECK, None),
            ('Etiqueta nueva fecha cambio + km/horas equipo.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _termography_checklist():
        return [
            ('Termografía conexiones tablero principal MT (referencia <60 °C).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Termografía conexiones tablero distribución BT.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Termografía bornes motor / variador.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Termografía contactores y guardamotores (sin puntos calientes).', ChecklistTemplate.StepType.CHECK, None),
            ('Captura imagen IR + foto referencia visible.', ChecklistTemplate.StepType.PHOTO, None),
            ('Registro carga equipo durante medición (% nominal).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    @staticmethod
    def _motor_inspection_checklist():
        return [
            ('Medición resistencia aislamiento bobinas con megóhmetro 1000 V.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar continuidad PE (puesta a tierra <1 Ω).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual bobinas (sin oscurecimiento ni quemado).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar cojinetes (juego axial/radial dentro de tolerancia OEM).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza ventilador y carcasa motor.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ajuste pernos de fundación.', ChecklistTemplate.StepType.CHECK, None),
            ('Foto acople motor-reductor para registro.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _hydraulic_test_checklist():
        return [
            ('Bloqueo LOTO sistema hidráulico (energía 0).', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo filtro hidráulico de presión y retorno.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección mangueras alta presión (sin grietas, abrasión).', ChecklistTemplate.StepType.CHECK, None),
            ('Test presión bomba principal contra patrón calibrado.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar set válvulas de seguridad.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Sangrado del circuito y eliminación aire.', ChecklistTemplate.StepType.CHECK, None),
            ('Test funcional cilindros (ciclos completos sin atascamiento).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _belts_checklist():
        return [
            ('Inspección visual estado correas (sin grietas, descascaramiento).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición tensión correas con tensiómetro (kg-fuerza).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar alineación poleas con regla o láser.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección desgaste canal de poleas (con galga OEM).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Reemplazo correa si elongación >2% o cuarteo visible.', ChecklistTemplate.StepType.CHECK, None),
            ('Lubricación rodamientos polea conducida.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _bowl_adjust_checklist():
        return [
            ('Bloqueo LOTO mecánico, eléctrico e hidráulico.', ChecklistTemplate.StepType.CHECK, None),
            ('Medición desgaste bowl liner remanente con galga OEM.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Medición desgaste mantle y retiro si <30% material.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Re-torque pernos clamping ring según especificación.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ajuste hidráulico ring (presión cierre OEM).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Calibración setting CSS con plomadas / sistema OEM.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test funcional 1 hora en vacío + 1 hora con carga reducida.', ChecklistTemplate.StepType.CHECK, None),
            ('Foto registro setting y horas operadas.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _laser_alignment_checklist():
        return [
            ('Bloqueo LOTO motor-reductor.', ChecklistTemplate.StepType.CHECK, None),
            ('Calibración cero equipo láser (referencia vertical/horizontal).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición desviación angular y paralela acople.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Ajuste láminas (shims) bajo motor según lectura.', ChecklistTemplate.StepType.CHECK, None),
            ('Re-medición y validación tolerancia OEM (<0.05 mm).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Re-torque pernos de fundación motor.', ChecklistTemplate.StepType.CHECK, None),
            ('Reporte alineación firmado por técnico.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _filters_checklist():
        return [
            ('Detener equipo y bloqueo LOTO.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo filtro aire de admisión.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo filtros aceite lubricación.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo filtros aceite hidráulico.', ChecklistTemplate.StepType.CHECK, None),
            ('Disposición correcta filtros usados (residuo peligroso).', ChecklistTemplate.StepType.CHECK, None),
            ('Registro fecha y horas equipo en bitácora.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _seals_checklist():
        return [
            ('Inspección visual sellos exteriores (sin fugas).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar estado retenes labiales por desgaste.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección sellos hidráulicos cilindros principales.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo preventivo si fuga visible o porosidad.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación par de apriete tapas.', ChecklistTemplate.StepType.CHECK, None),
            ('Foto comparativa sellos retirados vs nuevos.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _dust_cleaning_checklist():
        return [
            ('Detención del equipo y aviso a sala de control.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza polvo acumulado en motores y reductores.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza chutes, tolvas y zonas de transferencia.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza estructura soporte (escaleras, pasarelas).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación aspersores supresión polvo (si aplica).', ChecklistTemplate.StepType.CHECK, None),
            ('Disposición material recolectado a contenedor designado.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _springs_checklist():
        return [
            ('Bloqueo LOTO harnero (mecánico + eléctrico).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección visual fracturas en resortes (cada uno).', ChecklistTemplate.StepType.CHECK, None),
            ('Medición longitud libre vs especificación OEM.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Reemplazo de resortes con desviación >5%.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación uniformidad cargas resortes.', ChecklistTemplate.StepType.CHECK, None),
            ('Test de vibración post-cambio (movimiento elíptico).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    @staticmethod
    def _rollers_checklist():
        return [
            ('Inspección visual rodillos portantes (cada metro).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación giro libre rodillos retorno.', ChecklistTemplate.StepType.CHECK, None),
            ('Marcado rodillos con temperatura/ruido anormal.', ChecklistTemplate.StepType.CHECK, None),
            ('Reemplazo rodillos identificados (con tecle).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar alineación cinta post-cambio.', ChecklistTemplate.StepType.CHECK, None),
            ('Registro rodillos cambiados (cantidad y posición).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    # ------------------------------------------------------------------
    # Lubrication program (mirrors PDF section 4)
    # ------------------------------------------------------------------
    def _create_lubrication_program(self):
        lubricant_specs = [
            ('Aceite mineral parafínico ISO VG 220', 'Mobil', 'ISO VG 220 API GL-4', 'OIL', 'ISO VG 220', 'MINERAL', 'Cárter principal / sistema centralizado'),
            ('Aceite hidráulico ISO VG 68 HLP', 'Shell', 'ISO VG 68 HLP DIN 51524 Pt.2', 'OIL', 'ISO VG 68', 'MINERAL', 'Sistema hidráulico CSS y trampas'),
            ('Grasa de litio cálcica EP NLGI 2', 'SKF', 'NLGI 2 EP punto de gota >180°C', 'GREASE', 'NLGI 2', 'MINERAL', 'Bujes de araña (spider bush)'),
            ('Grasa de litio EP NLGI 2', 'Mobil', 'NLGI 2 ISOL-XBCHB2', 'GREASE', 'NLGI 2', 'MINERAL', 'Contraeje y rodamientos'),
            ('Grasa polimería EP NLGI 3', 'Castrol', 'NLGI 3 alta temperatura', 'GREASE', 'NLGI 3', 'SYNTHETIC', 'Rodamientos motor eléctrico'),
            ('Grasa litio-calcio EP NLGI 2', 'SKF', 'NLGI 2 vibraciones intensas', 'GREASE', 'NLGI 2', 'MINERAL', 'Rodamientos harnero vibratorio'),
            ('Pasta de molibdeno MoS2', 'Molykote', 'MoS2 base grasa NLGI 1', 'PASTE', 'NLGI 1', 'MINERAL', 'Anillos de ajuste bowl (ring gear)'),
        ]
        self.lubricants = {}
        for name, brand, spec, ltype, visc, base, app in lubricant_specs:
            obj, _ = LubricantCatalog.objects.get_or_create(
                company=self.company,
                name=name,
                defaults=dict(
                    brand=brand,
                    specification=spec,
                    lubricant_type=ltype,
                    viscosity_grade=visc,
                    base_type=base,
                    application=app,
                    operating_temp_min=-10,
                    operating_temp_max=120,
                ),
            )
            self.lubricants[name] = obj

        # Lubrication points (one per crusher x lubricant family)
        self.lubrication_points = []
        spider_lub = self.lubricants['Grasa de litio cálcica EP NLGI 2']
        contraeje_lub = self.lubricants['Grasa de litio EP NLGI 2']

        for code, eq in self.equipment.items():
            if not code.startswith(('CHP', 'CHS', 'CHT')):
                continue
            if code == 'CHP-001':
                lp, _ = LubricationPoint.objects.get_or_create(
                    code=f'LP-{code}-SPI',
                    defaults=dict(
                        equipment=eq,
                        name=f'Bujes araña {code}',
                        lubricant=spider_lub,
                        method=LubricationPoint.Method.GREASE_GUN_AUTO,
                        quantity=Decimal('0.10'),
                        quantity_unit='kg',
                        frequency_type=LubricationPoint.FrequencyType.WEEKLY,
                        frequency_days=7,
                    ),
                )
                self.lubrication_points.append(lp)
            lp, _ = LubricationPoint.objects.get_or_create(
                code=f'LP-{code}-CTJ',
                defaults=dict(
                    equipment=eq,
                    name=f'Rodamientos contraeje {code}',
                    lubricant=contraeje_lub,
                    method=LubricationPoint.Method.GREASE_GUN_MANUAL,
                    quantity=Decimal('0.05'),
                    quantity_unit='kg',
                    frequency_type=LubricationPoint.FrequencyType.WEEKLY,
                    frequency_days=7,
                ),
            )
            self.lubrication_points.append(lp)

        # Lubrication route - weekly grease run
        route, _ = LubricationRoute.objects.get_or_create(
            code='RUTA-LUB-SEM-CHANC',
            defaults=dict(
                division=self.division,
                name='Engrase semanal chancado',
                frequency_type=LubricationPoint.FrequencyType.WEEKLY,
                estimated_duration_minutes=180,
                assigned_specialty=self.specialties.get('HYDRAULIC'),
            ),
        )
        for order, lp in enumerate(self.lubrication_points, start=1):
            LubricationRoutePoint.objects.get_or_create(
                route=route, point=lp,
                defaults=dict(order=order),
            )

        # Last 12 weeks of executions, ~95% completion (wipe first for idempotency)
        LubricationExecution.objects.filter(point__in=self.lubrication_points).delete()
        for week in range(12, 0, -1):
            for lp in self.lubrication_points:
                if random.random() < 0.95:
                    LubricationExecution.objects.create(
                        route=route,
                        point=lp,
                        executed_by=self.users['pedro.munoz'],
                        executed_at=self.now - timedelta(weeks=week),
                        quantity_applied=lp.quantity,
                        lubricant_used=lp.lubricant,
                        status=LubricationExecution.Status.COMPLETED,
                    )
                else:
                    LubricationExecution.objects.create(
                        route=route,
                        point=lp,
                        executed_by=self.users['pedro.munoz'],
                        executed_at=self.now - timedelta(weeks=week),
                        lubricant_used=lp.lubricant,
                        status=LubricationExecution.Status.SKIPPED,
                        skip_reason='Equipo en operación, no fue posible acceder con seguridad.',
                    )
        self.stdout.write(f'  Lubrication points: {len(self.lubrication_points)}')

    # ------------------------------------------------------------------
    # Predictive program (mirrors PDF section 5)
    # ------------------------------------------------------------------
    def _create_predictive_program(self):
        techniques = [
            ('VIB',  'Análisis de Vibraciones', 'ISO 10816-3'),
            ('TERM', 'Termografía Infrarroja', 'ASTM E1934'),
            ('OIL',  'Análisis de Aceite', 'ISO 4406 / ASTM D7720'),
            ('UT',   'Ultrasonido Estructural', 'ASTM E2375'),
            # Etapa D upgrade — extra technique for motor diagnostics coverage.
            ('MCA',  'Motor Current Signature Analysis', 'IEEE 1566'),
        ]
        self.techniques = {}
        for code, name, std in techniques:
            obj, _ = PredictiveTechnique.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(
                    name=name,
                    standard_reference=std,
                    required_certification='ISO 18436-2 Cat II',
                ),
            )
            self.techniques[code] = obj

        # Vibration measurement points - one per crusher motor + contraeje
        vib_points = []
        for code, eq in self.equipment.items():
            if not code.startswith(('CHP', 'CHS', 'CHT')):
                continue
            for suffix, name, location in [
                ('MT-V', 'Vibración motor', 'Eje motor lado acoplado'),
                ('CTJ-V', 'Vibración contraeje', 'Rodamiento contraeje lado polea'),
            ]:
                mp, _ = MeasurementPoint.objects.get_or_create(
                    code=f'PV-{code}-{suffix}',
                    defaults=dict(
                        equipment=eq,
                        technique=self.techniques['VIB'],
                        name=f'{name} {code}',
                        location_description=location,
                        parameter='Velocidad RMS',
                        unit='mm/s',
                        normal_min=Decimal('0.0'),
                        normal_max=Decimal('2.8'),
                        warning_value=Decimal('4.5'),
                        critical_value=Decimal('7.1'),
                        alarm_type=MeasurementPoint.AlarmType.UPPER,
                        measurement_frequency_days=30,
                    ),
                )
                vib_points.append(mp)

        vib_route, _ = PredictiveRoute.objects.get_or_create(
            code='RUTA-PDM-VIB-MENS',
            defaults=dict(
                division=self.division,
                technique=self.techniques['VIB'],
                name='Ruta vibración mensual chancado',
                frequency_days=30,
                estimated_duration_minutes=180,
                assigned_to=self.users['roberto.salinas'],
            ),
        )
        for order, mp in enumerate(vib_points, start=1):
            PredictiveRoutePoint.objects.get_or_create(
                route=vib_route, point=mp, defaults=dict(order=order),
            )

        # Vibration history - normal except CHS-202 trending up (idempotent)
        PredictiveReading.objects.filter(point__in=vib_points).delete()
        for mp in vib_points:
            for d in (90, 60, 30, 1):
                base = 2.5 + random.uniform(-0.4, 0.4)
                if 'CHS-202' in mp.code and d == 1:
                    value = 4.7
                    cond = PredictiveReading.Condition.WARNING
                elif 'CHS-202' in mp.code and d == 30:
                    value = 3.8
                    cond = PredictiveReading.Condition.NORMAL
                else:
                    value = base
                    cond = PredictiveReading.Condition.NORMAL
                PredictiveReading.objects.create(
                    point=mp,
                    value=Decimal(str(round(value, 3))),
                    reading_date=self.now - timedelta(days=d),
                    recorded_by=self.users['roberto.salinas'],
                    condition=cond,
                )
        # --- Termografía infrarroja ---
        term_specs = [
            # (equipment, location, parameter, unit, normal_max, warning, critical, alarm)
            ('CHP-001', 'Bobinas motor principal 600 kW',    '°C sobre ambiente', '°C', 25, 35, 55),
            ('CHS-201', 'Bobinas motor principal 750 kW',    '°C sobre ambiente', '°C', 25, 35, 55),
            ('CHS-202', 'Bobinas motor principal 750 kW',    '°C sobre ambiente', '°C', 25, 35, 55),
            ('CHS-203', 'Bobinas motor principal 750 kW',    '°C sobre ambiente', '°C', 25, 35, 55),
            ('CHT-301', 'Tablero MCC subestación chancado',  '°C sobre ambiente', '°C', 20, 30, 45),
            ('CHT-303', 'Enfriador aceite lubricación',      'Temperatura',       '°C', 55, 65, 75),
            ('CIN-501', 'Rodamientos motriz cinta',          'Temperatura',       '°C', 65, 75, 90),
            ('CIN-503', 'Rodamientos motriz cinta',          'Temperatura',       '°C', 65, 75, 90),
        ]
        term_points = []
        for eq_code, location, parameter, unit, normal, warning, critical in term_specs:
            eq = self.equipment.get(eq_code)
            if eq is None:
                continue
            mp, _ = MeasurementPoint.objects.get_or_create(
                code=f'PT-{eq_code}-TRM',
                defaults=dict(
                    equipment=eq,
                    technique=self.techniques['TERM'],
                    name=f'Termografía {eq_code}',
                    location_description=location,
                    parameter=parameter,
                    unit=unit,
                    normal_min=Decimal('0'),
                    normal_max=Decimal(str(normal)),
                    warning_value=Decimal(str(warning)),
                    critical_value=Decimal(str(critical)),
                    alarm_type=MeasurementPoint.AlarmType.UPPER,
                    measurement_frequency_days=30,
                ),
            )
            term_points.append(mp)

        term_route, _ = PredictiveRoute.objects.get_or_create(
            code='RUTA-PDM-TRM-MENS',
            defaults=dict(
                division=self.division,
                technique=self.techniques['TERM'],
                name='Ruta termografía mensual chancado',
                frequency_days=30,
                estimated_duration_minutes=150,
                assigned_to=self.users['carlos.lagos'],
            ),
        )
        for order, mp in enumerate(term_points, start=1):
            PredictiveRoutePoint.objects.get_or_create(
                route=term_route, point=mp, defaults=dict(order=order),
            )
        PredictiveReading.objects.filter(point__in=term_points).delete()
        for mp in term_points:
            for d in (90, 60, 30, 1):
                # CHT-303 está en WARNING en último mes (storyline enfriador)
                if mp.equipment.code == 'CHT-303' and d <= 30:
                    value = Decimal(str(round(random.uniform(62, 67), 1)))
                    cond = PredictiveReading.Condition.WARNING
                elif mp.equipment.code == 'CHT-303':
                    value = Decimal(str(round(random.uniform(48, 54), 1)))
                    cond = PredictiveReading.Condition.NORMAL
                else:
                    span = float(mp.normal_max) if mp.normal_max else 25
                    value = Decimal(str(round(random.uniform(span * 0.4, span * 0.85), 1)))
                    cond = PredictiveReading.Condition.NORMAL
                PredictiveReading.objects.create(
                    point=mp, value=value,
                    reading_date=self.now - timedelta(days=d),
                    recorded_by=self.users['carlos.lagos'],
                    condition=cond,
                )

        # --- Análisis de aceite (puntos predictivos ligados a samples) ---
        oil_specs = [
            ('CHP-001', 'Estanque aceite lubricación cárter principal'),
            ('CHS-201', 'Estanque aceite lubricación'),
            ('CHS-202', 'Estanque aceite lubricación'),
            ('CHS-203', 'Estanque aceite lubricación'),
            ('CHT-303', 'Estanque aceite lubricación'),
        ]
        oil_points = []
        for eq_code, location in oil_specs:
            eq = self.equipment.get(eq_code)
            if eq is None:
                continue
            mp, _ = MeasurementPoint.objects.get_or_create(
                code=f'PO-{eq_code}-OIL',
                defaults=dict(
                    equipment=eq,
                    technique=self.techniques['OIL'],
                    name=f'Muestra aceite {eq_code}',
                    location_description=location,
                    parameter='Fe (desgaste ferroso)',
                    unit='ppm',
                    normal_min=Decimal('0'),
                    normal_max=Decimal('20'),
                    warning_value=Decimal('25'),
                    critical_value=Decimal('40'),
                    alarm_type=MeasurementPoint.AlarmType.UPPER,
                    measurement_frequency_days=30,
                ),
            )
            oil_points.append(mp)

        oil_route, _ = PredictiveRoute.objects.get_or_create(
            code='RUTA-PDM-OIL-MENS',
            defaults=dict(
                division=self.division,
                technique=self.techniques['OIL'],
                name='Ruta muestreo aceite mensual chancado',
                frequency_days=30,
                estimated_duration_minutes=90,
                assigned_to=self.users['pedro.munoz'],
            ),
        )
        for order, mp in enumerate(oil_points, start=1):
            PredictiveRoutePoint.objects.get_or_create(
                route=oil_route, point=mp, defaults=dict(order=order),
            )
        PredictiveReading.objects.filter(point__in=oil_points).delete()
        for mp in oil_points:
            for d in (90, 60, 30, 1):
                if mp.equipment.code == 'CHS-203':
                    value = Decimal(str({90: 18, 60: 20, 30: 22, 1: 28}[d]))
                    cond = PredictiveReading.Condition.WARNING if d <= 1 else PredictiveReading.Condition.NORMAL
                else:
                    value = Decimal(str(round(random.uniform(10, 19), 0)))
                    cond = PredictiveReading.Condition.NORMAL
                PredictiveReading.objects.create(
                    point=mp, value=value,
                    reading_date=self.now - timedelta(days=d),
                    recorded_by=self.users['pedro.munoz'],
                    condition=cond,
                )

        # --- Ultrasonido estructural (rodamientos y fugas) ---
        ut_specs = [
            ('CHP-001', 'Rodamiento excéntrico principal', 'Nivel dB ultrasónico', 'dB', 35, 42, 50),
            ('CHS-202', 'Rodamiento contraeje lado polea', 'Nivel dB ultrasónico', 'dB', 35, 42, 50),
            ('CHS-201', 'Válvula trampa hidráulica (fugas)', 'Nivel dB ultrasónico', 'dB', 30, 38, 48),
            ('CIN-501', 'Rodamientos motriz cinta',        'Nivel dB ultrasónico', 'dB', 30, 38, 48),
            ('HRV-401', 'Rodamientos excitadores harnero', 'Nivel dB ultrasónico', 'dB', 32, 40, 50),
        ]
        ut_points = []
        for eq_code, location, parameter, unit, normal, warning, critical in ut_specs:
            eq = self.equipment.get(eq_code)
            if eq is None:
                continue
            mp, _ = MeasurementPoint.objects.get_or_create(
                code=f'PU-{eq_code}-UT',
                defaults=dict(
                    equipment=eq,
                    technique=self.techniques['UT'],
                    name=f'Ultrasonido {eq_code}',
                    location_description=location,
                    parameter=parameter,
                    unit=unit,
                    normal_min=Decimal('0'),
                    normal_max=Decimal(str(normal)),
                    warning_value=Decimal(str(warning)),
                    critical_value=Decimal(str(critical)),
                    alarm_type=MeasurementPoint.AlarmType.UPPER,
                    measurement_frequency_days=60,
                ),
            )
            ut_points.append(mp)

        ut_route, _ = PredictiveRoute.objects.get_or_create(
            code='RUTA-PDM-UT-BIM',
            defaults=dict(
                division=self.division,
                technique=self.techniques['UT'],
                name='Ruta ultrasonido bimestral',
                frequency_days=60,
                estimated_duration_minutes=120,
                assigned_to=self.users['roberto.salinas'],
            ),
        )
        for order, mp in enumerate(ut_points, start=1):
            PredictiveRoutePoint.objects.get_or_create(
                route=ut_route, point=mp, defaults=dict(order=order),
            )
        PredictiveReading.objects.filter(point__in=ut_points).delete()
        for mp in ut_points:
            for d in (120, 60, 1):
                value = Decimal(str(round(random.uniform(24, float(mp.normal_max) - 2), 1)))
                PredictiveReading.objects.create(
                    point=mp, value=value,
                    reading_date=self.now - timedelta(days=d),
                    recorded_by=self.users['roberto.salinas'],
                    condition=PredictiveReading.Condition.NORMAL,
                )

        total_points = len(vib_points) + len(term_points) + len(oil_points) + len(ut_points)
        self.stdout.write(
            f'  Predictive points: {total_points} '
            f'(VIB {len(vib_points)}, TERM {len(term_points)}, OIL {len(oil_points)}, UT {len(ut_points)})'
        )

    # ------------------------------------------------------------------
    # Inventory (mirrors PDF section 8)
    # ------------------------------------------------------------------
    def _create_warehouses_and_inventory(self):
        wh_central, _ = Warehouse.objects.get_or_create(
            division=self.division,
            code='BC',
            defaults=dict(name='Bodega Central Faena'),
        )
        wh_chanc, _ = Warehouse.objects.get_or_create(
            division=self.division,
            code='BCH',
            defaults=dict(name='Bodega Mantenimiento Chancado'),
        )
        self.warehouses = {'BC': wh_central, 'BCH': wh_chanc}

        spare_specs = [
            # (sku, sku_erp, name, category, uom, criticality, unit_cost, lead_time, min_stock)
            ('MAN-MP1000', 'MAT-12001', 'Manto trituración Metso MP1000 (perfil estándar)', 'Revestimientos', 'UNIT', 'A', 8500, 60, 6),
            ('CON-MP1000', 'MAT-12002', 'Cóncavos sup./inf. Metso MP1000 (juego)', 'Revestimientos', 'SET', 'A', 12500, 60, 7),
            ('BUJ-EXC-MP', 'MAT-12003', 'Buje excéntrico principal MP1000', 'Bujes y rodamientos', 'UNIT', 'A', 4200, 90, 7),
            ('BUJ-CUB-MP', 'MAT-12004', 'Buje cubo principal (head bushing)', 'Bujes y rodamientos', 'UNIT', 'A', 3800, 90, 7),
            ('PLT-DSG-MP', 'MAT-12005', 'Plato desgaste inferior MP1000', 'Componentes mayores', 'UNIT', 'A', 2400, 90, 7),
            ('SLL-LAB-MP', 'MAT-12006', 'Sello laberinto completo MP1000', 'Sellos', 'SET', 'A', 950, 30, 14),
            ('CRR-CTJ-MP', 'MAT-12007', 'Correas en V contraeje (juego)', 'Transmisión', 'SET', 'B', 650, 15, 14),
            ('FLT-LUB-10', 'MAT-12008', 'Filtro aceite lubricación 10 micrones (Pall/Parker)', 'Filtros', 'UNIT', 'B', 180, 7, 84),
            ('FLT-HID-25', 'MAT-12009', 'Filtro aceite hidráulico 25 micrones', 'Filtros', 'UNIT', 'B', 220, 7, 60),
            ('KIT-SLL-HID','MAT-12010', 'Kit sellos hidráulicos cilindros trampa', 'Sellos', 'SET', 'A', 480, 30, 14),
            ('SPI-LIN-PRI','MAT-12011', 'Revestimientos araña primario (spider liners)', 'Revestimientos', 'SET', 'A', 6800, 95, 1),
            ('BMB-LUB-MP', 'MAT-12012', 'Bomba aceite lubricación repuesto', 'Bombas', 'UNIT', 'A', 5400, 60, 1),
            ('SOL-VLV-TR', 'MAT-12013', 'Solenoide válvula hidráulica trampa', 'Hidráulicos', 'UNIT', 'A', 320, 30, 4),
            ('KIT-ROD-MOT','MAT-12014', 'Kit rodamientos motor principal SKF/FAG', 'Rodamientos', 'SET', 'B', 1850, 25, 4),
            ('ACE-VG220',  'MAT-12015', 'Aceite ISO VG 220 (bidón 200L)', 'Lubricantes', 'LITER', 'C', 850, 5, 35),
            ('GRS-NLGI2',  'MAT-12016', 'Grasa litio EP NLGI 2 (cubeta 18 kg)', 'Lubricantes', 'KG', 'C', 75, 7, 100),
            ('GRS-NLGI3',  'MAT-12017', 'Grasa polimería NLGI 3 alta temp (cubeta 18 kg)', 'Lubricantes', 'KG', 'C', 95, 7, 60),
            ('PASTA-MOS2', 'MAT-12018', 'Pasta MoS2 anillos bowl (cartucho 400g)', 'Lubricantes', 'KG', 'C', 28, 14, 24),
            ('CONT-MOT',   'MAT-12019', 'Contactor motor principal 750 kW', 'Eléctricos', 'UNIT', 'A', 1850, 45, 2),
            ('FUS-PRO',    'MAT-12020', 'Fusibles protección 250A (juego)', 'Eléctricos', 'SET', 'B', 95, 10, 12),
            ('TER-RTD',    'MAT-12021', 'Sensor RTD Pt100 cojinete', 'Instrumentación', 'UNIT', 'B', 145, 14, 20),
            ('MAN-DIF',    'MAT-12022', 'Manómetro diferencial filtros', 'Instrumentación', 'UNIT', 'C', 220, 14, 8),
            ('PER-CON-M',  'MAT-12023', 'Pernos fijación cóncavos M48 (juego)', 'Tornillería', 'SET', 'B', 380, 21, 8),
            ('EPP-GUA',    'MAT-12024', 'Guantes impacto talla L (par)', 'EPP', 'UNIT', 'C', 12, 5, 100),
            ('EPP-AUD',    'MAT-12025', 'Protectores auditivos 32 dB', 'EPP', 'UNIT', 'C', 15, 5, 80),
        ]

        self.spare_parts = {}
        for sku, ext_id, name, cat, uom, crit, cost, lt, min_stock in spare_specs:
            sp, _ = SparePart.objects.get_or_create(
                sku=sku,
                defaults=dict(
                    company=self.company,
                    external_id=ext_id,
                    sku_erp=ext_id,
                    part_number=ext_id,
                    name=name,
                    category=cat,
                    unit_of_measure=uom,
                    criticality=crit,
                    unit_cost=Decimal(str(cost)),
                    lead_time_days=lt,
                ),
            )
            self.spare_parts[sku] = sp

            # Distribute stock between two warehouses
            qty_central = Decimal(str(int(min_stock * 1.5)))
            qty_chanc = Decimal(str(min_stock))
            StockLevel.objects.get_or_create(
                spare_part=sp, warehouse=wh_central,
                defaults=dict(
                    quantity_on_hand=qty_central,
                    min_stock=Decimal(str(min_stock)),
                    max_stock=Decimal(str(min_stock * 3)),
                    reorder_point=Decimal(str(int(min_stock * 1.2))),
                ),
            )
            StockLevel.objects.get_or_create(
                spare_part=sp, warehouse=wh_chanc,
                defaults=dict(
                    quantity_on_hand=qty_chanc,
                    min_stock=Decimal(str(int(min_stock * 0.5))),
                    max_stock=Decimal(str(int(min_stock * 1.5))),
                    reorder_point=Decimal(str(int(min_stock * 0.7))),
                ),
            )

        # 60 days of stock movements (idempotent: wipe seed-generated movements first)
        StockMovement.objects.filter(reference__startswith='AUTO-SEED-').delete()
        for d in range(60, 0, -1):
            sp = random.choice(list(self.spare_parts.values()))
            StockMovement.objects.create(
                spare_part=sp,
                warehouse=wh_chanc,
                movement_type=random.choice([
                    StockMovement.MovementType.OUT_WORK_ORDER,
                    StockMovement.MovementType.IN_PURCHASE,
                ]),
                quantity=Decimal(str(random.randint(1, 3))),
                performed_by=self.users['pedro.munoz'],
                reference=f'AUTO-SEED-{d}',
            )

        self.stdout.write(f'  Spare parts: {len(self.spare_parts)}')

    # ------------------------------------------------------------------
    # Work orders (~50 in realistic state distribution)
    # ------------------------------------------------------------------
    def _create_work_orders(self):
        crusher_codes = [c for c in self.equipment if c.startswith(('CHP', 'CHS', 'CHT'))]

        wo_count = 0
        # 5 IN_PROGRESS
        in_progress_specs = [
            ('CHS-202', 'PMP-CMBO-MANTO', 'Cambio de manto y cóncavos CHS-202',
             'Cambio de revestimientos según pauta semestral. Verificar holgura excéntrica y aplicar pasta epoxi de zinc en cara posterior del manto antes de instalar.',
             'juan.perez', WorkOrder.Priority.HIGH, MaintenanceType.PM_USAGE),
            ('CHT-303', 'PMP-SEM-CHANC', 'Inspección semanal CHT-303',
             'Inspección semanal con énfasis en temperatura aceite (alarmas intermitentes >65°C últimos 7 días).',
             'maria.soto', WorkOrder.Priority.MEDIUM, MaintenanceType.PM_TIME),
            ('CIN-501', 'PMP-DIAR-CHANC', 'Engrase rodillos CIN-501',
             'Engrase semanal de rodillos portantes y de retorno. Verificar temperatura rodamientos motrices.',
             'pedro.munoz', WorkOrder.Priority.LOW, MaintenanceType.PM_TIME),
            ('CHS-201', 'PMP-MENS-CHANC', 'Termografía mensual CHS-201',
             'Termografía infrarroja en tablero eléctrico y motor principal. Reportar puntos calientes >30°C sobre ambiente.',
             'carlos.lagos', WorkOrder.Priority.MEDIUM, MaintenanceType.PM_TIME),
            ('CHS-203', 'PMP-MENS-CHANC', 'Análisis vibración CHS-203',
             'Toma de vibraciones rodamientos motor y contraeje (ISO 10816-3 Clase III). Comparar con tendencia histórica.',
             'roberto.salinas', WorkOrder.Priority.MEDIUM, MaintenanceType.PDM),
        ]
        for eq_code, plan_code, title, desc, assignee, prio, mtype in in_progress_specs:
            wo_count += 1
            wo = self._make_wo(
                number=f'WO-2026-{wo_count:05d}',
                equipment_code=eq_code,
                plan_code=plan_code,
                title=title,
                description=desc,
                priority=prio,
                mtype=mtype,
                status=WorkOrder.Status.IN_PROGRESS,
                assignee_username=assignee,
                window_start=self.now - timedelta(hours=4),
                window_end=self.now + timedelta(hours=8),
                started_at=self.now - timedelta(hours=2),
            )

        # 15 SCHEDULED in next 2 weeks
        for i in range(15):
            wo_count += 1
            eq_code = random.choice(crusher_codes)
            plan_code = random.choice(['PMP-DIAR-CHANC', 'PMP-SEM-CHANC', 'PMP-MENS-CHANC'])
            offset_days = random.randint(1, 14)
            self._make_wo(
                number=f'WO-2026-{wo_count:05d}',
                equipment_code=eq_code,
                plan_code=plan_code,
                title=f'Mantenimiento programado {eq_code}',
                description='Mantenimiento preventivo según pauta. Ejecutar con LOTO y EPP requerido.',
                priority=WorkOrder.Priority.MEDIUM,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.SCHEDULED,
                assignee_username=[
                    'juan.perez', 'maria.soto', 'pedro.munoz',
                    'carlos.lagos', 'roberto.salinas', 'felipe.reyes',
                ][i % 6],
                window_start=self.now + timedelta(days=offset_days),
                window_end=self.now + timedelta(days=offset_days + 1),
            )

        # 20 closed in last 60 days with metrics — distribute ISO 14224 codes
        # deterministically so every code in the taxonomy gets exercised in the demo.
        fm_codes = sorted(self.failure_codes.keys())
        cc_codes = sorted(self.cause_codes.keys())
        rm_codes = sorted(self.remedy_codes.keys())
        closed_technicians = ['juan.perez', 'maria.soto', 'pedro.munoz', 'carlos.lagos', 'roberto.salinas']
        for i in range(20):
            wo_count += 1
            eq_code = random.choice(crusher_codes)
            offset_days = random.randint(1, 60)
            actual = round(random.uniform(1.5, 8.0), 2)
            downtime = round(actual * random.uniform(0.6, 1.0), 2)
            # Every code is exercised at least once (round-robin).
            fc = fm_codes[i % len(fm_codes)]
            cc = cc_codes[i % len(cc_codes)]
            rc = rm_codes[i % len(rm_codes)]
            self._make_wo(
                number=f'WO-2026-{wo_count:05d}',
                equipment_code=eq_code,
                plan_code=random.choice(['PMP-SEM-CHANC', 'PMP-MENS-CHANC']),
                title=f'Mantenimiento ejecutado {eq_code}',
                description='Mantenimiento preventivo cerrado. Ver checklist y observaciones.',
                priority=WorkOrder.Priority.MEDIUM,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.CLOSED,
                assignee_username=closed_technicians[i % len(closed_technicians)],
                window_start=self.now - timedelta(days=offset_days + 1),
                window_end=self.now - timedelta(days=offset_days),
                started_at=self.now - timedelta(days=offset_days, hours=2),
                completed_at=self.now - timedelta(days=offset_days),
                closed_at=self.now - timedelta(days=offset_days - 1) if offset_days > 1 else self.now,
                closed_by_username='ana.riquelme',
                actual_hours=Decimal(str(actual)),
                downtime_hours=Decimal(str(downtime)),
                estimated_hours=Decimal(str(round(actual * random.uniform(0.8, 1.2), 2))),
                failure_code=fc,
                cause_code=cc,
                remedy_code=rc,
            )

        # 5 corrective emergencies (3 closed, 2 open)
        emergency_specs = [
            ('CHS-202', 'Vibración elevada en CHS-202', 'FM-006', 'CC-007', 'RM-006', WorkOrder.Status.IN_PROGRESS, 'juan.perez'),
            ('CHT-303', 'Temperatura aceite alta intermitente CHT-303', 'FM-001', 'CC-001', 'RM-001', WorkOrder.Status.PLANNED, 'maria.soto'),
            ('CHS-201', 'Filtro lubricación con dP elevado CHS-201', 'FM-002', 'CC-002', 'RM-002', WorkOrder.Status.CLOSED, 'juan.perez'),
            ('CHT-304', 'Trampa hidráulica no libera material CHT-304', 'FM-008', 'CC-009', 'RM-007', WorkOrder.Status.CLOSED, 'pedro.munoz'),
            ('CHP-001', 'Fuga aceite por sello de polvos CHP-001', 'FM-009', 'CC-008', 'RM-008', WorkOrder.Status.CLOSED, 'maria.soto'),
        ]
        for eq_code, title, fc, cc, rc, status, assignee in emergency_specs:
            wo_count += 1
            offset = random.randint(2, 30)
            kwargs = dict(
                number=f'WO-2026-{wo_count:05d}',
                equipment_code=eq_code,
                plan_code=None,
                title=title,
                description=f'Falla detectada en {eq_code}. Ver causa raíz y plan de acción correctivo.',
                priority=WorkOrder.Priority.CRITICAL,
                mtype=MaintenanceType.CM_EMERGENCY,
                status=status,
                assignee_username=assignee,
                window_start=self.now - timedelta(days=offset),
                window_end=self.now - timedelta(days=offset) + timedelta(hours=8),
                failure_code=fc,
                cause_code=cc,
                remedy_code=rc,
            )
            if status == WorkOrder.Status.CLOSED:
                kwargs.update(dict(
                    started_at=self.now - timedelta(days=offset, hours=2),
                    completed_at=self.now - timedelta(days=offset - 1),
                    closed_at=self.now - timedelta(days=offset - 1),
                    closed_by_username='ana.riquelme',
                    actual_hours=Decimal('5.5'),
                    downtime_hours=Decimal('4.2'),
                ))
            self._make_wo(**kwargs)

        # 3 with external_reference simulating SAP-originated WOs
        for i in range(3):
            wo_count += 1
            eq_code = random.choice(crusher_codes)
            self._make_wo(
                number=f'WO-2026-{wo_count:05d}',
                equipment_code=eq_code,
                plan_code=None,
                title=f'OT originada en SAP - {eq_code}',
                description='Orden de trabajo importada desde SAP PM. Requiere ejecución y devolución de confirmación al sistema corporativo.',
                priority=WorkOrder.Priority.HIGH,
                mtype=MaintenanceType.CM_PLANNED,
                status=WorkOrder.Status.SCHEDULED,
                assignee_username='juan.perez',
                window_start=self.now + timedelta(days=2),
                window_end=self.now + timedelta(days=3),
                external_reference=f'SAP-{2026000000 + wo_count}',
            )

        self.stdout.write(f'  Work orders: {wo_count}')

    def _make_wo(
        self,
        *,
        number,
        equipment_code,
        plan_code,
        title,
        description,
        priority,
        mtype,
        status,
        assignee_username,
        window_start,
        window_end,
        started_at=None,
        completed_at=None,
        closed_at=None,
        closed_by_username=None,
        actual_hours=None,
        downtime_hours=None,
        estimated_hours=None,
        failure_code=None,
        cause_code=None,
        remedy_code=None,
        external_reference=None,
    ):
        eq = self.equipment[equipment_code]
        plan = self.plans.get(plan_code) if plan_code else None
        procedure = (
            plan.procedures.order_by('id').first() if plan else None
        )
        wo, created = WorkOrder.objects.get_or_create(
            number=number,
            defaults=dict(
                company=self.company,
                division=self.division,
                equipment=eq,
                plan=plan,
                procedure=procedure,
                maintenance_type=mtype,
                priority=priority,
                status=status,
                title=title,
                description=description,
                window_start=window_start,
                window_ideal=window_start + (window_end - window_start) / 2,
                window_end=window_end,
                assigned_to=self.users[assignee_username],
                requested_by=self.users['patricia.vega'],
                started_at=started_at,
                completed_at=completed_at,
                closed_at=closed_at,
                closed_by=self.users[closed_by_username] if closed_by_username else None,
                actual_hours=actual_hours,
                downtime_hours=downtime_hours,
                estimated_hours=estimated_hours,
                failure_code=self.failure_codes.get(failure_code) if failure_code else None,
                cause_code=self.cause_codes.get(cause_code) if cause_code else None,
                remedy_code=self.remedy_codes.get(remedy_code) if remedy_code else None,
                external_reference=external_reference,
            ),
        )
        if created and status != WorkOrder.Status.REQUESTED:
            WorkOrderStatusLog.objects.create(
                work_order=wo,
                from_status=WorkOrder.Status.REQUESTED,
                to_status=status,
                changed_by=self.users['patricia.vega'],
                reason='Seed inicial',
            )
        if created and procedure is not None:
            create_or_replace_procedure_snapshot(
                wo, procedure=procedure, reason='Initial snapshot at seed',
            )
        return wo

    # ------------------------------------------------------------------
    # Shutdowns / Paradas programadas (mirrors PDF sections 3.4 & 3.5)
    # ------------------------------------------------------------------
    def _create_shutdowns(self):
        # External providers (OEM + contractors)
        provider_specs = [
            ('OEM Chancadores Demo', 'Contacto OEM', 'oem@demo.example.com', '+56 9 8765 4321', 'OEM chancadores Metso/Nordberg', 'OC-2026-METSO-001'),
            ('Servicios Rodamientos Demo', 'Contacto Rodamientos', 'rodamientos@demo.example.com', '+56 9 7654 3210', 'Rodamientos y alineación láser', 'OC-2026-SKF-001'),
            ('Laboratorio Análisis Demo', 'Contacto Laboratorio', 'laboratorio@demo.example.com', '+56 9 6543 2109', 'Análisis de aceite y ferrografía', 'OC-2026-SGS-001'),
            ('Grúas Demo SpA', 'Contacto Grúas', 'gruas@demo.example.com', '+56 9 5432 1098', 'Grúas de alto tonelaje (100+ t)', 'OC-2026-GRUAS-001'),
            ('Electro Montajes Demo', 'Contacto Electro', 'electro@demo.example.com', '+56 9 4321 0987', 'Montaje eléctrico e instrumentación', 'OC-2026-EMN-001'),
            # Etapa D upgrade — extra provider for hydraulic maintenance scenarios.
            ('Servicios Hidráulicos Demo Ltda.', 'Contacto Hidráulica', 'hidraulica@demo.example.com',
             '+56 9 3210 9876', 'Mantenimiento hidráulico industrial (bombas, cilindros, trampas)',
             'OC-2026-SHN-001'),
        ]
        self.providers = {}
        for name, contact, email, phone, specialty, contract in provider_specs:
            obj, _ = ExternalProvider.objects.get_or_create(
                company=self.company,
                name=name,
                defaults=dict(
                    contact_name=contact,
                    contact_email=email,
                    contact_phone=phone,
                    specialty=specialty,
                    contract_reference=contract,
                ),
            )
            self.providers[name] = obj

        # --- Parada Semestral (próxima, en 59 días) ---
        # Mirrors PDF §3.4: "REQUIERE PARADA TOTAL DE EQUIPO – Mínimo 48 h.
        # Coordinar con Planificación y Operaciones con 30 días de anticipación."
        sem_start = self.now + timedelta(days=59)
        sem_end = sem_start + timedelta(hours=72)  # 3 días planificados
        sem_planning_deadline = (self.now + timedelta(days=29)).date()
        sem_notification = (self.now + timedelta(days=14)).date()

        sd_sem, created_sem = PlannedShutdown.objects.get_or_create(
            code='SD-2026-001',
            defaults=dict(
                company=self.company,
                division=self.division,
                name='Parada Semestral Chancado Primario y Secundario - Jul 2026',
                shutdown_type=PlannedShutdown.ShutdownType.SEMIANNUAL,
                status=PlannedShutdown.Status.APPROVED,
                planned_start=sem_start,
                planned_end=sem_end,
                planning_deadline=sem_planning_deadline,
                notification_date=sem_notification,
                estimated_man_hours=Decimal('480'),
                estimated_cost=Decimal('185000.00'),
                coordinator=self.users['patricia.vega'],
                approved_by=self.users['carlos.munoz'],
                external_resources=[
                    'Representante OEM Metso (2 técnicos, 3 días)',
                    'Grúa 120 t para extracción de manto primario',
                    'Alineación láser SKF (1 técnico, 1 día)',
                ],
                special_permits=[
                    'LOTO completo líneas 1 y 2',
                    'Permiso de trabajo en altura (cambio manto primario)',
                    'Permiso de izaje crítico (>50 t)',
                    'Corte de energía subestación SE-CHN',
                ],
                notes=(
                    'Parada programada según pauta semestral. Alcance principal:\n'
                    '- CHP-001: cambio revestimientos manto y cóncavos (Mn 18-22%), '
                    'inspección holguras excéntrica (radial <1.5 mm), alineación láser, '
                    'cambio correas V contraeje\n'
                    '- CHS-201/202/203: inspección END carcasas, cambio bujes si desgaste >0.5 mm, '
                    'prueba presión hidráulica 1.5x, cambio filtros absolutos\n'
                    '- Verificación y calibración de todos los instrumentos de proceso\n'
                    '- Inspección estructuras de soporte y anclajes (torque pernos fundación)\n\n'
                    'Duración estimada: 72 h (3 turnos continuos). Requiere coordinación con '
                    'Operaciones para desviación de mineral a stockpile.'
                ),
            ),
        )
        if created_sem:
            # Attach equipment
            for code in ['CHP-001', 'CHS-201', 'CHS-202', 'CHS-203']:
                if code in self.equipment:
                    sd_sem.equipment.add(self.equipment[code])

            # Phases (mirrors the actual sequence of a semestral stop)
            phases_sem = [
                ('Preparación y aislamiento', 0, 8,
                 'Vaciado de cámaras, LOTO completo, verificación ausencia de energía, purga acumuladores hidráulicos, montaje de grúa.'),
                ('Inspección y desmontaje', 8, 24,
                 'Desmontaje cóncavos superiores, extracción manto primario con grúa 120t, inspección END carcasas (UT phased array), medición holguras excéntricas.'),
                ('Reemplazo de componentes', 24, 56,
                 'Instalación manto nuevo con pasta epoxi de zinc, cambio bujes bronce, reemplazo correas V, cambio sellos hidráulicos, cambio filtros absolutos 10µm.'),
                ('Alineación y calibración', 56, 64,
                 'Alineación láser contraeje-motor (<0.05 mm), calibración instrumentos proceso, prueba presión hidráulica 1.5x nominal.'),
                ('Asentamiento y arranque', 64, 72,
                 'Asentamiento revestimientos a 50% carga (4h), re-apriete pernos cóncavos, verificación lubricación, retiro LOTO, arranque controlado, monitoreo primera hora.'),
            ]
            for order, (name, h_start, h_end, notes) in enumerate(phases_sem, 1):
                ShutdownPhase.objects.get_or_create(
                    shutdown=sd_sem,
                    order=order,
                    defaults=dict(
                        name=name,
                        planned_start=sem_start + timedelta(hours=h_start),
                        planned_end=sem_start + timedelta(hours=h_end),
                    ),
                )

            # Resources
            sem_resources = [
                ('OEM_REPRESENTATIVE', 'Técnicos OEM Chancadores (2 personas)', 'OEM Chancadores Demo', 2, Decimal('45000')),
                ('CRANE', 'Grúa telescópica 120 t', 'Grúas Demo SpA', 1, Decimal('28000')),
                ('CONTRACTOR', 'Alineación láser SKF', 'Servicios Rodamientos Demo', 1, Decimal('8500')),
                ('INTERNAL_CREW', 'Cuadrilla mecánica turno A+B (8 técnicos)', None, 8, None),
                ('INTERNAL_CREW', 'Cuadrilla eléctrica/instrumentación (3 técnicos)', None, 3, None),
                ('SPECIAL_TOOL', 'Herramienta especial giro de bowl MP1000', None, 1, None),
                ('SPECIAL_TOOL', 'Equipo UT phased array para END carcasas', None, 1, None),
                ('MATERIAL', 'Revestimientos manto Mn 18-22% (1 juego primario + 3 secundarios)', None, 4, Decimal('46000')),
                ('MATERIAL', 'Pasta epoxi de zinc para asentamiento', None, 12, Decimal('3600')),
                ('MATERIAL', 'Bujes bronce Cu-Sn-Pb (si desgaste >0.5 mm)', None, 4, Decimal('16800')),
            ]
            for rtype, desc, provider_name, qty, cost in sem_resources:
                ShutdownResource.objects.get_or_create(
                    shutdown=sd_sem,
                    resource_type=rtype,
                    description=desc,
                    defaults=dict(
                        provider=self.providers.get(provider_name) if provider_name else None,
                        quantity=qty,
                        required_from=sem_start,
                        required_until=sem_end,
                        confirmed=rtype in ('INTERNAL_CREW', 'MATERIAL'),
                        cost_estimate=cost,
                    ),
                )

            # ---- Work orders within the shutdown with CRITICAL PATH ----
            # The critical path is the longest dependency chain that defines
            # the minimum total duration of the shutdown. Tasks NOT on the
            # critical path can be parallelized; tasks ON it cannot slip
            # without delaying the whole shutdown. Mirrors how OEM teams
            # actually plan a semestral stop in a copper crushing plant.
            sem_phases_list = list(
                ShutdownPhase.objects.filter(shutdown=sd_sem).order_by('order')
            )

            # (key, phase_idx, equipment, title, description, hours, deps, critical)
            sem_wo_specs = [
                # Phase 1 — Preparation & isolation (parallel)
                ('p1-loto-chp', 0, 'CHP-001',
                 'LOTO completo Chancador Primario CHP-001',
                 'Vaciado de cámara, desenergización motor 600 kW, bloqueo válvulas hidráulicas, '
                 'verificación ausencia de energía, purga acumuladores. Camino crítico: bloquea inicio del overhaul primario.',
                 4, [], True),
                ('p1-loto-chs', 0, 'CHS-201',
                 'LOTO completo Chancadores Secundarios CHS-201/202/203',
                 'Aislamiento eléctrico/hidráulico de las 3 unidades MP1000 en paralelo.',
                 4, [], False),

                # Phase 2 — Dismantle & inspect
                ('p2-desmontaje-chp', 1, 'CHP-001',
                 'Desmontaje cóncavo superior + extracción de manto CHP-001',
                 'Aflojar pernos de corona con torquímetro, levantar cóncavo con grúa puente 120 t, '
                 'usar botón hidráulico de desmontaje, extraer conjunto cabeza-manto. ACTIVIDAD MÁS LARGA del camino crítico.',
                 16, ['p1-loto-chp'], True),
                ('p2-end-chs', 1, 'CHS-201',
                 'Inspección END (UT phased array) carcasas CHS-201/202/203',
                 'Ultrasonido por haz angular en zonas de alta tensión según mapa MAD-END-001. '
                 'Sin discontinuidades >5 mm. Paralelo al desmontaje del primario.',
                 8, ['p1-loto-chs'], False),
                ('p2-holguras-chs', 1, 'CHS-202',
                 'Medición de holguras conjunto excéntrico CHS-201/202/203',
                 'Holgura radial buje excéntrico <1.5 mm, holgura axial según plano. '
                 'Define necesidad de reemplazo de bujes en fase 3.',
                 6, ['p2-end-chs'], False),

                # Phase 3 — Replace components
                ('p3-instalacion-chp', 2, 'CHP-001',
                 'Instalación manto y cóncavos nuevos CHP-001 (Mn 18-22%)',
                 'Aplicar pasta epoxi de zinc en cara posterior, instalar manto en cabeza, '
                 'instalar cóncavos superiores, apretar pernos en cruz al torque especificado por OEM Metso. '
                 'Camino crítico: el chancador primario es el cuello de botella de toda la planta.',
                 24, ['p2-desmontaje-chp'], True),
                ('p3-bujes-chs', 2, 'CHS-201',
                 'Cambio bujes bronce Cu-Sn-Pb CHS (si desgaste >0.5 mm)',
                 'Reemplazo solo donde la inspección lo determinó. Refrigerar bujes para ajuste con prensa.',
                 16, ['p2-holguras-chs'], False),
                ('p3-sellos-chs', 2, 'CHS-202',
                 'Cambio juntas y sellos sistema hidráulico CHS-201/202/203',
                 'Sellos Viton/NBR según ficha técnica. Sin fugas al reinicio.',
                 8, ['p2-holguras-chs'], False),
                ('p3-filtros', 2, 'CHS-203',
                 'Cambio filtros absolutos aceite (10 micrones) y respiraderos',
                 'Filtros OEM Pall/Parker en todos los chancadores. Registrar en SAP-PM.',
                 4, [], False),

                # Phase 4 — Alignment & calibration
                ('p4-alineacion-chp', 3, 'CHP-001',
                 'Alineación láser contraeje–motor principal CHP-001',
                 'Desalineación angular <0.05 mm/100 mm, offset <0.05 mm. Solo se puede ejecutar '
                 'tras instalación completa de revestimientos. Camino crítico.',
                 6, ['p3-instalacion-chp'], True),
                ('p4-calibracion', 3, 'CHS-201',
                 'Calibración instrumentos de proceso (todos los chancadores)',
                 'Verificación sensores temperatura aceite (±2°C), presión, vibración. '
                 'Certificado de calibración con incertidumbre <0.5%.',
                 6, [], False),

                # Phase 5 — Settling & startup (all critical)
                ('p5-asentamiento-chp', 4, 'CHP-001',
                 'Asentamiento revestimientos CHP-001 a 50% carga (4 h)',
                 'Operar a carga reducida durante 4 h continuas para asentar el manto. '
                 'No se puede acortar — está en el manual OEM.',
                 4, ['p4-alineacion-chp'], True),
                ('p5-reapriete-chp', 4, 'CHP-001',
                 'Re-apriete pernos cóncavos CHP-001 al torque final',
                 'Tras el asentamiento, los pernos requieren re-apriete porque la pasta epoxi se acomodó.',
                 2, ['p5-asentamiento-chp'], True),
                ('p5-arranque-chp', 4, 'CHP-001',
                 'Arranque controlado y monitoreo primera hora CHP-001',
                 'Verificación parámetros de lubricación, retiro de bloqueos, arranque según procedimiento estándar, '
                 'monitoreo continuo de vibración/temperatura/presión. Entrega formal a operaciones.',
                 2, ['p5-reapriete-chp'], True),
            ]

            # Compute per-WO time windows so the Gantt chart shows proportional
            # bars. Strategy:
            #  - Each WO starts when its dependencies finish (or at the start
            #    of its phase if it has no deps)
            #  - WOs without deps but within the same phase start at the phase
            #    start (parallel execution)
            #  - end = start + estimated_hours
            # This produces a realistic critical-path waterfall for the Gantt.
            phase_starts = {idx: sem_start + timedelta(hours=h_start) for idx, (_, h_start, _, _) in enumerate(phases_sem)}
            wo_windows: dict[str, tuple] = {}  # key -> (start, end)
            for (key, phase_idx, _eq, _t, _d, hours, deps, _c) in sem_wo_specs:
                if deps:
                    dep_end = max(wo_windows[dk][1] for dk in deps if dk in wo_windows)
                    start = max(dep_end, phase_starts[phase_idx])
                else:
                    start = phase_starts[phase_idx]
                end = start + timedelta(hours=hours)
                wo_windows[key] = (start, end)

            # First pass: create the WOs and ShutdownWorkOrder rows
            sem_swo_map = {}  # key -> ShutdownWorkOrder
            for idx, (key, phase_idx, eq_code, title, desc, hours, _deps, is_critical) in enumerate(sem_wo_specs):
                wo_number = f'WO-2026-S{idx + 1:04d}'
                wo_start, wo_end = wo_windows[key]
                wo = self._make_wo(
                    number=wo_number,
                    equipment_code=eq_code,
                    plan_code='PMP-SEMSTRL-CHANC',
                    title=title,
                    description=desc,
                    priority=WorkOrder.Priority.HIGH,
                    mtype=MaintenanceType.PM_TIME,
                    status=WorkOrder.Status.SCHEDULED,
                    assignee_username='juan.perez',
                    window_start=wo_start,
                    window_end=wo_end,
                    estimated_hours=Decimal(str(hours)),
                )
                swo = ShutdownWorkOrder.objects.create(
                    shutdown=sd_sem,
                    phase=sem_phases_list[phase_idx],
                    work_order=wo,
                    sequence=idx + 1,
                    is_critical_path=is_critical,
                    notes='Camino crítico — no puede deslizarse sin extender la parada.' if is_critical else '',
                )
                sem_swo_map[key] = swo

            # Second pass: wire up dependencies
            for (key, _phase, _eq, _t, _d, _h, deps, _c) in sem_wo_specs:
                swo = sem_swo_map[key]
                for dep_key in deps:
                    if dep_key in sem_swo_map:
                        swo.depends_on.add(sem_swo_map[dep_key])

            # Critical path summary: 4 + 16 + 24 + 6 + 4 + 2 + 2 = 58 h
            # Total parallel work elsewhere: ~60 h compressed into the same window

        # --- Parada Anual / Gran Parada (en 5 meses) ---
        # Mirrors PDF §3.5: "PARADA MAYOR – Requiere planificación con 60 días
        # de anticipación, listado de repuestos mayor y disponibilidad de grúa
        # de alto tonelaje (mínimo 100 t). Duración estimada: 5-7 días por equipo."
        anual_start = self.now + timedelta(days=150)
        anual_end = anual_start + timedelta(days=7)
        anual_planning = (self.now + timedelta(days=90)).date()
        anual_notif = (self.now + timedelta(days=60)).date()

        sd_anual, created_anual = PlannedShutdown.objects.get_or_create(
            code='SD-2026-002',
            defaults=dict(
                company=self.company,
                division=self.division,
                name='Gran Parada Anual Planta de Chancado - Sep 2026',
                shutdown_type=PlannedShutdown.ShutdownType.ANNUAL,
                status=PlannedShutdown.Status.PLANNING,
                planned_start=anual_start,
                planned_end=anual_end,
                planning_deadline=anual_planning,
                notification_date=anual_notif,
                estimated_man_hours=Decimal('1200'),
                estimated_cost=Decimal('520000.00'),
                coordinator=self.users['patricia.vega'],
                external_resources=[
                    'Equipo OEM Metso completo (4 técnicos, 7 días)',
                    'Grúa 150 t para overhaul primario',
                    'Servicio rebobinado motor (si diagnóstico indica, >30000 h)',
                    'Inspector END certificado ASNT Level II',
                ],
                special_permits=[
                    'LOTO completo planta chancado (todas las líneas)',
                    'Permiso de trabajo en altura extendido (7 días)',
                    'Permiso de izaje crítico (>100 t)',
                    'Corte total subestación eléctrica chancado',
                    'Permiso de espacio confinado (inspección interior carcasas)',
                ],
                notes=(
                    'Gran parada anual (overhaul) según pauta §3.5. Alcance:\n'
                    '- CHP-001: desmontaje completo para inspección mayor, '
                    'evaluación eje principal (acero forjado 4140), inspección/rectificación '
                    'carcasa excéntrica (ovalización <0.3 mm), reemplazo todos los bujes bronce, '
                    'inspección completa araña con END, flush completo sistema aceite '
                    '(pureza ISO 17/15/12)\n'
                    '- CHS/CHT (7 equipos): reemplazo placa desgaste inferior, revisión '
                    'IC50/MCP con actualización firmware, reemplazo motor principal si >30000 h\n'
                    '- Revisión carcasa principal e inferior (recargue si <80%)\n'
                    '- Actualización plan repuestos críticos en SAP-PM según consumo del año\n'
                    '- Reporte final de inspección mayor con fotografías y registro de mediciones\n\n'
                    'Duración estimada: 7 días (168 h). Requiere derivación total del mineral '
                    'a ruta alternativa o stockpile durante la parada.'
                ),
            ),
        )
        if created_anual:
            # Attach all crushing equipment
            for code, eq in self.equipment.items():
                if code.startswith(('CHP', 'CHS', 'CHT')):
                    sd_anual.equipment.add(eq)

            phases_anual = [
                ('Movilización y preparación', 0, 12,
                 'Llegada equipo OEM, montaje grúa 150t, preparación LOTO total, descarga de cámara, purga sistemas.'),
                ('Desmontaje e inspección mayor', 12, 48,
                 'Desmontaje completo chancadores (seguir secuencia OEM), fotografiar estado, inspección dimensional vs planos, END en puntos críticos.'),
                ('Overhaul componentes principales', 48, 120,
                 'Reemplazo eje principal si fisura, rectificación carcasa excéntrica, cambio bujes bronce (refrigerar para ajuste con prensa), reemplazo placas desgaste, flush sistema aceite.'),
                ('Reensamblaje y pruebas', 120, 152,
                 'Reinstalación componentes, alineación láser, calibración instrumentos, prueba FAT sistema IC50/MCP, prueba presión hidráulica, verificación eléctrica (>100 MΩ aislamiento).'),
                ('Arranque y comisionamiento', 152, 168,
                 'Arranque en vacío (2h), carga progresiva 25%→50%→75%→100%, monitoreo vibraciones/temperatura/presión en tiempo real, entrega a operaciones.'),
            ]
            for order, (name, h_start, h_end, notes) in enumerate(phases_anual, 1):
                ShutdownPhase.objects.get_or_create(
                    shutdown=sd_anual,
                    order=order,
                    defaults=dict(
                        name=name,
                        planned_start=anual_start + timedelta(hours=h_start),
                        planned_end=anual_start + timedelta(hours=h_end),
                    ),
                )

            anual_resources = [
                ('OEM_REPRESENTATIVE', 'Equipo OEM Chancadores completo (4 técnicos, 7 días)', 'OEM Chancadores Demo', 4, Decimal('95000')),
                ('CRANE', 'Grúa telescópica 150 t (7 días)', 'Grúas Demo SpA', 1, Decimal('52000')),
                ('CONTRACTOR', 'Inspector END certificado ASNT Level II', 'Laboratorio Análisis Demo', 1, Decimal('12000')),
                ('CONTRACTOR', 'Montaje eléctrico e instrumentación', 'Electro Montajes Demo', 3, Decimal('18000')),
                ('INTERNAL_CREW', 'Cuadrilla mecánica reforzada (12 técnicos, turnos 24h)', None, 12, None),
                ('INTERNAL_CREW', 'Cuadrilla eléctrica/instrumentación (4 técnicos)', None, 4, None),
                ('SPECIAL_TOOL', 'Equipo UT phased array + tintas penetrantes', None, 1, None),
                ('SPECIAL_TOOL', 'Prensa hidráulica para montaje bujes (refrigeración criogénica)', None, 1, None),
                ('MATERIAL', 'Eje principal acero forjado 4140 (si aplica)', None, 1, Decimal('85000')),
                ('MATERIAL', 'Juego completo bujes bronce primario + secundarios', None, 8, Decimal('33600')),
                ('MATERIAL', 'Revestimientos manto y cóncavos (todos los equipos)', None, 8, Decimal('95000')),
                ('MATERIAL', 'Aceite ISO VG 220 para flush + recarga (3000 L)', None, 15, Decimal('12750')),
            ]
            for rtype, desc, provider_name, qty, cost in anual_resources:
                ShutdownResource.objects.get_or_create(
                    shutdown=sd_anual,
                    resource_type=rtype,
                    description=desc,
                    defaults=dict(
                        provider=self.providers.get(provider_name) if provider_name else None,
                        quantity=qty,
                        required_from=anual_start,
                        required_until=anual_end,
                        confirmed=False,
                        cost_estimate=cost,
                    ),
                )

        # --- Parada completada (historial) ---
        # Una parada de oportunidad que ya se ejecutó hace 45 días
        opp_start = self.now - timedelta(days=45)
        opp_end = opp_start + timedelta(hours=16)

        sd_opp, created_opp = PlannedShutdown.objects.get_or_create(
            code='SD-2026-003',
            defaults=dict(
                company=self.company,
                division=self.division,
                name='Parada de Oportunidad - Cambio manto CHS-203 + inspección CIN-503',
                shutdown_type=PlannedShutdown.ShutdownType.OPPORTUNITY,
                status=PlannedShutdown.Status.COMPLETED,
                planned_start=opp_start,
                planned_end=opp_end,
                actual_start=opp_start + timedelta(hours=1),
                actual_end=opp_end + timedelta(hours=2),
                planning_deadline=(opp_start - timedelta(days=7)).date(),
                notification_date=(opp_start - timedelta(days=3)).date(),
                estimated_man_hours=Decimal('64'),
                actual_man_hours=Decimal('72'),
                estimated_cost=Decimal('32000.00'),
                actual_cost=Decimal('35800.00'),
                coordinator=self.users['ana.riquelme'],
                approved_by=self.users['carlos.munoz'],
                notes=(
                    'Parada de oportunidad aprovechando detención por falta de mineral (stockpile vacío).\n'
                    '- CHS-203: cambio anticipado de manto por desgaste acelerado detectado en inspección mensual\n'
                    '- CIN-503: cambio de 4 rodillos portantes con temperatura >70°C y reemplazo scrapers\n'
                    'Ejecutada con 2h de sobretiempo vs plan por dificultad en extracción del manto viejo.'
                ),
            ),
        )
        if created_opp:
            for code in ['CHS-203', 'CIN-503']:
                if code in self.equipment:
                    sd_opp.equipment.add(self.equipment[code])

            # Single execution phase + critical-path WOs (historical record)
            opp_phase = ShutdownPhase.objects.create(
                shutdown=sd_opp,
                order=1,
                name='Ejecución única (16 h planificadas, 18 h reales)',
                planned_start=opp_start,
                planned_end=opp_end,
                actual_start=opp_start + timedelta(hours=1),
                actual_end=opp_end + timedelta(hours=2),
                status=ShutdownPhase.Status.COMPLETED,
            )

            # Two WOs on the critical path (the mantle change is the bottleneck;
            # the conveyor work runs in parallel but its scrapers depend on
            # finishing the rollers)
            opp_wo_specs = [
                ('opp-manto', 'CHS-203',
                 'Cambio anticipado de manto CHS-203 (parada de oportunidad)',
                 'Cambio adelantado por desgaste acelerado detectado en inspección semanal. '
                 'Procedimiento estándar: vaciado, LOTO, desmontaje cóncavo, extracción manto, '
                 'instalación nuevo + asentamiento. Tomó 2 h más por dificultad en extracción del manto viejo.',
                 8, 10, [], True),
                ('opp-rodillos', 'CIN-503',
                 'Cambio 4 rodillos portantes CIN-503',
                 'Reemplazo de rodillos con temperatura >70°C detectados en termografía. '
                 'Trabajo en paralelo al cambio de manto.',
                 4, 4, [], False),
                ('opp-scrapers', 'CIN-503',
                 'Reemplazo scrapers CIN-503',
                 'Cambio de raspadores tras instalación de rodillos nuevos. '
                 'Camino crítico de la cinta — depende de rodillos.',
                 2, 2, ['opp-rodillos'], True),
            ]

            # Compute per-WO windows for the opportunity stop
            opp_windows: dict[str, tuple] = {}
            for (key, _eq, _t, _d, est_hours, _r, deps, _c) in opp_wo_specs:
                if deps:
                    dep_end = max(opp_windows[dk][1] for dk in deps if dk in opp_windows)
                    start = dep_end
                else:
                    start = opp_start
                end = start + timedelta(hours=est_hours)
                opp_windows[key] = (start, end)

            opp_swo_map = {}
            for idx, (key, eq_code, title, desc, est_hours, real_hours, deps, is_critical) in enumerate(opp_wo_specs):
                wo_start, wo_end = opp_windows[key]
                wo = self._make_wo(
                    number=f'WO-2026-O{idx + 1:04d}',
                    equipment_code=eq_code,
                    plan_code=None,
                    title=title,
                    description=desc,
                    priority=WorkOrder.Priority.HIGH,
                    mtype=MaintenanceType.CM_PLANNED,
                    status=WorkOrder.Status.CLOSED,
                    assignee_username='juan.perez',
                    window_start=wo_start,
                    window_end=wo_end,
                    started_at=wo_start,
                    completed_at=wo_end + timedelta(hours=0.5 if is_critical else 0),
                    closed_at=opp_end + timedelta(hours=2),
                    closed_by_username='ana.riquelme',
                    estimated_hours=Decimal(str(est_hours)),
                    actual_hours=Decimal(str(real_hours)),
                    downtime_hours=Decimal(str(real_hours)),
                )
                swo = ShutdownWorkOrder.objects.create(
                    shutdown=sd_opp,
                    phase=opp_phase,
                    work_order=wo,
                    sequence=idx + 1,
                    is_critical_path=is_critical,
                    notes='Histórico — cerrada' if is_critical else '',
                )
                opp_swo_map[key] = swo

            for (key, _eq, _t, _d, _e, _r, deps, _c) in opp_wo_specs:
                swo = opp_swo_map[key]
                for dep_key in deps:
                    if dep_key in opp_swo_map:
                        swo.depends_on.add(opp_swo_map[dep_key])

        self.stdout.write(f'  Shutdowns: 3 (1 approved, 1 planning, 1 completed) + {len(self.providers)} providers')

    # ------------------------------------------------------------------
    # Checklist responses (rellena las OTs IN_PROGRESS y CLOSED con
    # respuestas realistas para que la demo muestre el trabajo del técnico)
    # ------------------------------------------------------------------
    def _create_checklist_responses(self):
        # Unidades y rangos plausibles por tipo de paso, inferidos del texto.
        # Mapa (substring en descripción → (unit, value_fn)).
        def _measurement_value(description: str) -> tuple[Decimal, str | None, bool]:
            desc = description.lower()
            # (within_spec, numeric, unit)
            if 'temperatura aceite lubricación entrada' in desc:
                return Decimal(str(round(random.uniform(36, 43), 1))), '°C', True
            if 'temperatura aceite lubricación salida' in desc:
                return Decimal(str(round(random.uniform(48, 57), 1))), '°C', True
            if 'presión aceite' in desc:
                return Decimal(str(round(random.uniform(2.0, 3.2), 2))), 'bar', True
            if 'filtros aceite lubricación si dp' in desc or 'dp >' in desc:
                return Decimal(str(round(random.uniform(0.6, 1.3), 2))), 'bar', True
            if 'ajuste de css' in desc:
                return Decimal(str(round(random.uniform(23, 27), 1))), 'mm', True
            if 'calibración sensores de temperatura' in desc:
                return Decimal(str(round(random.uniform(-1.2, 1.2), 2))), '°C', True
            if 'espesor revestimientos' in desc:
                return Decimal(str(round(random.uniform(42, 68), 1))), 'mm', True
            if 'holgura entre manto y cóncavo' in desc:
                return Decimal(str(round(random.uniform(18, 32), 1))), 'mm', True
            if 'tensión correas' in desc:
                return Decimal(str(round(random.uniform(10.5, 13.5), 1))), 'mm/kg', True
            if 'placa giratoria' in desc:
                return Decimal(str(round(random.uniform(22, 35), 1))), 'mm', True
            if 'análisis de vibraciones' in desc:
                return Decimal(str(round(random.uniform(1.8, 3.4), 2))), 'mm/s', True
            if 'termografía' in desc:
                return Decimal(str(round(random.uniform(12, 26), 1))), '°C', True
            if 'holguras conjunto excéntrico' in desc:
                return Decimal(str(round(random.uniform(0.6, 1.3), 2))), 'mm', True
            if 'bujes de bronce' in desc:
                return Decimal(str(round(random.uniform(0.15, 0.38), 2))), 'mm', True
            if 'caudal nominal' in desc:
                return Decimal(str(round(random.uniform(93, 107), 1))), '%', True
            if 'aislamiento' in desc or 'megoh' in desc or 'mω' in desc:
                return Decimal(str(round(random.uniform(180, 350), 0))), 'MΩ', True
            if 'alineación láser' in desc:
                return Decimal(str(round(random.uniform(0.015, 0.04), 3))), 'mm/100mm', True
            if 'prueba presión hidráulica' in desc:
                return Decimal(str(round(random.uniform(0.0, 0.15), 2))), 'bar/30min', True
            if 'temperatura rodamientos' in desc:
                return Decimal(str(round(random.uniform(42, 58), 1))), '°C', True
            if 'vibración rodamientos harnero' in desc:
                return Decimal(str(round(random.uniform(3.2, 5.8), 2))), 'mm/s', True
            if 'área abierta efectiva' in desc:
                return Decimal(str(round(random.uniform(72, 88), 0))), '%', True
            if 'desgaste poleas' in desc:
                return Decimal(str(round(random.uniform(2, 6), 1))), 'mm', True
            # Fallback genérico
            return Decimal(str(round(random.uniform(1, 10), 2))), None, True

        created = 0
        wos = WorkOrder.objects.filter(
            company=self.company,
            plan__isnull=False,
        ).exclude(status=WorkOrder.Status.SCHEDULED).prefetch_related('plan__procedures__checklist_items')

        for wo in wos:
            procedures = list(wo.plan.procedures.all())
            if not procedures:
                continue
            templates = list(procedures[0].checklist_items.all().order_by('order'))
            if not templates:
                continue

            # Para IN_PROGRESS: completar ~65% de los pasos (técnico en terreno)
            # Para CLOSED / COMPLETED: completar 100%
            if wo.status == WorkOrder.Status.IN_PROGRESS:
                fill_ratio = 0.65
                base_time = wo.started_at or (self.now - timedelta(hours=2))
            else:
                fill_ratio = 1.0
                base_time = wo.completed_at or wo.closed_at or (self.now - timedelta(days=1))

            n_fill = max(1, int(len(templates) * fill_ratio))
            technician = wo.assigned_to or self.users['juan.perez']

            for i, tpl in enumerate(templates[:n_fill]):
                completed_at = base_time + timedelta(minutes=5 * i)
                kwargs = dict(
                    work_order=wo,
                    template=tpl,
                    completed_by=technician,
                    completed_at=completed_at,
                    started_at=completed_at - timedelta(minutes=3),
                    duration_minutes=random.randint(2, 6),
                    synced=True,
                )
                if tpl.step_type == ChecklistTemplate.StepType.CHECK:
                    kwargs['value_check'] = True
                    kwargs['is_within_spec'] = True
                elif tpl.step_type == ChecklistTemplate.StepType.MEASUREMENT:
                    value, _unit, in_spec = _measurement_value(tpl.description)
                    kwargs['value_numeric'] = value
                    kwargs['is_within_spec'] = in_spec
                else:
                    kwargs['value_text'] = 'OK'
                    kwargs['is_within_spec'] = True
                # Inyectar anomalías realistas para el storyline
                if 'CHT-303' in (wo.equipment.code or '') and 'temperatura aceite' in tpl.description.lower() and 'salida' in tpl.description.lower():
                    kwargs['value_numeric'] = Decimal('62.5')
                    kwargs['is_within_spec'] = False
                    kwargs['notes'] = 'Lectura sobre 60 °C — enfriador con caudal bajo sospechado.'
                if 'CHS-202' in (wo.equipment.code or '') and 'vibraciones' in tpl.description.lower():
                    kwargs['value_numeric'] = Decimal('4.70')
                    kwargs['is_within_spec'] = False
                    kwargs['notes'] = 'RMS sobre 4.5 mm/s — inspeccionar rodamientos contraeje.'

                ChecklistResponse.objects.get_or_create(
                    work_order=wo, template=tpl,
                    defaults=kwargs,
                )
                created += 1

        self.stdout.write(f'  Checklist responses: {created}')

    # ------------------------------------------------------------------
    # Oil analysis samples (historial de laboratorio para el storyline)
    # ------------------------------------------------------------------
    def _create_oil_analysis_samples(self):
        # Usa los lubrication_points creados en _create_lubrication_program()
        lps_by_eq = {lp.equipment.code: lp for lp in self.lubrication_points}

        samples = [
            # (eq, days_ago, hours, fe, cu, cr, al, si, pb, sn, tan, tbn, water, iso, visc40, visc100, cond, action)
            ('CHS-203', 5, 4200, 28, 6, 3, 2, 12, 1, 2, 1.8, 7.2, Decimal('0.08'), '19/17/14', Decimal('218.4'), Decimal('18.9'),
             OilAnalysisSample.Condition.ALERT,
             'Fe sobre límite (28 ppm > 25 ppm). Inspeccionar bujes contraeje y rodamientos cabeza. Repetir muestreo en 7 días.'),
            ('CHS-203', 35, 3850, 22, 4, 2, 2, 9, 1, 1, 1.4, 7.8, Decimal('0.05'), '18/16/13', Decimal('221.0'), Decimal('19.1'),
             OilAnalysisSample.Condition.WATCH,
             'Tendencia al alza de Fe. Monitorear próxima muestra.'),
            ('CHS-203', 65, 3500, 18, 3, 2, 1, 8, 0, 1, 1.2, 8.1, Decimal('0.04'), '18/15/12', Decimal('222.5'), Decimal('19.3'),
             OilAnalysisSample.Condition.NORMAL,
             'Muestra dentro de parámetros.'),
            ('CHP-001', 10, 8450, 15, 3, 1, 1, 7, 0, 1, 1.0, 8.4, Decimal('0.03'), '17/15/12', Decimal('220.8'), Decimal('19.0'),
             OilAnalysisSample.Condition.NORMAL,
             'Aceite dentro de especificación. Próximo muestreo en 30 días.'),
            ('CHS-201', 12, 4100, 14, 2, 1, 1, 6, 0, 1, 1.1, 8.2, Decimal('0.04'), '18/16/13', Decimal('219.5'), Decimal('18.8'),
             OilAnalysisSample.Condition.NORMAL,
             'Sin observaciones. Continuar monitoreo mensual.'),
            ('CHS-202', 8, 4350, 19, 4, 2, 1, 8, 1, 1, 1.3, 7.9, Decimal('0.05'), '18/16/13', Decimal('220.1'), Decimal('18.9'),
             OilAnalysisSample.Condition.WATCH,
             'Metales de desgaste en leve aumento. Correlacionar con aumento de vibraciones.'),
        ]
        count = 0
        for idx, (eq, days_ago, hours, fe, cu, cr, al, si, pb, sn, tan, tbn, water, iso, v40, v100, cond, action) in enumerate(samples, start=1):
            lp = lps_by_eq.get(eq)
            if lp is None:
                continue
            sampled_at = self.now - timedelta(days=days_ago)
            sample_number = f'OIL-2026-{idx:04d}'
            OilAnalysisSample.objects.get_or_create(
                sample_number=sample_number,
                defaults=dict(
                    lubrication_point=lp,
                    sampled_by=self.users['pedro.munoz'],
                    sampled_at=sampled_at,
                    sent_to_lab='Laboratorio Análisis Demo',
                    sent_at=sampled_at + timedelta(days=1),
                    oil_hours=hours // 4,
                    equipment_hours=hours,
                    status=OilAnalysisSample.Status.ANALYZED,
                    results_received_at=sampled_at + timedelta(days=4),
                    viscosity_40=v40,
                    viscosity_100=v100,
                    tan_value=Decimal(str(tan)),
                    tbn_value=Decimal(str(tbn)),
                    water_content_pct=water,
                    iso_cleanliness=iso,
                    fe_ppm=fe, cu_ppm=cu, cr_ppm=cr, al_ppm=al, si_ppm=si, pb_ppm=pb, sn_ppm=sn,
                    ferrography_notes='Partículas ferrosas de desgaste por fatiga, tamaño 5-20 µm.' if fe > 20 else 'Sin partículas significativas.',
                    overall_condition=cond,
                    recommended_action=action,
                ),
            )
            count += 1
        self.stdout.write(f'  Oil analysis samples: {count}')

    # ------------------------------------------------------------------
    # Link spare parts to equipment via the compatible_equipment M2M
    # ------------------------------------------------------------------
    def _link_spares_to_equipment(self):
        # Mapeo realista SKU → prefijos de equipos compatibles
        sku_to_prefixes = {
            'MAN-MP1000':  ['CHS', 'CHT'],            # Manto MP1000: secundarios y terciarios
            'CON-MP1000':  ['CHS', 'CHT'],            # Cóncavos MP1000
            'BUJ-EXC-MP':  ['CHP', 'CHS', 'CHT'],    # Bujes excéntricos (todos los chancadores)
            'BUJ-CUB-MP':  ['CHP', 'CHS', 'CHT'],
            'PLT-DSG-MP':  ['CHS', 'CHT'],
            'SLL-LAB-MP':  ['CHS', 'CHT'],
            'CRR-CTJ-MP':  ['CHS', 'CHT'],
            'FLT-LUB-10':  ['CHP', 'CHS', 'CHT'],
            'FLT-HID-25':  ['CHP', 'CHS', 'CHT'],
            'KIT-SLL-HID': ['CHP', 'CHS', 'CHT'],
            'SPI-LIN-PRI': ['CHP'],                  # Solo primario
            'BMB-LUB-MP':  ['CHP', 'CHS', 'CHT'],
            'SOL-VLV-TR':  ['CHP', 'CHS', 'CHT'],
            'KIT-ROD-MOT': ['CHP', 'CHS', 'CHT', 'HRV', 'CIN'],
            'CONT-MOT':    ['CHP', 'CHS', 'CHT'],
            'TER-RTD':     ['CHP', 'CHS', 'CHT'],
            'MAN-DIF':     ['CHP', 'CHS', 'CHT'],
            'PER-CON-M':   ['CHS', 'CHT'],
        }
        links = 0
        for sku, prefixes in sku_to_prefixes.items():
            sp = self.spare_parts.get(sku)
            if sp is None:
                continue
            for eq_code, eq in self.equipment.items():
                if any(eq_code.startswith(p) for p in prefixes):
                    sp.compatible_equipment.add(eq)
                    links += 1
        self.stdout.write(f'  Spare part <-> equipment links: {links}')

    # ------------------------------------------------------------------
    # Link stock movements to closed work orders for traceability
    # ------------------------------------------------------------------
    def _link_stock_movements_to_work_orders(self):
        closed_wos = list(
            WorkOrder.objects.filter(
                company=self.company,
                status=WorkOrder.Status.CLOSED,
            )
        )
        if not closed_wos:
            return
        movements = list(
            StockMovement.objects.filter(
                reference__startswith='AUTO-SEED-',
                movement_type=StockMovement.MovementType.OUT_WORK_ORDER,
                work_order__isnull=True,
            )
        )
        linked = 0
        for mv in movements:
            wo = random.choice(closed_wos)
            mv.work_order = wo
            mv.reference = wo.number
            mv.save(update_fields=['work_order', 'reference'])
            linked += 1
        self.stdout.write(f'  Stock movements linked to WOs: {linked}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — oil analysis thresholds for the main gearbox oil.
    # ------------------------------------------------------------------
    def _create_oil_thresholds(self):
        lubricant = self.lubricants.get('Aceite mineral parafínico ISO VG 220')
        if lubricant is None:
            return
        threshold_specs = [
            # (parameter, warning_min, warning_max, critical_min, critical_max, unit)
            (OilAnalysisThreshold.Parameter.TAN,
             None, Decimal('2.0'), None, Decimal('2.5'), 'mg KOH/g'),
            (OilAnalysisThreshold.Parameter.VISCOSITY_40,
             Decimal('198.00'), Decimal('242.00'),
             Decimal('187.00'), Decimal('253.00'), 'cSt'),
            (OilAnalysisThreshold.Parameter.WATER,
             None, Decimal('0.10'), None, Decimal('0.30'), '%'),
        ]
        for parameter, wmin, wmax, cmin, cmax, unit in threshold_specs:
            OilAnalysisThreshold.objects.update_or_create(
                lubricant=lubricant,
                parameter=parameter,
                defaults=dict(
                    warning_min=wmin,
                    warning_max=wmax,
                    critical_min=cmin,
                    critical_max=cmax,
                    unit=unit,
                ),
            )
        self.stdout.write(f'  Oil analysis thresholds: {len(threshold_specs)}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — one RANGE measurement point to exercise UI/evaluator.
    # ------------------------------------------------------------------
    def _create_range_measurement_point(self):
        eq = self.equipment.get('CHP-001')
        if eq is None:
            return
        technique = self.techniques.get('TERM')
        if technique is None:
            return
        MeasurementPoint.objects.update_or_create(
            code='PR-CHP-001-RED',
            defaults=dict(
                equipment=eq,
                technique=technique,
                name='Temperatura aceite reductor principal (RANGE)',
                location_description='Cárter del reductor principal, termopar superior',
                parameter='Temperatura',
                unit='°C',
                # RANGE uses *_low and *_high; scalar warning_value / critical_value stay null.
                normal_min=Decimal('40'),
                normal_max=Decimal('60'),
                warning_low=Decimal('30'),
                warning_high=Decimal('70'),
                critical_low=Decimal('20'),
                critical_high=Decimal('80'),
                warning_value=None,
                critical_value=None,
                alarm_type=MeasurementPoint.AlarmType.RANGE,
                measurement_frequency_days=30,
            ),
        )
        self.stdout.write('  RANGE measurement point: 1 (CHP-001 reductor oil temperature)')

    # ------------------------------------------------------------------
    # Etapa D upgrade — extra SCADA alarms including HIGH_HIGH coverage.
    # ------------------------------------------------------------------
    def _create_extra_scada_alarms(self):
        # Called from _create_equipment_documents below to keep section count
        # in logs tidy; the two kinds of config are added only for critical
        # crushers (A_CRITICAL). This guarantees at least one HIGH_HIGH config.
        critical_codes = ['CHP-001', 'CHS-201', 'CHS-202', 'CHS-203']
        specs = [
            # (parameter, description, alarm, trip, alarm_type)
            ('vibracion_casing', 'Vibración carcasa (envolvente)',
             Decimal('15'), Decimal('25'), ScadaAlarmConfig.AlarmType.HIGH),
            ('temp_rodamiento_motor', 'Temperatura rodamiento motor principal',
             Decimal('85'), Decimal('95'), ScadaAlarmConfig.AlarmType.HIGH_HIGH),
        ]
        created = 0
        for code in critical_codes:
            eq = self.equipment.get(code)
            if eq is None:
                continue
            for parameter, desc, alarm, trip, atype in specs:
                tag = self.scada_tags.get((code, parameter))
                if tag is None:
                    continue
                _, was_new = ScadaAlarmConfig.objects.update_or_create(
                    equipment=eq,
                    parameter=parameter,
                    defaults=dict(
                        description=desc,
                        alarm_value=alarm,
                        trip_value=trip,
                        alarm_type=atype,
                        scada_tag=tag,
                        unit_of_measure=tag.unit_of_measure,
                    ),
                )
                if was_new:
                    created += 1
        self.stdout.write(f'  Extra SCADA alarms (incl. HIGH_HIGH): {created}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — equipment documents for critical assets (PDF stubs).
    # ------------------------------------------------------------------
    def _create_equipment_documents(self):
        # Also seed the HIGH_HIGH alarms here — same "critical asset" loop.
        self._create_extra_scada_alarms()

        from django.core.files.base import ContentFile

        def _pdf_stub(title: str, body: str) -> bytes:
            """Generate a minimal valid PDF using reportlab. Avoids binary assets
            in the repo and keeps the seed fully self-contained."""
            from io import BytesIO
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            buf = BytesIO()
            c = canvas.Canvas(buf, pagesize=A4)
            c.setTitle(title)
            c.setFont('Helvetica-Bold', 14)
            c.drawString(72, 770, title)
            c.setFont('Helvetica', 10)
            text = c.beginText(72, 740)
            for line in body.splitlines():
                text.textLine(line)
            c.drawText(text)
            c.setFont('Helvetica-Oblique', 8)
            c.drawString(72, 60, 'Documento ficticio generado por seed_chancado_demo (Etapa D).')
            c.save()
            return buf.getvalue()

        doc_specs = [
            ('CHP-001', 'Manual OEM Metso Superior MKIII 60-89',
             'Manual fragmento: mantenimiento diario y pautas de inspección del chancador giratorio primario.'),
            ('CHS-201', 'Manual OEM Metso Nordberg MP1000',
             'Manual fragmento: cambio de revestimientos manto/cóncavos MP1000.'),
            ('CHS-202', 'Manual OEM Metso Nordberg MP1000',
             'Manual fragmento: inspección de holguras y excéntrica MP1000.'),
            ('CHS-203', 'Manual OEM Metso Nordberg MP1000',
             'Manual fragmento: procedimiento de alineación láser contraeje-motor.'),
        ]
        created = 0
        uploader = self.users.get('patricia.vega')
        for code, title, body in doc_specs:
            eq = self.equipment.get(code)
            if eq is None:
                continue
            # Idempotency: drop existing same-title doc(s) so the file on disk
            # is refreshed and we don't accumulate stub files across re-runs.
            EquipmentDocument.objects.filter(equipment=eq, title=title).delete()
            pdf_bytes = _pdf_stub(title, body)
            doc = EquipmentDocument(
                equipment=eq,
                title=title,
                document_type=EquipmentDocument.DocumentType.MANUAL,
                uploaded_by=uploader,
            )
            doc.file.save(
                f'{code}-manual.pdf',
                ContentFile(pdf_bytes),
                save=True,
            )
            created += 1
        self.stdout.write(f'  Equipment documents (PDF stubs): {created}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — historical predictive route executions (3 COMPLETED).
    # ------------------------------------------------------------------
    def _create_predictive_executions(self):
        route_specs = [
            ('RUTA-PDM-VIB-MENS', 'roberto.salinas', 30),
            ('RUTA-PDM-TRM-MENS', 'carlos.lagos', 60),
            ('RUTA-PDM-OIL-MENS', 'pedro.munoz', 90),
        ]
        created = 0
        for route_code, executor, days_back in route_specs:
            route = PredictiveRoute.objects.filter(code=route_code).first()
            if route is None:
                continue
            points_total = route.route_points.count()
            started = self.now - timedelta(days=days_back, hours=2)
            completed = started + timedelta(hours=2, minutes=30)
            # Idempotency: one execution per (route, started_at) day.
            existing = PredictiveRouteExecution.objects.filter(
                route=route,
                started_at__date=started.date(),
            ).first()
            if existing:
                continue
            execution = PredictiveRouteExecution.objects.create(
                route=route,
                executed_by=self.users.get(executor),
                started_at=started,
                completed_at=completed,
                status=PredictiveRouteExecution.Status.COMPLETED,
                points_measured=points_total,
                points_total=points_total,
                observations=(
                    f'Ejecución histórica automática (seed). Ruta {route.name} completada '
                    f'sin observaciones mayores. Datos usados para demo de histórico predictivo.'
                ),
            )
            # Link existing PredictiveReading rows of the route's points that
            # fall near the execution window to this execution (so the UI
            # shows readings tied to the run).
            window_start = started - timedelta(days=1)
            window_end = completed + timedelta(days=1)
            PredictiveReading.objects.filter(
                point__in=route.route_points.values_list('point_id', flat=True),
                reading_date__gte=window_start,
                reading_date__lte=window_end,
                route_execution__isnull=True,
            ).update(route_execution=execution)
            created += 1
        self.stdout.write(f'  Predictive route executions (historical): {created}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — sample SCADA readings so the SCADA tab is not empty.
    # ------------------------------------------------------------------
    def _create_scada_readings(self):
        # Use two storyline-aligned equipments: CHS-202 (vibration trending up)
        # and CHT-303 (oil temperature intermittent). The parameter names must
        # match existing ScadaAlarmConfig.parameter values for the evaluator
        # to fire.
        target_specs = [
            # (equipment_code, tag_name, unit, normal_range, warn_value, crit_value)
            ('CHS-202', 'vibracion_rms', 'mm/s', (2.5, 4.0), 5.5, 8.0),
            ('CHT-303', 'temp_aceite_lub_salida', '°C', (50, 60), 68, 78),
        ]
        total = 0
        for code, tag, unit, normal_range, warn_val, crit_val in target_specs:
            eq = self.equipment.get(code)
            if eq is None:
                continue
            # Idempotency: drop previous seed-generated readings for this pair.
            ScadaReading.objects.filter(
                equipment=eq, tag_name=tag, source='SEED',
            ).delete()
            # 10 NORMAL (last hour), 5 WARNING, 5 CRITICAL (earlier in day)
            for i in range(10):
                ts = self.now - timedelta(minutes=5 * i)
                value = Decimal(str(round(random.uniform(*normal_range), 2)))
                reading = ScadaReading.objects.create(
                    equipment=eq, tag_name=tag, value=value,
                    unit=unit, timestamp=ts, source='SEED',
                )
                evaluate_scada_reading(reading)
                total += 1
            for i in range(5):
                ts = self.now - timedelta(hours=1, minutes=5 * i)
                value = Decimal(str(round(warn_val + random.uniform(-0.2, 0.5), 2)))
                reading = ScadaReading.objects.create(
                    equipment=eq, tag_name=tag, value=value,
                    unit=unit, timestamp=ts, source='SEED',
                )
                evaluate_scada_reading(reading)
                total += 1
            for i in range(5):
                ts = self.now - timedelta(hours=2, minutes=5 * i)
                value = Decimal(str(round(crit_val + random.uniform(-0.2, 0.5), 2)))
                reading = ScadaReading.objects.create(
                    equipment=eq, tag_name=tag, value=value,
                    unit=unit, timestamp=ts, source='SEED',
                )
                evaluate_scada_reading(reading)
                total += 1
        self.stdout.write(f'  SCADA readings (seed sample): {total}')

    # ------------------------------------------------------------------
    # Etapa D upgrade — closed corrective WOs with failure codes to feed
    # the failure-mode Pareto (Etapa B). 15 guaranteed, all CM_PLANNED,
    # classified with the full ISO 14224 taxonomy cycled through.
    # ------------------------------------------------------------------
    def _create_corrective_closed_work_orders(self):
        crusher_codes = [c for c in self.equipment if c.startswith(('CHP', 'CHS', 'CHT'))]
        fm_codes = sorted(self.failure_codes.keys())
        cc_codes = sorted(self.cause_codes.keys())
        rm_codes = sorted(self.remedy_codes.keys())
        technicians = ['juan.perez', 'maria.soto', 'pedro.munoz', 'carlos.lagos', 'roberto.salinas']
        base_number = WorkOrder.objects.filter(
            company=self.company,
            number__startswith='WO-2026-C',
        ).count()

        created = 0
        for i in range(15):
            offset_days = random.randint(2, 55)
            actual = round(random.uniform(1.0, 6.0), 2)
            downtime = round(actual * random.uniform(0.7, 1.1), 2)
            fc = fm_codes[i % len(fm_codes)]
            cc = cc_codes[i % len(cc_codes)]
            rc = rm_codes[i % len(rm_codes)]
            number = f'WO-2026-C{base_number + i + 1:04d}'
            if WorkOrder.objects.filter(number=number).exists():
                continue
            eq_code = crusher_codes[i % len(crusher_codes)]
            self._make_wo(
                number=number,
                equipment_code=eq_code,
                plan_code=None,
                title=f'Correctiva cerrada {eq_code} — {fc}',
                description=(
                    f'OT correctiva planeada sobre {eq_code}. '
                    f'Clasificada según ISO 14224: {fc} / {cc} / {rc}. '
                    'Cerrada con diagnóstico y acción ejecutada.'
                ),
                priority=WorkOrder.Priority.HIGH,
                mtype=MaintenanceType.CM_PLANNED,
                status=WorkOrder.Status.CLOSED,
                assignee_username=technicians[i % len(technicians)],
                window_start=self.now - timedelta(days=offset_days + 1),
                window_end=self.now - timedelta(days=offset_days),
                started_at=self.now - timedelta(days=offset_days, hours=3),
                completed_at=self.now - timedelta(days=offset_days),
                closed_at=self.now - timedelta(days=max(offset_days - 1, 0)),
                closed_by_username='ana.riquelme',
                actual_hours=Decimal(str(actual)),
                downtime_hours=Decimal(str(downtime)),
                estimated_hours=Decimal(str(round(actual * random.uniform(0.8, 1.2), 2))),
                failure_code=fc,
                cause_code=cc,
                remedy_code=rc,
            )
            created += 1
        self.stdout.write(f'  Corrective CLOSED work orders (for Pareto): {created}')

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------
    def _create_alerts(self):
        alert_specs = [
            ('CHS-202', 'PREDICTIVE', 'WARNING', 'Vibración en aumento últimos 15 días',
             'CHS-202: velocidad RMS subió de 3.8 a 4.7 mm/s en 15 días, dentro de zona de alarma ISO 10816-3 (>4.5 mm/s).'),
            ('CHT-303', 'PREDICTIVE', 'ALERT', 'Temperatura aceite intermitente >65°C',
             'CHT-303: 4 eventos de temperatura aceite >65°C en últimos 7 días. Verificar enfriador y caudal de bomba.'),
            ('CHP-001', 'WORK_ORDER', 'INFO', 'Próximo a horas para overhaul',
             'CHP-001: 8500 h de operación. Overhaul programado a las 10000 h. Planificar parada mayor.'),
            ('CHS-201', 'OIL_ANALYSIS', 'WARNING', 'dP filtro de aceite elevado',
             'CHS-201: dP del filtro aceite lubricación 1.8 bar (límite 2.0). Programar cambio.'),
            ('CHS-203', 'OIL_ANALYSIS', 'ALERT', 'Análisis aceite: Fe 28 ppm',
             'CHS-203: análisis de aceite reporta Fe 28 ppm (límite 25). Inspeccionar bujes y rodamientos.'),
        ]
        for eq_code, category, severity, title, message in alert_specs:
            eq = self.equipment[eq_code]
            Alert.objects.get_or_create(
                company=self.company,
                source_type='SEED',
                source_id=eq.id,
                title=title,
                defaults=dict(
                    category=category,
                    severity=severity,
                    message=message,
                    equipment=eq,
                ),
            )
        self.stdout.write(f'  Alerts: {len(alert_specs)}')
