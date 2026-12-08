"""
Management command que siembra un demo realista de empresa sanitaria
chilena para Sentinel CMMS (Etapa SAN — perfil WATER_UTILITY).

El dataset replica la estructura operacional de **Aguas del Valle Demo S.A.**
(AUS) — sanitaria regional de Los Lagos, ~24.000 clientes, 4 localidades
principales (Puerto Montt, Puerto Varas, Castro, Frutillar).

Es un nombre de fantasía con sabor al sur de Chile, no debe confundirse
con sanitarias reales.

Sigue las decisiones de diseño documentadas en
`docs/INSTRUCCIONES-PERFIL-SANITARIA.md`:
- Lubricación NO se siembra como módulo formal (lubricantes van como
  SparePart consumible). El módulo `lubrication` queda oculto en el
  sidebar via industryProfiles.ts.
- PlannedShutdown NO se siembra. Las "paradas cortas" (15-60 min) se
  modelan como WorkOrder correctivas EMERGENCY.
- Equipment.code prefijado por sigla de localidad (`PMT`, `PVR`, `CST`,
  `FRU`) para evitar colisiones cross-tenant en seeds previos.

Uso:
    python manage.py seed_sanitaria_demo
    python manage.py seed_sanitaria_demo --reset
    python manage.py seed_sanitaria_demo --code AUS --reset

Login post-seed (password DemoLocal2026!):
    superintendente.aus     - Superintendent
    supervisor.pmt.aus      - Supervisor Puerto Montt
    tecnico.pmt.aus         - Technician Puerto Montt
"""
from __future__ import annotations

import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import CrewAssignment, Shift, User
from assets.models import Equipment, SystemCategory
from core.models import Alert, Area, Company, Division
from inventory.models import SparePart, StockLevel, Warehouse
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
)
from maintenance.services import create_or_replace_procedure_snapshot
from predictive.models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRoutePoint,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaReading,
    ScadaSourceSystem,
    ScadaTag,
)


from core.demo import DEMO_PASSWORD  # noqa: E402  (env DEMO_PASSWORD)
DEFAULT_COMPANY_CODE = 'AUS'

# Localidades atendidas (4 principales de AUS con códigos cortos).
LOCATIONS = [
    ('PMT', 'Puerto Montt',  'Capital regional Los Lagos, matriz'),
    ('PVR', 'Puerto Varas',  'Lago Llanquihue, turismo + servicio urbano'),
    ('CST', 'Castro',        'Chiloé, lead time alto, demanda estacional'),
    ('FRU', 'Frutillar',     'Lago Llanquihue, planta menor'),
]


class Command(BaseCommand):
    help = 'Seed demo de empresa sanitaria chilena (Aguas del Valle Demo, perfil WATER_UTILITY).'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true',
                            help='Borra company antes de seed.')
        parser.add_argument('--code', default=DEFAULT_COMPANY_CODE,
                            help='Code de la company (default: AUS).')
        parser.add_argument('--name', default='Aguas del Valle Demo S.A.',
                            help='Nombre de la company.')

    @transaction.atomic
    def handle(self, *args, **options):
        self.now = timezone.now()
        self.company_code = options['code']
        self.company_name = options['name']
        random.seed(2026)  # determinístico

        # Silenciar audit signals durante el seed (mismo patrón que seed_chancado_demo).
        from core import audit as _audit
        _saved_write = _audit._write_entry
        _audit._write_entry = lambda *a, **kw: None
        try:
            if options['reset']:
                self._reset()
            self._seed()
        finally:
            _audit._write_entry = _saved_write

    def _reset(self):
        self.stdout.write(self.style.WARNING(f'Resetting tenant {self.company_code}...'))
        company = Company.objects.filter(code=self.company_code).first()
        if company is None:
            return
        company.delete()  # cascade

    def _seed(self):
        self._create_company()
        self._create_divisions_and_areas()
        self._create_system_categories()
        self._create_users()
        self._create_shifts_and_crews()
        self._create_equipment()
        self._create_equipment_meters()
        self._create_predictive_techniques()
        self._create_failure_taxonomy()
        self._create_scada_systems()
        self._create_measurement_points()
        self._create_predictive_readings_and_routes()
        self._create_scada_tags_and_alarms()
        self._create_warehouses_and_inventory()
        self._create_maintenance_plans()
        self._create_work_orders()
        self._create_checklist_responses()
        self._create_scada_readings()
        self._create_alerts()
        self.stdout.write(self.style.SUCCESS(
            f'OK: tenant {self.company_code} ({self.company_name}) sembrado.'
        ))

    # ------------------------------------------------------------------
    # Company / divisions / areas
    # ------------------------------------------------------------------
    def _create_company(self):
        self.company, _ = Company.objects.get_or_create(
            code=self.company_code,
            defaults=dict(
                name=self.company_name,
                industry=Company.Industry.WATER_SANITATION,
                industry_profile=Company.IndustryProfile.WATER_UTILITY,
                timezone='America/Santiago',
                language='es',
            ),
        )
        # Forzar profile en caso de re-run sin reset.
        if self.company.industry_profile != Company.IndustryProfile.WATER_UTILITY:
            self.company.industry = Company.Industry.WATER_SANITATION
            self.company.industry_profile = Company.IndustryProfile.WATER_UTILITY
            self.company.save(update_fields=['industry', 'industry_profile'])
        self.stdout.write(f'  Company: {self.company}')

    def _create_divisions_and_areas(self):
        self.divisions = {}  # loc_code -> Division
        self.areas = {}      # (loc_code, area_kind) -> Area
        for loc_code, loc_name, loc_desc in LOCATIONS:
            div, _ = Division.objects.get_or_create(
                company=self.company,
                code=loc_code,
                defaults=dict(name=loc_name, location_description=loc_desc),
            )
            self.divisions[loc_code] = div
            for area_code, area_name in [
                ('PTAP', f'PTAP {loc_name}'),
                ('PTAR', f'PTAR {loc_name}'),
                ('RED',  f'Redes {loc_name}'),
            ]:
                area, _ = Area.objects.get_or_create(
                    division=div,
                    code=area_code,
                    defaults=dict(name=area_name),
                )
                self.areas[(loc_code, area_code)] = area
        self.stdout.write(f'  Divisions: {len(self.divisions)} · Areas: {len(self.areas)}')

    def _create_system_categories(self):
        self.cats = {}
        cat_specs = [
            ('PUMP',   'Bombas centrífugas y dosificadoras'),
            ('BLOWER', 'Sopladores rotativos / turbo'),
            ('FILTER', 'Filtros rápidos arena/antracita'),
            ('DOSING', 'Dosificadores químicos'),
            ('REACTOR', 'Reactores biológicos / decantadores'),
            ('TANK',   'Estanques / captaciones'),
            ('INSTR',  'Instrumentación de campo'),
            ('NETW',   'Activos de red de distribución'),
            ('UV',     'Desinfección UV'),
            ('SLUDGE', 'Tratamiento de lodos'),
        ]
        for code, name in cat_specs:
            obj, _ = SystemCategory.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(name=name),
            )
            self.cats[code] = obj

    # ------------------------------------------------------------------
    # Users / shifts / crews
    # ------------------------------------------------------------------
    def _create_users(self):
        self.users = {}

        # 1 superintendente AUS
        self._mk_user('superintendente.aus', 'Daniel', 'Mansilla',
                      User.Role.SUPERINTENDENT, division=None, code='AUS-EMP-0001')

        # 2 planificadores centralizados (Puerto Montt)
        self._mk_user('planner1.aus', 'María José', 'Vidal',
                      User.Role.PLANNER, division='PMT', code='AUS-EMP-0002')
        self._mk_user('planner2.aus', 'Rodrigo', 'Sandoval',
                      User.Role.PLANNER, division='PMT', code='AUS-EMP-0003')

        # 4 supervisores (uno por localidad)
        for i, (loc_code, loc_name, _) in enumerate(LOCATIONS):
            slug = loc_code.lower()
            self._mk_user(
                f'supervisor.{slug}.aus',
                ['Patricio', 'Sergio', 'Andrés', 'Cristián'][i],
                ['Levin', 'Oyarzún', 'Mansilla', 'Aguilar'][i],
                User.Role.SUPERVISOR,
                division=loc_code,
                code=f'AUS-EMP-00{10 + i}',
            )

        # 8 técnicos (2 por localidad)
        tech_first = ['Juan', 'Pedro', 'Luis', 'Marco', 'Daniel', 'Esteban', 'Ricardo', 'Felipe']
        tech_last = ['Caro', 'Águila', 'Soto', 'Vargas', 'Llanos', 'Moreno', 'Gallardo', 'Ojeda']
        idx = 0
        for loc_code, _, _ in LOCATIONS:
            slug = loc_code.lower()
            for n in (1, 2):
                self._mk_user(
                    f'tecnico{n}.{slug}.aus',
                    tech_first[idx], tech_last[idx],
                    User.Role.TECHNICIAN,
                    division=loc_code,
                    code=f'AUS-EMP-01{idx:02d}',
                )
                idx += 1

        # 1 viewer
        self._mk_user('viewer.aus', 'Constanza', 'Pérez',
                      User.Role.VIEWER, division='PMT', code='AUS-EMP-0099')

        self.stdout.write(f'  Users: {len(self.users)}')

    def _mk_user(self, username, first, last, role, division, code):
        user, created = User.objects.get_or_create(
            username=username,
            defaults=dict(
                first_name=first,
                last_name=last,
                email=f'{username}@sentinel.example.com',
                company=self.company,
                division=self.divisions.get(division),
                role=role,
                employee_code=code,
                preferred_language='es',
            ),
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        # Ensure existing user from a prior reset has the right company/role.
        elif user.company_id != self.company.id:
            user.company = self.company
            user.division = self.divisions.get(division)
            user.role = role
            user.set_password(DEMO_PASSWORD)
            user.save()
        self.users[username] = user

    def _create_shifts_and_crews(self):
        # Patrón típico Los Lagos: Turno A 7×7 (geografía + clima).
        self.shifts = {}
        for loc_code, loc_name, _ in LOCATIONS:
            div = self.divisions[loc_code]
            shift, _ = Shift.objects.get_or_create(
                division=div,
                name=f'Turno A {loc_name}',
                defaults=dict(
                    start_time='07:00:00',
                    end_time='19:00:00',
                    days_on=7,
                    days_off=7,
                ),
            )
            self.shifts[loc_code] = shift

        # Crews: por localidad, supervisor con sus 2 técnicos.
        for loc_code, _, _ in LOCATIONS:
            slug = loc_code.lower()
            supervisor = self.users[f'supervisor.{slug}.aus']
            shift = self.shifts[loc_code]
            for n in (1, 2):
                tech = self.users[f'tecnico{n}.{slug}.aus']
                CrewAssignment.objects.get_or_create(
                    user=tech,
                    shift=shift,
                    defaults=dict(
                        supervisor=supervisor,
                        start_date=self.now.date(),
                    ),
                )

    # ------------------------------------------------------------------
    # Equipment (template × 4 localidades)
    # ------------------------------------------------------------------
    # Distribución de criticidad (~30% A · ~45% B · ~25% C):
    # - A_CRITICAL: falla compromete NCh 409 / DS 90 / continuidad inmediata,
    #   sin redundancia útil (captación, principales bombas, dosificador Cl,
    #   reactor biológico, UV, estanque tratada).
    # - B_IMPORTANT: importantes con redundancia o impacto de mediano plazo
    #   (stand-bys, filtros en banco, sopladores, decantadores secundarios,
    #   deshidratación, descarga emisario, reja gruesa+fina).
    # - C_GENERAL: auxiliares y activos de red (mezcladores, floculadores,
    #   decantadores PTAP, desarenadores, sopladores stand-by, lodos
    #   primarios, EBP/VRP/ESM red).
    PTAP_TEMPLATE = [
        # (suffix_code, name_template, system_cat, brand, model, criticality)
        ('CAP-001',   'Captación / Bocatoma',                    'TANK',   None,         None,                'A_CRITICAL'),
        ('BMB-101',   'Bomba captación principal',               'PUMP',   'KSB',        'Etanorm 80-200',    'A_CRITICAL'),
        ('BMB-102',   'Bomba captación stand-by',                'PUMP',   'KSB',        'Etanorm 80-200',    'B_IMPORTANT'),
        ('MEZ-201',   'Mezclador rápido coagulación',            'REACTOR', None,        None,                'C_GENERAL'),
        ('FLO-301',   'Floculador hidráulico',                   'REACTOR', None,        None,                'C_GENERAL'),
        ('DEC-401',   'Decantador laminar',                      'REACTOR', None,        None,                'C_GENERAL'),
        ('FIL-501',   'Filtro rápido arena/antracita 1',         'FILTER', None,         None,                'B_IMPORTANT'),
        ('FIL-502',   'Filtro rápido arena/antracita 2',         'FILTER', None,         None,                'B_IMPORTANT'),
        ('DOS-601',   'Dosificador cloro / hipoclorito',         'DOSING', 'Watson-Marlow', '530S',           'A_CRITICAL'),
        ('DOS-602',   'Dosificador flúor',                       'DOSING', 'Prominent',  'Beta b',            'A_CRITICAL'),
        ('DOS-603',   'Dosificador cal / soda cáustica',         'DOSING', None,         None,                'B_IMPORTANT'),
        ('RES-701',   'Estanque agua tratada',                   'TANK',   None,         None,                'A_CRITICAL'),
        ('BMB-801',   'Bomba distribución 1',                    'PUMP',   'Grundfos',   'NB 100-250',        'B_IMPORTANT'),
        ('BMB-802',   'Bomba distribución 2',                    'PUMP',   'Grundfos',   'NB 100-250',        'B_IMPORTANT'),
    ]
    PTAR_TEMPLATE = [
        ('REJ-001',   'Reja gruesa + fina automática',           'INSTR',  'Huber',      'RakeMax',           'B_IMPORTANT'),
        ('DES-101',   'Desarenador aireado',                     'TANK',   None,         None,                'C_GENERAL'),
        ('BMB-201',   'Bomba elevación influente 1',             'PUMP',   'Flygt',      'N-3171',            'A_CRITICAL'),
        ('BMB-202',   'Bomba elevación influente 2',             'PUMP',   'Flygt',      'N-3171',            'B_IMPORTANT'),
        ('BIO-301',   'Reactor biológico lodos activados',       'REACTOR', None,        None,                'A_CRITICAL'),
        ('SOP-401',   'Soplador rotativo principal',             'BLOWER', 'Aerzen',     'GM 25S',            'B_IMPORTANT'),
        ('SOP-402',   'Soplador rotativo stand-by',              'BLOWER', 'Aerzen',     'GM 25S',            'C_GENERAL'),
        ('DEC-501',   'Decantador secundario',                   'REACTOR', None,        None,                'B_IMPORTANT'),
        ('DES-601',   'Desinfección UV',                         'UV',     'Trojan',     'UV3000 Plus',       'A_CRITICAL'),
        ('DEH-701',   'Deshidratación lodos',                    'SLUDGE', 'Alfa Laval', 'ALDEC G2',          'B_IMPORTANT'),
        # Renombrado de BMB-801 a BLP-701 para evitar choque con PTAP.BMB-801.
        ('BLP-701',   'Bomba lodos primarios',                   'PUMP',   'Seepex',     'BN 70-12',          'C_GENERAL'),
        ('EMI-901',   'Punto descarga emisario',                 'NETW',   None,         None,                'B_IMPORTANT'),
    ]
    NETWORK_TEMPLATE = [
        ('EBP-001',   'Estación Elevadora Presión',              'NETW',   None,         None,                'C_GENERAL'),
        ('VRP-001',   'Válvula Reductora Presión',               'NETW',   None,         None,                'C_GENERAL'),
        ('ESM-001',   'Estación monitoreo Cl/presión/caudal',    'INSTR',  None,         None,                'C_GENERAL'),
    ]

    def _create_equipment(self):
        # Importante: Equipment.code NO es unique global (es per-tenant via
        # validación en el serializer write). Pero `get_or_create(code=X)` del
        # ORM busca en TODOS los tenants. Si otro tenant tiene un equipo con
        # el mismo code, get_or_create devolverá el viejo en lugar de crear
        # uno nuevo en este tenant. Por eso scope-amos por la cadena
        # area__division__company antes de get_or_create.
        self.equipment = {}  # full_code -> Equipment
        for loc_code, loc_name, _ in LOCATIONS:
            for area_code, template in [
                ('PTAP', self.PTAP_TEMPLATE),
                ('PTAR', self.PTAR_TEMPLATE),
                ('RED',  self.NETWORK_TEMPLATE),
            ]:
                area = self.areas[(loc_code, area_code)]
                for suffix_code, name, cat, brand, model, criticality in template:
                    full_code = f'{suffix_code.split("-")[0]}-{loc_code}-{suffix_code.split("-")[1]}'
                    eq = Equipment.objects.filter(
                        code=full_code,
                        area__division__company=self.company,
                    ).first()
                    if eq is None:
                        eq = Equipment.objects.create(
                            code=full_code,
                            area=area,
                            system_category=self.cats.get(cat),
                            name=f'{name} ({loc_name})',
                            brand=brand or '',
                            model=model or '',
                            manufacturer=brand or '',
                            criticality=getattr(Equipment.Criticality, criticality),
                            status=Equipment.Status.OPERATIONAL,
                            qr_code=f'QR-AUS-{full_code}',
                            year_installed=2015,
                        )
                    self.equipment[full_code] = eq
        self.stdout.write(f'  Equipment: {len(self.equipment)}')

    # ------------------------------------------------------------------
    # Equipment meters (horómetros) — alimentan el cálculo de MTBF.
    # ------------------------------------------------------------------
    # MTBF se computa como total_operating_hours / total_failures (closed CMs).
    # Sin meters el numerador es 0 y MTBF queda en 0. Sembramos meters de horas
    # solo en equipos críticos (bombas, sopladores, filtros, reactores bio)
    # con readings 800-1400h para que MTBF resulte ~1500h (target >720h ✓).
    METER_EQUIPMENT_PREFIXES = ('BMB-', 'SOP-', 'FIL-', 'BIO-')
    METER_READING_RANGE = (200, 500)

    def _create_equipment_meters(self):
        from assets.models import EquipmentMeter

        meter_count = 0
        for full_code, eq in self.equipment.items():
            if not full_code.startswith(self.METER_EQUIPMENT_PREFIXES):
                continue
            reading = random.randint(*self.METER_READING_RANGE)
            EquipmentMeter.objects.get_or_create(
                equipment=eq,
                name='Horómetro',
                defaults=dict(
                    unit='hours',
                    current_reading=Decimal(str(reading)),
                    last_reading_date=self.now - timedelta(days=1),
                ),
            )
            meter_count += 1
        self.stdout.write(f'  Equipment meters: {meter_count}')

    # ------------------------------------------------------------------
    # Predictive techniques
    # ------------------------------------------------------------------
    def _create_predictive_techniques(self):
        self.techniques = {}
        specs = [
            ('VIB',  'Análisis de Vibraciones', 'ISO 10816-3'),
            ('TERM', 'Termografía Infrarroja',  'ASTM E1934'),
            ('OIL',  'Análisis de Aceite',      'ISO 4406'),
            ('ULT',  'Ultrasonido Estructural', 'ASTM E2375'),
            ('CHEM', 'Análisis Químico',        'NCh 409 / DS 90'),
        ]
        for code, name, std in specs:
            obj, _ = PredictiveTechnique.objects.get_or_create(
                company=self.company,
                code=code,
                defaults=dict(
                    name=name,
                    standard_reference=std,
                    required_certification='ISO 18436-2 Cat II' if code == 'VIB' else '',
                ),
            )
            self.techniques[code] = obj

    # ------------------------------------------------------------------
    # Failure taxonomy (ISO 14224 adaptada a sanitaria)
    # ------------------------------------------------------------------
    def _create_failure_taxonomy(self):
        failure_specs = [
            ('FM-CAV-01', 'Cavitación bomba',                                'MECHANICAL'),
            ('FM-SEL-01', 'Fuga sello mecánico',                             'MECHANICAL'),
            ('FM-MOT-01', 'Falla motor eléctrico',                           'ELECTRICAL'),
            ('FM-VAL-01', 'Fuga válvula',                                    'MECHANICAL'),
            ('FM-BIO-01', 'Bulking lodo activado',                           'OPERATIONAL'),
            ('FM-FIL-01', 'Agotamiento medio filtrante',                     'MECHANICAL'),
            ('FM-DOS-01', 'Dosificación química fuera de rango',             'INSTRUMENTATION'),
            ('FM-COR-01', 'Corrosión interna',                               'MECHANICAL'),
            ('FM-OBS-01', 'Obstrucción tubería / impulsor',                  'MECHANICAL'),
            ('FM-INS-01', 'Falla instrumentación (sensor pH/Cl/turbidez)',   'INSTRUMENTATION'),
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
            ('CA-NPSH-01',  'NPSH insuficiente'),
            ('CA-WEAR-01',  'Desgaste normal'),
            ('CA-CHEM-01',  'Ataque químico (Cl, sulfato, ácidos)'),
            ('CA-FOUL-01',  'Ensuciamiento biológico'),
            ('CA-ELEC-01',  'Falla aislación / sobretensión'),
            ('CA-OPER-01',  'Operación fuera condiciones diseño'),
            ('CA-MAT-01',   'Calidad material inadecuada'),
            ('CA-SETUP-01', 'Mal montaje / alineación'),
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
            ('RM-OVER-01',  'Overhaul completo'),
            ('RM-SELO-01',  'Cambio sello mecánico'),
            ('RM-IMP-01',   'Cambio impulsor'),
            ('RM-CLN-01',   'Limpieza química'),
            ('RM-MED-01',   'Cambio medio filtrante'),
            ('RM-CAL-01',   'Calibración / cambio sensor'),
            ('RM-COAT-01',  'Recubrimiento epóxico'),
            ('RM-ALIGN-01', 'Alineación láser'),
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
    # SCADA
    # ------------------------------------------------------------------
    def _create_scada_systems(self):
        self.scada_sources = {}
        for loc_code, loc_name, _ in LOCATIONS:
            obj, _ = ScadaSourceSystem.objects.get_or_create(
                company=self.company,
                code=f'WW-{loc_code}',
                defaults=dict(
                    name=f'Wonderware {loc_name}',
                    vendor='Schneider Electric / Aveva',
                    protocol='OPC UA',
                    host=f'scada-{loc_code.lower()}.aus.local',
                    input_port=4840,
                    output_port=4843,
                ),
            )
            self.scada_sources[loc_code] = obj

    def _create_measurement_points(self):
        """5-7 MPs por planta — los críticos del demo. Después de crearlos
        sembramos lecturas históricas y rutas predictivas en métodos
        dedicados (_create_predictive_readings + _create_predictive_routes
        invocados desde aquí)."""
        for loc_code, loc_name, _ in LOCATIONS:
            cap_pump_code = f'BMB-{loc_code}-101'
            dist_pump_code = f'BMB-{loc_code}-801'
            sop_code = f'SOP-{loc_code}-401'
            ptap_code = f'BMB-{loc_code}-101'  # representante PTAP
            ptar_bio_code = f'BIO-{loc_code}-301'
            ptar_dec_code = f'DEC-{loc_code}-501'

            # Vibración bomba captación PTAP (UPPER, ISO 10816-3).
            self._mk_mp(
                code=f'PV-{cap_pump_code}-VIB', equipment_code=cap_pump_code,
                technique='VIB', name='Vibración bomba captación',
                location='Carcasa lado motor',
                parameter='Velocidad RMS', unit='mm/s',
                normal_max='2.8', warning='4.5', critical='7.1',
                alarm_type='UPPER',
            )
            # Vibración bomba distribución PTAP.
            self._mk_mp(
                code=f'PV-{dist_pump_code}-VIB', equipment_code=dist_pump_code,
                technique='VIB', name='Vibración bomba distribución',
                location='Carcasa lado motor',
                parameter='Velocidad RMS', unit='mm/s',
                normal_max='2.8', warning='4.5', critical='7.1',
                alarm_type='UPPER',
            )
            # Cloro residual salida planta (RANGE).
            self._mk_mp(
                code=f'PC-{ptap_code}-CL', equipment_code=ptap_code,
                technique='CHEM', name='Cloro residual salida',
                location='Toma muestra cloro libre',
                parameter='Cloro libre', unit='mg/L',
                normal_min='0.8', normal_max='1.5',
                warning_low='0.3', warning_high='2.0',
                critical_low='0.2', critical_high='2.5',
                alarm_type='RANGE',
            )
            # Turbidez salida (UPPER).
            self._mk_mp(
                code=f'PC-{ptap_code}-TURB', equipment_code=ptap_code,
                technique='CHEM', name='Turbidez salida planta',
                location='Toma muestra estanque tratada',
                parameter='Turbidez', unit='NTU',
                normal_max='0.5', warning='1.0', critical='2.0',
                alarm_type='UPPER',
            )
            # Vibración soplador PTAR.
            self._mk_mp(
                code=f'PV-{sop_code}-VIB', equipment_code=sop_code,
                technique='VIB', name='Vibración soplador',
                location='Carcasa lado motor',
                parameter='Velocidad RMS', unit='mm/s',
                normal_max='2.8', warning='4.5', critical='7.1',
                alarm_type='UPPER',
            )
            # Temperatura aceite soplador (UPPER).
            self._mk_mp(
                code=f'PT-{sop_code}-OIL', equipment_code=sop_code,
                technique='TERM', name='Temperatura aceite soplador',
                location='Carcasa carter',
                parameter='Temperatura aceite', unit='C',
                normal_max='70', warning='80', critical='95',
                alarm_type='UPPER',
            )
            # Oxígeno disuelto reactor biológico PTAR (RANGE).
            self._mk_mp(
                code=f'PO-{ptar_bio_code}-DO', equipment_code=ptar_bio_code,
                technique='CHEM', name='Oxígeno disuelto reactor',
                location='Sonda DO zona aireada',
                parameter='Oxígeno disuelto', unit='mg/L',
                normal_min='1.5', normal_max='3.0',
                warning_low='1.0', warning_high='4.0',
                critical_low='0.5', critical_high='5.0',
                alarm_type='RANGE',
            )
            # SST salida PTAR (UPPER, según DS 90).
            self._mk_mp(
                code=f'PC-{ptar_dec_code}-SST', equipment_code=ptar_dec_code,
                technique='CHEM', name='SST salida PTAR',
                location='Toma muestra DS 90',
                parameter='Sólidos Suspendidos Totales', unit='mg/L',
                normal_max='40', warning='60', critical='80',
                alarm_type='UPPER',
            )

    def _mk_mp(self, *, code, equipment_code, technique, name, location,
               parameter, unit, alarm_type,
               normal_min='0', normal_max=None,
               warning=None, critical=None,
               warning_low=None, warning_high=None,
               critical_low=None, critical_high=None):
        eq = self.equipment.get(equipment_code)
        if eq is None:
            return
        defaults = dict(
            equipment=eq,
            technique=self.techniques[technique],
            name=name,
            location_description=location,
            parameter=parameter,
            unit=unit,
            normal_min=Decimal(normal_min) if normal_min is not None else Decimal('0'),
            normal_max=Decimal(normal_max) if normal_max is not None else None,
            alarm_type=getattr(MeasurementPoint.AlarmType, alarm_type),
            measurement_frequency_days=30,
        )
        if alarm_type in ('UPPER', 'LOWER'):
            defaults['warning_value'] = Decimal(warning) if warning else None
            defaults['critical_value'] = Decimal(critical) if critical else None
        elif alarm_type == 'RANGE':
            defaults['warning_low'] = Decimal(warning_low) if warning_low else None
            defaults['warning_high'] = Decimal(warning_high) if warning_high else None
            defaults['critical_low'] = Decimal(critical_low) if critical_low else None
            defaults['critical_high'] = Decimal(critical_high) if critical_high else None
        MeasurementPoint.objects.get_or_create(code=code, defaults=defaults)

    # ------------------------------------------------------------------
    # Predictive readings + routes (invocados después de _create_measurement_points)
    # ------------------------------------------------------------------
    def _create_predictive_readings_and_routes(self):
        """Lecturas históricas (90/60/30/1 días atrás) + 2 rutas por
        localidad (vibración mensual + análisis químico semanal). El
        storyline visible en el dashboard predictivo: BMB-PMT-101 (cavitación)
        y SOP-PVR-401 (vibración soplador) con WARNING en lectura reciente."""
        # Lecturas históricas — limpiar primero para idempotencia.
        PredictiveReading.objects.filter(
            point__equipment__area__division__company=self.company,
        ).delete()

        mps = MeasurementPoint.objects.filter(
            equipment__area__division__company=self.company,
        )
        for mp in mps:
            for d in (90, 60, 30, 1):
                # Valor base segun parameter + storyline.
                value, condition = self._reading_value_for_mp(mp, d)
                PredictiveReading.objects.create(
                    point=mp,
                    value=Decimal(str(round(value, 3))),
                    reading_date=self.now - timedelta(days=d),
                    recorded_by=self.users.get(f'tecnico1.{mp.equipment.area.division.code.lower()}.aus'),
                    condition=condition,
                )

        # Rutas predictivas — 2 por localidad: VIB mensual + CHEM semanal.
        for loc_code, loc_name, _ in LOCATIONS:
            div = self.divisions[loc_code]
            slug = loc_code.lower()
            tecnico = self.users.get(f'tecnico1.{slug}.aus')

            # Ruta vibración mensual.
            vib_mps = mps.filter(
                equipment__area__division=div,
                technique=self.techniques['VIB'],
            )
            if vib_mps.exists():
                route, created = PredictiveRoute.objects.get_or_create(
                    code=f'RUTA-VIB-{loc_code}',
                    defaults=dict(
                        division=div,
                        technique=self.techniques['VIB'],
                        name=f'Ruta vibración mensual ({loc_name})',
                        frequency_days=30,
                        estimated_duration_minutes=120,
                        assigned_to=tecnico,
                    ),
                )
                if created:
                    for order, mp in enumerate(vib_mps, start=1):
                        PredictiveRoutePoint.objects.create(
                            route=route, point=mp, order=order,
                        )

            # Ruta análisis químico semanal.
            chem_mps = mps.filter(
                equipment__area__division=div,
                technique=self.techniques['CHEM'],
            )
            if chem_mps.exists():
                route, created = PredictiveRoute.objects.get_or_create(
                    code=f'RUTA-CHEM-{loc_code}',
                    defaults=dict(
                        division=div,
                        technique=self.techniques['CHEM'],
                        name=f'Ruta análisis químico semanal ({loc_name})',
                        frequency_days=7,
                        estimated_duration_minutes=90,
                        assigned_to=tecnico,
                    ),
                )
                if created:
                    for order, mp in enumerate(chem_mps, start=1):
                        PredictiveRoutePoint.objects.create(
                            route=route, point=mp, order=order,
                        )

        readings_count = PredictiveReading.objects.filter(
            point__equipment__area__division__company=self.company,
        ).count()
        routes_count = PredictiveRoute.objects.filter(
            division__company=self.company,
        ).count()
        self.stdout.write(f'  Predictive readings: {readings_count} · Routes: {routes_count}')

    def _reading_value_for_mp(self, mp, days_ago):
        """Genera un valor coherente con el tipo de MP + storyline visible."""
        param = mp.parameter.lower()
        eq_code = mp.equipment.code

        # Storyline 1: BMB-PMT-101 cavitación creciente — la lectura reciente
        # debe estar en WARNING para que aparezca en el dashboard.
        if 'BMB-PMT-101' in eq_code and 'velocidad' in param.lower() and days_ago == 1:
            return 4.7, PredictiveReading.Condition.WARNING
        if 'BMB-PMT-101' in eq_code and 'velocidad' in param.lower() and days_ago == 30:
            return 3.8, PredictiveReading.Condition.NORMAL

        # Storyline 2: SOP-PVR-401 vibración soplador subiendo.
        if 'SOP-PVR-401' in eq_code and 'velocidad' in param.lower() and days_ago == 1:
            return 4.6, PredictiveReading.Condition.WARNING
        if 'SOP-PVR-401' in eq_code and 'velocidad' in param.lower() and days_ago == 30:
            return 3.5, PredictiveReading.Condition.NORMAL

        # Por defecto: valor "normal" según parameter, con jitter.
        if 'velocidad' in param.lower() or 'vibraci' in param.lower():
            return 2.4 + random.uniform(-0.4, 0.4), PredictiveReading.Condition.NORMAL
        if 'temperatura' in param.lower():
            return 65.0 + random.uniform(-3.0, 3.0), PredictiveReading.Condition.NORMAL
        if 'cloro' in param.lower():
            return 1.2 + random.uniform(-0.2, 0.2), PredictiveReading.Condition.NORMAL
        if 'turbidez' in param.lower():
            return 0.3 + random.uniform(-0.1, 0.2), PredictiveReading.Condition.NORMAL
        if 'ph' in param.lower():
            return 7.4 + random.uniform(-0.3, 0.3), PredictiveReading.Condition.NORMAL
        if 'oxígeno' in param.lower() or 'oxigeno' in param.lower():
            return 2.3 + random.uniform(-0.4, 0.4), PredictiveReading.Condition.NORMAL
        if 'sólidos' in param.lower() or 'solidos' in param.lower() or 'sst' in param.lower():
            return 25.0 + random.uniform(-5.0, 8.0), PredictiveReading.Condition.NORMAL
        # Fallback genérico.
        return 1.0 + random.uniform(-0.2, 0.2), PredictiveReading.Condition.NORMAL

    def _create_scada_tags_and_alarms(self):
        """3 tags + alarmas por localidad — bombas captación, sopladores, dosificador."""
        self.tags = {}
        for loc_code, _, _ in LOCATIONS:
            source = self.scada_sources[loc_code]
            for suffix, eq_code_suffix, desc, unit in [
                ('VIB-BMB-101', 'BMB-101', 'Vibración bomba captación', 'mm/s'),
                ('TEMP-SOP-401', 'SOP-401', 'Temp aceite soplador',     'C'),
                ('CL-DOS-601',  'DOS-601', 'Cloro residual',            'mg/L'),
            ]:
                full_eq_code = f'{eq_code_suffix.split("-")[0]}-{loc_code}-{eq_code_suffix.split("-")[1]}'
                eq = self.equipment.get(full_eq_code)
                if eq is None:
                    continue
                tag_name = f'{loc_code}.{suffix}'
                tag, _ = ScadaTag.objects.get_or_create(
                    source_system=source,
                    tag_name=tag_name,
                    defaults=dict(
                        company=self.company,
                        equipment=eq,
                        description=desc,
                    ),
                )
                self.tags[tag_name] = tag
                # Alarma HIGH simple para los tags numéricos.
                ScadaAlarmConfig.objects.get_or_create(
                    equipment=eq,
                    parameter=tag_name,
                    defaults=dict(
                        scada_tag=tag,
                        alarm_type=ScadaAlarmConfig.AlarmType.HIGH,
                        alarm_value=Decimal('4.5') if 'VIB' in suffix else (
                            Decimal('80.0') if 'TEMP' in suffix else Decimal('2.0')
                        ),
                        trip_value=Decimal('7.1') if 'VIB' in suffix else (
                            Decimal('95.0') if 'TEMP' in suffix else Decimal('2.5')
                        ),
                    ),
                )

    # ------------------------------------------------------------------
    # Inventory
    # ------------------------------------------------------------------
    # Multiplicador de stock por bodega — refleja la realidad operacional de
    # Aguas del Valle Demo: Puerto Montt es la base regional matriz que abastece a
    # las demás. Castro y Frutillar tienen rotación baja y lead time
    # alto pero también plantas más chicas, así que stock menor.
    WAREHOUSE_STOCK_MULTIPLIER = {
        'PMT': 1.5,
        'PVR': 1.0,
        'CST': 0.7,
        'FRU': 0.7,
    }

    def _create_warehouses_and_inventory(self):
        # Una bodega por localidad (geografía Los Lagos).
        self.warehouses = {}
        for loc_code, loc_name, _ in LOCATIONS:
            wh, _ = Warehouse.objects.get_or_create(
                division=self.divisions[loc_code],
                code=f'BOD-{loc_code}',
                defaults=dict(name=f'Bodega {loc_name}'),
            )
            self.warehouses[loc_code] = wh

        # Repuestos típicos sanitaria.
        spare_specs = [
            # (sku, ext_id, name, category, uom, criticality, cost, lt, min_stock)
            ('SEL-JC-T1',     'AUS-MAT-001', 'Sello mecánico John Crane T1',          'Sellos',         'UNIT', 'A',  450, 14, 8),
            ('SEL-JC-T7',     'AUS-MAT-002', 'Sello mecánico John Crane T7',          'Sellos',         'UNIT', 'A',  650, 14, 6),
            ('IMP-SS316-100', 'AUS-MAT-003', 'Impulsor SS316 DN100',                  'Componentes',    'UNIT', 'A',  1200, 30, 4),
            ('IMP-SS316-150', 'AUS-MAT-004', 'Impulsor SS316 DN150',                  'Componentes',    'UNIT', 'A',  1800, 30, 4),
            ('UV-LAMP-3000',  'AUS-MAT-005', 'Lámpara UV TrojanUV3000 Plus',          'UV',             'UNIT', 'A',  380, 21, 12),
            ('REJ-MALLA-G',   'AUS-MAT-006', 'Malla reja gruesa SS304',               'Rejas',          'UNIT', 'B',  280, 30, 8),
            ('FIL-MEDIO-AR',  'AUS-MAT-007', 'Medio filtrante arena sílica',          'Filtros',        'KG',   'B',  3.5, 14, 2000),
            ('FIL-MEDIO-AN',  'AUS-MAT-008', 'Medio filtrante antracita',             'Filtros',        'KG',   'B',  4.2, 14, 1500),
            ('CL2-CIL-68',    'AUS-MAT-009', 'Cilindro cloro gas 68 kg',              'Químicos',       'UNIT', 'A',  180, 7,  16),
            ('NACL-12',       'AUS-MAT-010', 'Hipoclorito sodio 12% (1000 L)',        'Químicos',       'LITER', 'A', 1800, 7, 4),
            ('NAF-25',        'AUS-MAT-011', 'Flúor NaF granular saco 25 kg',         'Químicos',       'KG',   'A',  120, 14, 200),
            ('PAC-18',        'AUS-MAT-012', 'Coagulante PAC 18% (1000 L)',           'Químicos',       'LITER', 'B', 1200, 7, 4),
            ('CAL-25',        'AUS-MAT-013', 'Cal hidratada saco 25 kg',              'Químicos',       'KG',   'C',  35, 7,  500),
            ('OIL-SHC632',    'AUS-MAT-014', 'Aceite Mobil SHC 632 (bidón 20 L)',     'Lubricantes',    'LITER', 'C', 480, 14, 120),
            ('OIL-NSF-H1',    'AUS-MAT-015', 'Aceite Klüber Synth GH NSF H1 (5 L)',   'Lubricantes',    'LITER', 'C', 380, 21, 50),
            ('FIL-AIR-AERZ',  'AUS-MAT-016', 'Filtro aire soplador Aerzen GM 25S',    'Filtros',        'UNIT', 'B',  180, 21, 12),
            ('CRR-SOP',       'AUS-MAT-017', 'Correa transmisión soplador',           'Transmisión',    'UNIT', 'B',  220, 21, 8),
            ('SEN-PH-EH',     'AUS-MAT-018', 'Sensor pH Endress+Hauser Orbisint',     'Instrumentación', 'UNIT', 'B', 950, 30, 4),
            ('SEN-CL-HACH',   'AUS-MAT-019', 'Sensor Cl libre Hach CL17',             'Instrumentación', 'UNIT', 'A', 2100, 30, 4),
            ('SEN-TUR-HACH',  'AUS-MAT-020', 'Sensor turbidez Hach TU5300',           'Instrumentación', 'UNIT', 'A', 4500, 45, 2),
            ('VAL-COMP-100',  'AUS-MAT-021', 'Válvula compuerta DN100',               'Válvulas',       'UNIT', 'B',  650, 21, 6),
            ('VAL-COMP-150',  'AUS-MAT-022', 'Válvula compuerta DN150',               'Válvulas',       'UNIT', 'B',  920, 21, 4),
            ('RED-SEW',       'AUS-MAT-023', 'Caja reductora SEW Eurodrive',          'Transmisión',    'UNIT', 'B',  3200, 60, 2),
            ('EPP-GUA-AGUA',  'AUS-MAT-024', 'Guantes contacto agua tratada (par)',   'EPP',            'UNIT', 'C',  18, 7,  40),
            ('EPP-MASCARA',   'AUS-MAT-025', 'Mascara filtro químico cloro',          'EPP',            'UNIT', 'C',  85, 14, 20),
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
            # Stock diferenciado por bodega — Puerto Montt tiene 1.5x (matriz),
            # Puerto Varas 1.0x (puerto), Castro y Frutillar 0.7x
            # (plantas chicas, rotación baja, aunque lead time alto).
            for loc_code, wh in self.warehouses.items():
                mult = self.WAREHOUSE_STOCK_MULTIPLIER.get(loc_code, 1.0)
                base_stock = max(int(min_stock * 1.3 * mult), 1)
                base_min = max(int(min_stock * 0.5 * mult), 1)
                base_max = max(int(min_stock * 2 * mult), 2)
                base_reorder = max(int(min_stock * 0.8 * mult), 1)
                StockLevel.objects.get_or_create(
                    spare_part=sp, warehouse=wh,
                    defaults=dict(
                        quantity_on_hand=Decimal(str(base_stock)),
                        min_stock=Decimal(str(base_min)),
                        max_stock=Decimal(str(base_max)),
                        reorder_point=Decimal(str(base_reorder)),
                    ),
                )
        self.stdout.write(f'  Spare parts: {len(self.spare_parts)} · Warehouses: {len(self.warehouses)}')

    # ------------------------------------------------------------------
    # Maintenance plans
    # ------------------------------------------------------------------
    def _create_maintenance_plans(self):
        """6 planes por localidad (~24 totales). Sin checklists detallados — el
        demo se enfoca en mostrar que existen; los procedimientos paso-a-paso
        son trabajo de etapa siguiente."""
        self.plans = {}
        plan_specs = [
            ('001', 'Inspección diaria PTAP',                  MaintenanceType.PM_TIME, 1),
            ('002', 'Inspección diaria PTAR',                  MaintenanceType.PM_TIME, 1),
            ('003', 'Mantención semanal sopladores',           MaintenanceType.PM_TIME, 7),
            ('004', 'Cambio aceite trimestral sopladores',     MaintenanceType.PM_TIME, 90),
            ('005', 'Mantención mensual bombas',               MaintenanceType.PM_TIME, 30),
            ('006', 'Calibración sensores Cl/pH/turbidez',     MaintenanceType.PM_TIME, 90),
        ]
        for loc_code, loc_name, _ in LOCATIONS:
            for suffix, name, mtype, interval in plan_specs:
                plan_code = f'PLAN-{loc_code}-{suffix}'
                plan, _ = MaintenancePlan.objects.get_or_create(
                    code=plan_code,
                    defaults=dict(
                        company=self.company,
                        name=f'{name} ({loc_name})',
                        description=f'Plan preventivo {name.lower()} para {loc_name}.',
                        maintenance_type=mtype,
                        is_active=True,
                    ),
                )
                self.plans[plan_code] = plan
                # Trigger por tiempo.
                MaintenanceTrigger.objects.get_or_create(
                    plan=plan,
                    trigger_type=MaintenanceTrigger.TriggerType.CALENDAR,
                    defaults=dict(
                        interval_days=interval,
                        next_due=self.now + timedelta(days=interval),
                    ),
                )
                # Procedure asociado al plan (uno por plan, con checklist típico
                # del tipo de mantención sanitaria).
                self._mk_procedure_for_plan(plan, suffix, name)
                # Vincular equipos relevantes según el tipo de plan.
                self._link_plan_equipment(plan, suffix, loc_code)
        plan_eq_count = MaintenancePlanEquipment.objects.filter(
            plan__company=self.company,
        ).count()
        self.stdout.write(
            f'  Plans: {len(self.plans)} · Procedures: '
            f'{MaintenanceProcedure.objects.filter(company=self.company).count()} · '
            f'Plan-Equipment links: {plan_eq_count}'
        )

    def _link_plan_equipment(self, plan, suffix, loc_code):
        """Asocia el plan a los equipos relevantes de su localidad según el tipo."""
        # Filtramos los equipos que tenemos en memoria por prefijo + localidad.
        loc_eq = {code: eq for code, eq in self.equipment.items()
                  if f'-{loc_code}-' in code}

        def in_area(area_code):
            return [eq for code, eq in loc_eq.items() if eq.area.code == area_code]

        def by_prefix(*prefixes):
            return [eq for code, eq in loc_eq.items()
                    if code.startswith(prefixes)]

        # Mapping suffix → equipos asociados.
        if suffix == '001':       # Inspección diaria PTAP
            equipos = in_area('PTAP')
        elif suffix == '002':     # Inspección diaria PTAR
            equipos = in_area('PTAR')
        elif suffix in ('003', '004'):  # Sopladores (semanal + cambio aceite trimestral)
            equipos = by_prefix(f'SOP-{loc_code}-')
        elif suffix == '005':     # Mantención mensual bombas
            equipos = by_prefix(f'BMB-{loc_code}-', f'BLP-{loc_code}-')
        elif suffix == '006':     # Calibración sensores Cl/pH/turbidez
            equipos = by_prefix(f'DOS-{loc_code}-', f'ESM-{loc_code}-')
        else:
            equipos = []

        for eq in equipos:
            MaintenancePlanEquipment.objects.get_or_create(plan=plan, equipment=eq)

    # Plantillas de checklist por tipo de plan (suffix). Cada paso define
    # description + step_type + (opcional) min/max/unit para MEASUREMENT.
    PROCEDURE_TEMPLATES = {
        '001': (  # Inspección diaria PTAP
            'Procedimiento — Inspección diaria PTAP', 60, 1, [
                ('CHECK',       'Verificar nivel agua estanque tratada (mínimo 50%)'),
                ('MEASUREMENT', 'Medir cloro residual a la salida', '0.5', '1.5', 'mg/L'),
                ('MEASUREMENT', 'Medir turbidez a la salida', '0', '1.0', 'NTU'),
                ('MEASUREMENT', 'Medir pH a la salida', '6.8', '8.0', 'pH'),
                ('CHECK',       'Inspeccionar dosificadores Cl2 y flúor sin alarmas'),
                ('CHECK',       'Verificar bombas captación operando sin vibración anormal'),
                ('PHOTO',       'Foto general del frente de planta'),
            ]
        ),
        '002': (  # Inspección diaria PTAR
            'Procedimiento — Inspección diaria PTAR', 60, 1, [
                ('CHECK',       'Verificar reja gruesa libre de obstrucciones'),
                ('CHECK',       'Inspeccionar sopladores con sonido y vibración normales'),
                ('MEASUREMENT', 'Medir oxígeno disuelto reactor biológico', '1.5', '3.0', 'mg/L'),
                ('CHECK',       'Verificar decantador secundario sin espumas excesivas'),
                ('CHECK',       'Inspeccionar UV con lámparas operativas (sin alarma)'),
                ('MEASUREMENT', 'Medir SST salida (DS 90 < 60 mg/L warning)', '0', '60', 'mg/L'),
                ('TEXT',        'Observaciones generales del turno'),
            ]
        ),
        '003': (  # Mantención semanal sopladores
            'Procedimiento — Mantención semanal sopladores Roots', 120, 2, [
                ('CHECK',       'Verificar nivel aceite cárter (mínimo entre marcas)'),
                ('MEASUREMENT', 'Medir temperatura aceite (carcasa)', '0', '80', 'C'),
                ('MEASUREMENT', 'Medir vibración velocidad RMS', '0', '4.5', 'mm/s'),
                ('CHECK',       'Inspeccionar filtro aire — limpiar si saturado'),
                ('CHECK',       'Verificar correa transmisión sin desgaste anormal'),
                ('TORQUE',      'Verificar apriete pernos base (140 Nm ±10%)'),
                ('PHOTO',       'Foto carcasa y filtro aire para histórico'),
                ('TEXT',        'Observaciones / acciones recomendadas'),
            ]
        ),
        '004': (  # Cambio aceite trimestral sopladores
            'Procedimiento — Cambio aceite trimestral soplador', 180, 2, [
                ('CHECK',       'Aplicar LOTO al motor del soplador antes de iniciar'),
                ('CHECK',       'Drenar aceite usado en bidón de residuos peligrosos'),
                ('CHECK',       'Cambiar filtro aceite (un solo uso)'),
                ('CHECK',       'Llenar aceite nuevo Mobil SHC 632 (volumen según placa equipo)'),
                ('MEASUREMENT', 'Verificar nivel post-llenado entre marcas', '50', '100', '%'),
                ('TORQUE',      'Apretar tapón drenaje a torque (60 Nm)'),
                ('CHECK',       'Retirar LOTO y arrancar; verificar fugas y temperatura por 15 min'),
                ('PHOTO',       'Foto etiqueta con fecha de cambio'),
                ('TEXT',        'Cantidad de aceite usado (litros) y observaciones'),
            ]
        ),
        '005': (  # Mantención mensual bombas
            'Procedimiento — Mantención mensual bomba centrífuga', 90, 2, [
                ('CHECK',       'LOTO eléctrico antes de inspección'),
                ('MEASUREMENT', 'Medir vibración carcasa lado motor', '0', '4.5', 'mm/s'),
                ('MEASUREMENT', 'Medir temperatura rodamiento lado bomba', '0', '70', 'C'),
                ('CHECK',       'Inspeccionar sello mecánico — sin goteo'),
                ('CHECK',       'Verificar acoplamiento alineación visual'),
                ('TORQUE',      'Verificar pernos base (110 Nm ±10%)'),
                ('TEXT',        'Observaciones'),
            ]
        ),
        '006': (  # Calibración trimestral sensores
            'Procedimiento — Calibración trimestral sensores Cl/pH/turbidez', 90, 1, [
                ('MEASUREMENT', 'Calibración sensor Cl libre — diferencia con patrón', '0', '0.05', 'mg/L'),
                ('MEASUREMENT', 'Calibración sensor pH — buffer 7.00', '6.95', '7.05', 'pH'),
                ('MEASUREMENT', 'Calibración sensor pH — buffer 4.00', '3.95', '4.05', 'pH'),
                ('MEASUREMENT', 'Calibración sensor turbidez — patrón 0.5 NTU', '0.45', '0.55', 'NTU'),
                ('CHECK',       'Limpiar electrodos con kit recomendado por fabricante'),
                ('PHOTO',       'Foto certificado patrón usado'),
                ('TEXT',        'Próxima calibración + observaciones'),
            ]
        ),
    }

    def _mk_procedure_for_plan(self, plan, suffix, plan_name):
        spec = self.PROCEDURE_TEMPLATES.get(suffix)
        if spec is None:
            return
        proc_name, duration, personnel, steps = spec
        # Lookup per-tenant (company, name). Si dos plans del mismo
        # company usan el mismo suffix → mismo proc_name → se reusa
        # la fila y se asocia vía PlanProcedure (M2M reusable
        # post-2.A.6.c). Los pasos del checklist solo se crean la
        # primera vez (cuando created=True).
        proc, created = MaintenanceProcedure.objects.get_or_create(
            company=plan.company,
            name=proc_name,
            defaults=dict(
                estimated_duration_minutes=duration,
                required_personnel_count=personnel,
                safety_permits=['LOTO eléctrico', 'EPP químicos'] if 'aceite' in proc_name.lower() or 'sopladores' in proc_name.lower() else ['EPP estándar'],
                required_ppe=['Casco', 'Guantes', 'Lentes seguridad', 'Calzado seguridad'],
                required_tools='Llaves combinación, torquímetro, multímetro digital, vibrómetro portátil.',
                version=1,
            ),
        )
        PlanProcedure.objects.get_or_create(
            plan=plan, procedure=proc,
            defaults={'order': 1, 'frequency_override': None},
        )
        if not created:
            return
        # Crear pasos del checklist.
        for order, step_data in enumerate(steps, start=1):
            step_type = step_data[0]
            description = step_data[1]
            kwargs = dict(
                procedure=proc,
                order=order,
                description=description,
                step_type=step_type,
                is_required=True,
            )
            # Si tiene min/max/unit (MEASUREMENT/TORQUE).
            if len(step_data) >= 5:
                kwargs['min_value'] = Decimal(step_data[2])
                kwargs['max_value'] = Decimal(step_data[3])
                kwargs['unit'] = step_data[4]
            ChecklistTemplate.objects.create(**kwargs)

    # ------------------------------------------------------------------
    # Work orders
    # ------------------------------------------------------------------
    def _create_work_orders(self):
        """~40 OTs distribuidas en estados realistas + storyline 5 alertas.
        Cada OT preventiva queda vinculada a un plan + procedure coherente
        con su tipo de equipo, lo cual habilita los reportes de cumplimiento
        PM y el historial de checklists."""
        wo_count = 0
        all_eq_codes = list(self.equipment.keys())
        pump_codes = [c for c in all_eq_codes if c.startswith('BMB-')]
        sop_codes = [c for c in all_eq_codes if c.startswith('SOP-')]
        bio_codes = [c for c in all_eq_codes if c.startswith('BIO-')]
        critical_eq = pump_codes + sop_codes + bio_codes

        # OTs CLOSED/COMPLETED quedan en una lista para sembrar
        # ChecklistResponses al final (alimenta el historial de checklists).
        self._wos_for_checklist = []

        # 5 IN_PROGRESS — alineadas con storyline de alertas.
        in_progress = [
            ('BMB-PMT-101', 'tecnico1.pmt.aus', '005',
             'Inspección urgente cavitación bomba captación PMT-101',
             'Vibración pasó de 3.2 a 5.8 mm/s en 72h. Verificar reja captación + nivel pozo + alineación. Posible bajo NPSH por estiaje.'),
            ('SOP-PVR-401', 'tecnico1.pvr.aus', '003',
             'Inspección vibración soplador PVR-401',
             'Tendencia ascendente últimos 14 días. Programar overhaul en próxima ventana.'),
            ('FIL-PMT-501', 'tecnico2.pmt.aus', '001',
             'Cambio medio filtrante FIL-PMT-501',
             'dP elevado 1.8 bar (límite 2.0). Cambio arena+antracita programado.'),
            ('DOS-CST-601', 'tecnico1.cst.aus', '006',
             'Inspección dosificador cloro CST-601',
             'Variabilidad consumo Cl 35% últimos 7 días. Revisar fuga conexión / sensor flujo.'),
            ('BMB-FRU-201', 'tecnico1.fru.aus', '005',
             'Cambio sello mecánico bomba FRU-201',
             'Goteo 2 ml/min observado. Cambio sello programado.'),
        ]
        for eq_code, assignee, plan_suffix, title, desc in in_progress:
            wo_count += 1
            loc = eq_code.split('-')[1]
            self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                plan_code=f'PLAN-{loc}-{plan_suffix}',
                title=title,
                description=desc,
                priority=WorkOrder.Priority.HIGH,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.IN_PROGRESS,
                assignee=assignee,
                window_start=self.now - timedelta(hours=4),
                window_end=self.now + timedelta(hours=8),
                started_at=self.now - timedelta(hours=2),
            )

        # 6 SCHEDULED en próximos 14 días.
        for i in range(6):
            wo_count += 1
            eq_code = random.choice(critical_eq)
            loc = eq_code.split('-')[1]
            slug = loc.lower()
            offset = random.randint(1, 14)
            self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                plan_code=self._plan_for_eq(eq_code),
                title=f'Mantenimiento programado {eq_code}',
                description='Mantenimiento preventivo según pauta. EPP + LOTO obligatorio.',
                priority=WorkOrder.Priority.MEDIUM,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.SCHEDULED,
                assignee=f'tecnico{(i % 2) + 1}.{slug}.aus',
                window_start=self.now + timedelta(days=offset),
                window_end=self.now + timedelta(days=offset + 1),
            )

        # 4 PLANNED.
        for i in range(4):
            wo_count += 1
            eq_code = random.choice(all_eq_codes)
            loc = eq_code.split('-')[1]
            slug = loc.lower()
            offset = random.randint(15, 30)
            self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                plan_code=self._plan_for_eq(eq_code),
                title=f'Plan mensual {eq_code}',
                description='Pendiente de programación.',
                priority=WorkOrder.Priority.MEDIUM,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.PLANNED,
                assignee=f'tecnico{(i % 2) + 1}.{slug}.aus',
                window_start=self.now + timedelta(days=offset),
                window_end=self.now + timedelta(days=offset + 1),
            )

        # 5 REQUESTED (tickets recientes — correctivas, sin plan).
        requested_specs = [
            ('REJ-PMT-001', 'Reja gruesa PMT atascada',
             'Operador reportó atasco — limpiar reja y revisar limpia-rejas automático.'),
            ('VAL-PVR-001', 'Fuga válvula compuerta DN150 PVR',
             'Goteo continuo en VRP zona alta Puerto Varas.'),
            ('SEN-CST-CL', 'Sensor Cl libre fuera de calibración CST',
             'Diferencia 0.4 mg/L vs referencia laboratorio.'),
            ('BMB-FRU-801', 'Vibración leve bomba distribución FRU-801',
             'Operador reportó ruido inusual durante turno noche.'),
            ('UV-PMT-601', 'Lámpara UV PMT-601 con 11.500 h',
             'Cercana a vida útil (12.000 h). Programar cambio.'),
        ]
        for fake_eq, title, desc in requested_specs:
            wo_count += 1
            eq_code = fake_eq if fake_eq in self.equipment else random.choice(all_eq_codes)
            loc = eq_code.split('-')[1]
            slug = loc.lower()
            self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                title=title,
                description=desc,
                priority=WorkOrder.Priority.LOW,
                mtype=MaintenanceType.CM_PLANNED,
                status=WorkOrder.Status.REQUESTED,
                assignee=f'tecnico1.{slug}.aus',
                window_start=self.now + timedelta(days=random.randint(2, 7)),
                window_end=self.now + timedelta(days=random.randint(8, 14)),
            )

        # 12 CLOSED CM — correctivas históricas clasificadas ISO 14224.
        # Status CLOSED (no COMPLETED) para que cuenten en el cálculo de MTBF
        # y MTTR del backend (filter `status='CLOSED'` en services.calculate_company_kpis).
        # actual_hours en rango 1.5-2.5h da MTTR < 4h (target).
        fm_keys = sorted(self.failure_codes.keys())
        cc_keys = sorted(self.cause_codes.keys())
        rm_keys = sorted(self.remedy_codes.keys())
        for i in range(12):
            wo_count += 1
            eq_code = random.choice(critical_eq)
            loc = eq_code.split('-')[1]
            slug = loc.lower()
            offset = random.randint(2, 60)
            actual = round(random.uniform(1.5, 2.5), 2)
            wo = self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                plan_code=self._plan_for_eq(eq_code),
                title=f'Mantenimiento ejecutado {eq_code}',
                description='Cierre con clasificación ISO 14224 — ver checklist.',
                priority=WorkOrder.Priority.MEDIUM,
                mtype=MaintenanceType.CM_PLANNED,
                status=WorkOrder.Status.CLOSED,
                assignee=f'tecnico{(i % 2) + 1}.{slug}.aus',
                window_start=self.now - timedelta(days=offset + 1),
                window_end=self.now - timedelta(days=offset),
                started_at=self.now - timedelta(days=offset, hours=4),
                completed_at=self.now - timedelta(days=offset),
                closed_at=self.now - timedelta(days=offset - 1),
                closed_by='superintendente.aus',
                actual_hours=actual,
                downtime_hours=actual * 0.7,
                failure_code=fm_keys[i % len(fm_keys)],
                cause_code=cc_keys[i % len(cc_keys)],
                remedy_code=rm_keys[i % len(rm_keys)],
            )
            if wo:
                self._wos_for_checklist.append(wo)

        # 25 CLOSED PM — preventivas históricas. Volumen alto para que
        # `unscheduled_maintenance_pct = cm_hours/(cm_hours+pm_hours)` quede
        # cerca del target <15%. actual_hours rango 4-6h.
        for i in range(25):
            wo_count += 1
            eq_code = random.choice(all_eq_codes)
            loc = eq_code.split('-')[1]
            slug = loc.lower()
            offset = random.randint(30, 120)
            actual = round(random.uniform(4.0, 8.0), 2)
            wo = self._mk_wo(
                number=f'WO-AUS-2026-{wo_count:04d}',
                eq_code=eq_code,
                plan_code=self._plan_for_eq(eq_code),
                title=f'OT cerrada {eq_code}',
                description='Cierre administrativo histórico.',
                priority=WorkOrder.Priority.LOW,
                mtype=MaintenanceType.PM_TIME,
                status=WorkOrder.Status.CLOSED,
                assignee=f'tecnico{(i % 2) + 1}.{slug}.aus',
                window_start=self.now - timedelta(days=offset + 1),
                window_end=self.now - timedelta(days=offset),
                started_at=self.now - timedelta(days=offset, hours=4),
                completed_at=self.now - timedelta(days=offset),
                closed_at=self.now - timedelta(days=offset - 1),
                closed_by='superintendente.aus',
                actual_hours=actual,
                downtime_hours=actual * 0.5,
            )
            if wo:
                self._wos_for_checklist.append(wo)
        self.stdout.write(f'  Work Orders: {wo_count}')

    def _plan_for_eq(self, eq_code):
        """Heurística: dado un eq_code, devuelve el plan_code más coherente.
        Fallback al plan-001 (inspección diaria PTAP) si no hay match."""
        prefix, loc, _num = eq_code.split('-', 2)
        if prefix == 'SOP':
            return f'PLAN-{loc}-003'  # Mantención semanal sopladores
        if prefix in ('BMB', 'BLP'):
            return f'PLAN-{loc}-005'  # Mantención mensual bombas
        if prefix == 'DOS':
            return f'PLAN-{loc}-006'  # Calibración sensores
        # PTAR equipment (REJ, DES, BIO, DEC PTAR, DEH, EMI) → plan diario PTAR
        ptar_prefixes = ('REJ', 'DES', 'BIO', 'DEH', 'EMI')
        if prefix in ptar_prefixes:
            return f'PLAN-{loc}-002'
        # Por defecto → plan diario PTAP
        return f'PLAN-{loc}-001'

    # ------------------------------------------------------------------
    # Checklist responses (para OTs CLOSED/COMPLETED — pobla el historial)
    # ------------------------------------------------------------------
    def _create_checklist_responses(self):
        """Para cada OT CLOSED/COMPLETED con procedure asociado, generar una
        respuesta a cada paso del checklist. Esto pobla
        /history/checklist-responses con datos navegables."""
        wos = getattr(self, '_wos_for_checklist', [])
        if not wos:
            self.stdout.write('  Checklist responses: 0 (no WOs CLOSED/COMPLETED con procedure)')
            return
        ChecklistResponse.objects.filter(
            work_order__company=self.company,
        ).delete()
        count = 0
        for wo in wos:
            if not wo.procedure:
                continue
            steps = wo.procedure.checklist_items.all().order_by('order')
            for step in steps:
                # Generar value coherente con step_type.
                kwargs = dict(
                    work_order=wo,
                    template=step,
                    completed_by=wo.assigned_to,
                    completed_at=wo.completed_at or self.now,
                    is_within_spec=True,
                    started_at=wo.started_at or wo.completed_at,
                    duration_minutes=step.estimated_duration_minutes or 5,
                )
                if step.step_type == 'CHECK':
                    kwargs['value_check'] = True
                elif step.step_type in ('MEASUREMENT', 'TORQUE'):
                    # Valor dentro del rango (mid-point) si hay min/max,
                    # sino un valor placeholder.
                    if step.min_value is not None and step.max_value is not None:
                        mid = (step.min_value + step.max_value) / 2
                        kwargs['value_numeric'] = mid
                    else:
                        kwargs['value_numeric'] = Decimal('1.0')
                elif step.step_type == 'TEXT':
                    kwargs['value_text'] = 'Sin observaciones. Trabajo ejecutado según pauta.'
                elif step.step_type == 'PHOTO':
                    # Sin foto real — solo notas.
                    kwargs['notes'] = 'Foto pendiente de subir desde tablet (modo offline).'
                elif step.step_type == 'SELECTION':
                    kwargs['value_text'] = (step.options or [''])[0] if step.options else ''
                ChecklistResponse.objects.create(**kwargs)
                count += 1
        self.stdout.write(f'  Checklist responses: {count}')

    def _mk_wo(self, *, number, eq_code, title, description, priority, mtype,
               status, assignee, window_start, window_end,
               started_at=None, completed_at=None, closed_at=None, closed_by=None,
               actual_hours=None, downtime_hours=None,
               failure_code=None, cause_code=None, remedy_code=None,
               plan_code=None):
        eq = self.equipment[eq_code]
        loc_code = eq_code.split('-')[1]
        division = self.divisions[loc_code]
        plan = self.plans.get(plan_code) if plan_code else None
        procedure = (
            plan.procedures.order_by('id').first() if plan else None
        )
        wo, created = WorkOrder.objects.get_or_create(
            number=number,
            defaults=dict(
                company=self.company,
                division=division,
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
                assigned_to=self.users[assignee],
                requested_by=self.users['planner1.aus'],
                started_at=started_at,
                completed_at=completed_at,
                closed_at=closed_at,
                closed_by=self.users[closed_by] if closed_by else None,
                actual_hours=actual_hours,
                downtime_hours=downtime_hours,
                failure_code=self.failure_codes.get(failure_code) if failure_code else None,
                cause_code=self.cause_codes.get(cause_code) if cause_code else None,
                remedy_code=self.remedy_codes.get(remedy_code) if remedy_code else None,
            ),
        )
        if created and procedure is not None:
            create_or_replace_procedure_snapshot(
                wo, procedure=procedure, reason='Initial snapshot at seed',
            )
        return wo

    # ------------------------------------------------------------------
    # SCADA readings (últimos 7 días, 5 tags clave por localidad)
    # ------------------------------------------------------------------
    def _create_scada_readings(self):
        # ScadaReading no tiene FK a ScadaTag — guarda equipment + tag_name string.
        # Borrar readings de seed previos por company via equipment chain.
        ScadaReading.objects.filter(
            equipment__area__division__company=self.company,
            source='SEED',
        ).delete()
        count = 0
        for tag_name, tag in self.tags.items():
            base = 2.5 if 'VIB' in tag_name else (65.0 if 'TEMP' in tag_name else 1.2)
            unit = 'mm/s' if 'VIB' in tag_name else ('C' if 'TEMP' in tag_name else 'mg/L')
            for d in range(7, 0, -1):
                value = base + random.uniform(-0.3, 0.3)
                # Storyline: BMB-PMT-101 cavitación creciente.
                if 'PMT.VIB-BMB-101' in tag_name and d <= 3:
                    value = 4.5 + (4 - d) * 0.4
                ScadaReading.objects.create(
                    equipment=tag.equipment,
                    tag_name=tag_name,
                    value=Decimal(str(round(value, 2))),
                    unit=unit,
                    timestamp=self.now - timedelta(days=d),
                    source='SEED',
                )
                count += 1
        self.stdout.write(f'  SCADA readings: {count}')

    # ------------------------------------------------------------------
    # Alerts (storyline de 5)
    # ------------------------------------------------------------------
    def _create_alerts(self):
        alert_specs = [
            ('BMB-PMT-101', 'PREDICTIVE', 'CRITICAL',
             'Cavitación creciente bomba captación BMB-PMT-101',
             'Vibración pasó de 3.2 a 5.8 mm/s en 72h. Posible bajo NPSH por estiaje '
             'o taponamiento parcial reja captación. Inspección urgente.'),
            ('SOP-PVR-401', 'PREDICTIVE', 'WARNING',
             'Vibración soplador SOP-PVR-401 fuera de rango ISO 10816-3',
             'Tendencia ascendente últimos 14 días. Programar overhaul en próxima '
             'ventana de mantención.'),
            ('FIL-PMT-501', 'WORK_ORDER', 'WARNING',
             'dP filtro FIL-PMT-501 elevado, cambio medio próximo',
             'Diferencial presión 1.8 bar (limit 2.0). Programar cambio de medio '
             'filtrante (arena + antracita) en próximas 2 semanas.'),
            ('DOS-CST-601', 'WORK_ORDER', 'WARNING',
             'Consumo Cl errático dosificador DOS-CST-601',
             'Variabilidad consumo cloro gas 35% últimos 7 días vs baseline. '
             'Posible fuga conexión o falla sensor flujo. Inspeccionar.'),
            ('BMB-FRU-201', 'WORK_ORDER', 'INFO',
             'Sello mecánico bomba BMB-FRU-201 fuga incipiente',
             'Goteo ~2 ml/min observado en inspección rutinaria. Programar cambio '
             'sello en próximo turno mantención (no urgente).'),
        ]
        created = 0
        for eq_code, category, severity, title, message in alert_specs:
            eq = self.equipment.get(eq_code)
            if eq is None:
                continue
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
            created += 1
        self.stdout.write(f'  Alerts: {created}')
