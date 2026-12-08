"""
Management command que siembra un demo realista de aeropuerto chileno
para Sentinel CMMS (Etapa 1.C — perfil FACILITY_MANAGEMENT).

El dataset replica la estructura operacional de **Aeropuerto Demo Sur
Sur** (CCP, Concepción), facility management de infraestructura
crítica: chillers, AHUs, generadores diesel, ascensores, escaleras
mecánicas, sistema contra incendio, BMS Siemens.

Es un escenario de piloto, no un dump real.

Sigue las decisiones de diseño:
- Industry profile FACILITY_MANAGEMENT (1.C.1).
- Specialty per-company seedeada via `accounts.specialties.
  ensure_default_specialties` — incluye HVAC/ELEVATOR/FIRE_SYSTEM/BMS
  además del set base.
- Lubricación NO es módulo formal (lubricantes van como pasos de
  checklist en PMs); shutdowns SÍ — un aeropuerto tiene mantenciones
  anuales programadas en ventanas de baja demanda.

Uso:
    python manage.py seed_airport_demo
    python manage.py seed_airport_demo --reset
    python manage.py seed_airport_demo --code CCP --reset

Login post-seed (password DemoLocal2026!):
    superintendente.ccp     - Superintendent
    supervisor.hvac.ccp     - Supervisor HVAC
    supervisor.elec.ccp     - Supervisor Eléctrico
    tecnico1.ccp            - Technician
"""
from __future__ import annotations

import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.specialties import ensure_default_specialties
from assets.models import Equipment, SystemCategory
from core.models import Area, Company, Division
from maintenance.models import (
    CauseCode,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    MaintenanceType,
    PlanProcedure,
    RemedyCode,
)


from core.demo import DEMO_PASSWORD  # noqa: E402  (env DEMO_PASSWORD)
DEFAULT_COMPANY_CODE = 'CCP'


# (code, name, description) — áreas operacionales de Demo Sur.
AREAS = [
    ('SDM', 'Sala de Máquinas',
        'Chillers, generadores diesel, sistema CI principal, BMS.'),
    ('PIS', 'Pista',
        'Ayudas visuales, alimentación de respaldo a luces de pista.'),
    ('TRM', 'Terminal Pasajeros',
        'AHUs, ascensores, escaleras mecánicas, control de acceso.'),
    ('AUX', 'Servicios Auxiliares',
        'Bombas presurizadoras, planta tratamiento agua gris, CCTV.'),
]


class Command(BaseCommand):
    help = 'Seed demo de aeropuerto chileno (Demo Sur, perfil FACILITY_MANAGEMENT).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset', action='store_true',
            help='Borra company antes de seed.',
        )
        parser.add_argument(
            '--code', default=DEFAULT_COMPANY_CODE,
            help='Code de la company (default: CCP).',
        )
        parser.add_argument(
            '--name', default='Aeropuerto Demo Sur',
            help='Nombre de la company.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        self.now = timezone.now()
        self.company_code = options['code']
        self.company_name = options['name']
        random.seed(2026)

        # Silenciar audit signals durante el seed (mismo patrón que los
        # otros seeds demo).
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
        self.stdout.write(self.style.WARNING(
            f'Resetting tenant {self.company_code}...',
        ))
        company = Company.objects.filter(code=self.company_code).first()
        if company is None:
            return
        company.delete()  # cascade

    def _seed(self):
        self._create_company()
        self._create_division_and_areas()
        self._create_specialties()
        self._create_system_categories()
        self._create_users()
        self._create_equipment()
        self._create_failure_taxonomy()
        self._create_maintenance_plans()
        self.stdout.write(self.style.SUCCESS(
            f'OK: tenant {self.company_code} ({self.company_name}) sembrado.'
        ))

    # ------------------------------------------------------------------
    # Company / division / areas
    # ------------------------------------------------------------------
    def _create_company(self):
        self.company, _ = Company.objects.get_or_create(
            code=self.company_code,
            defaults=dict(
                name=self.company_name,
                industry=Company.Industry.OTHER,
                industry_profile=Company.IndustryProfile.FACILITY_MANAGEMENT,
                timezone='America/Santiago',
                language='es',
            ),
        )
        # Force profile in case the demo company already exists from
        # an older seed run.
        if self.company.industry_profile != Company.IndustryProfile.FACILITY_MANAGEMENT:
            self.company.industry_profile = Company.IndustryProfile.FACILITY_MANAGEMENT
            self.company.save(update_fields=['industry_profile'])
        self.stdout.write(f'  Company: {self.company}')

    def _create_division_and_areas(self):
        self.division, _ = Division.objects.get_or_create(
            company=self.company, code='OPS',
            defaults=dict(
                name='Operaciones',
                location_description='Aeropuerto Demo Sur, Concepción, Chile.',
            ),
        )
        self.areas = {}
        for code, name, description in AREAS:
            area, _ = Area.objects.get_or_create(
                division=self.division, code=code,
                defaults=dict(name=name, description=description),
            )
            self.areas[code] = area
        self.stdout.write(f'  Division: 1 · Areas: {len(self.areas)}')

    def _create_specialties(self):
        # Helper carga base + extras de FACILITY_MANAGEMENT (HVAC, ELEVATOR,
        # FIRE_SYSTEM, BMS, AUTOMATION, ELECTRICAL_LV, PLUMBING,
        # GENERAL_BUILDING).
        self.specialties = ensure_default_specialties(self.company)
        self.stdout.write(f'  Specialties: {len(self.specialties)}')

    def _create_system_categories(self):
        self.cats = {}
        for code, name in [
            ('HVAC', 'Climatización (chillers, AHUs, FCUs)'),
            ('ELEVATOR', 'Transporte vertical (ascensores, escaleras mecánicas)'),
            ('GEN', 'Energía respaldo (generadores, ATS, UPS)'),
            ('FIRE', 'Sistema contra incendio'),
            ('BMS', 'Building Management System'),
            ('PLUMB', 'Sanitario / agua potable'),
            ('SEC', 'Seguridad (CCTV, control acceso)'),
            ('OTHER', 'Otros'),
        ]:
            obj, _ = SystemCategory.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(name=name),
            )
            self.cats[code] = obj

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------
    def _create_users(self):
        self.users = {}

        self._mk_user('superintendente.ccp', 'Felipe', 'Mardones',
                      User.Role.SUPERINTENDENT, code='CCP-EMP-0001')

        self._mk_user('planner.ccp', 'Camila', 'Vargas',
                      User.Role.PLANNER, code='CCP-EMP-0002')

        # 2 supervisores: HVAC (turno día) y eléctrico (turno noche).
        self._mk_user('supervisor.hvac.ccp', 'Patricio', 'Salazar',
                      User.Role.SUPERVISOR, code='CCP-EMP-0010',
                      specialty_codes=['HVAC', 'MECHANICAL'])
        self._mk_user('supervisor.elec.ccp', 'Andrés', 'Rojas',
                      User.Role.SUPERVISOR, code='CCP-EMP-0011',
                      specialty_codes=['ELECTRICAL', 'ELECTRICAL_LV'])

        # 8 técnicos repartidos por especialidad.
        tech_specs = [
            ('tecnico1.ccp', 'Luis', 'Caro',     ['HVAC', 'MECHANICAL']),
            ('tecnico2.ccp', 'Pedro', 'Águila',  ['HVAC', 'INSTRUMENTATION']),
            ('tecnico3.ccp', 'Marco', 'Llanos',  ['ELECTRICAL', 'AUTOMATION']),
            ('tecnico4.ccp', 'Daniel', 'Soto',   ['ELECTRICAL_LV', 'BMS']),
            ('tecnico5.ccp', 'Esteban', 'Ojeda', ['ELEVATOR', 'MECHANICAL']),
            ('tecnico6.ccp', 'Ricardo', 'Vega',  ['ELEVATOR', 'ELECTRICAL']),
            ('tecnico7.ccp', 'Felipe', 'Núñez',  ['FIRE_SYSTEM', 'PLUMBING']),
            ('tecnico8.ccp', 'Juan', 'Moreno',   ['BMS', 'AUTOMATION']),
        ]
        for i, (username, first, last, specs) in enumerate(tech_specs):
            self._mk_user(
                username, first, last, User.Role.TECHNICIAN,
                code=f'CCP-EMP-01{i:02d}',
                specialty_codes=specs,
            )

        self.stdout.write(f'  Users: {len(self.users)}')

    def _mk_user(self, username, first, last, role, *, code, specialty_codes=None):
        user, created = User.objects.get_or_create(
            username=username,
            defaults=dict(
                first_name=first,
                last_name=last,
                email=f'{username}@sentinel.example.com',
                company=self.company,
                division=self.division,
                role=role,
                employee_code=code,
                preferred_language='es',
                is_field_worker=role == User.Role.TECHNICIAN,
            ),
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        elif user.company_id != self.company.id:
            user.company = self.company
            user.division = self.division
            user.role = role
            user.set_password(DEMO_PASSWORD)
            user.save()
        if specialty_codes:
            user.specialties.set([
                self.specialties[c] for c in specialty_codes
                if c in self.specialties
            ])
        self.users[username] = user

    # ------------------------------------------------------------------
    # Equipment — 28 piezas (2 chillers, 4 AHUs, 2 generadores, 2 ATS,
    # 6 ascensores, 8 escaleras mecánicas, 3 bombas CI, 1 BMS).
    # ------------------------------------------------------------------
    EQUIPMENT_TEMPLATE = [
        # (code_suffix, name, area, system_cat, brand, model, criticality)
        # Sala de máquinas
        ('CHL-001', 'Chiller centrífugo 500 ton #1',     'SDM', 'HVAC',  'Carrier',   '19XR-500',          'A_CRITICAL'),
        ('CHL-002', 'Chiller centrífugo 500 ton #2',     'SDM', 'HVAC',  'Carrier',   '19XR-500',          'A_CRITICAL'),
        ('GEN-001', 'Generador diesel 1MW #1',           'SDM', 'GEN',   'Caterpillar', 'C32-1000kVA',     'A_CRITICAL'),
        ('GEN-002', 'Generador diesel 1MW #2',           'SDM', 'GEN',   'Caterpillar', 'C32-1000kVA',     'A_CRITICAL'),
        ('ATS-001', 'ATS 2000A línea principal',         'SDM', 'GEN',   'ASCO',      '7000 Series',       'A_CRITICAL'),
        ('ATS-002', 'ATS 2000A línea secundaria',        'SDM', 'GEN',   'ASCO',      '7000 Series',       'B_IMPORTANT'),
        ('FCI-001', 'Bomba contra incendio principal eléctrica', 'SDM', 'FIRE', 'Aurora',  '485-ECP-200',  'A_CRITICAL'),
        ('FCI-002', 'Bomba contra incendio diesel',      'SDM', 'FIRE',  'Cummins',   '6CTA8.3-F60',       'A_CRITICAL'),
        ('FCI-003', 'Bomba jockey',                      'SDM', 'FIRE',  'Goulds',    '3656 1.5x2',        'C_GENERAL'),
        ('BMS-001', 'BMS Siemens Desigo CC',             'SDM', 'BMS',   'Siemens',   'Desigo CC v6.0',    'A_CRITICAL'),
        # Terminal pasajeros
        ('AHU-001', 'AHU Terminal Hall principal',       'TRM', 'HVAC',  'Trane',     'M-Series 50TR',     'A_CRITICAL'),
        ('AHU-002', 'AHU Terminal Embarque',             'TRM', 'HVAC',  'Trane',     'M-Series 30TR',     'B_IMPORTANT'),
        ('AHU-003', 'AHU Terminal Llegadas',             'TRM', 'HVAC',  'Trane',     'M-Series 30TR',     'B_IMPORTANT'),
        ('AHU-004', 'AHU Oficinas administración',       'TRM', 'HVAC',  'Trane',     'M-Series 15TR',     'C_GENERAL'),
        ('ELV-001', 'Ascensor pasajeros Hall #1',        'TRM', 'ELEVATOR', 'Otis',   'Gen2 Premier',      'A_CRITICAL'),
        ('ELV-002', 'Ascensor pasajeros Hall #2',        'TRM', 'ELEVATOR', 'Otis',   'Gen2 Premier',      'A_CRITICAL'),
        ('ELV-003', 'Ascensor servicio Embarque',        'TRM', 'ELEVATOR', 'Schindler', '5500',           'B_IMPORTANT'),
        ('ELV-004', 'Ascensor servicio Llegadas',        'TRM', 'ELEVATOR', 'Schindler', '5500',           'B_IMPORTANT'),
        ('ELV-005', 'Ascensor montacargas',              'TRM', 'ELEVATOR', 'Kone',   'MonoSpace',         'C_GENERAL'),
        ('ELV-006', 'Ascensor torre control',            'TRM', 'ELEVATOR', 'Mitsubishi', 'Nexiez',        'B_IMPORTANT'),
        ('ESC-001', 'Escalera mecánica Embarque ↑',      'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        ('ESC-002', 'Escalera mecánica Embarque ↓',      'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        ('ESC-003', 'Escalera mecánica Llegadas ↑',      'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        ('ESC-004', 'Escalera mecánica Llegadas ↓',      'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        # Servicios auxiliares
        ('BMP-001', 'Bomba presurizadora hidroneumática #1', 'AUX', 'PLUMB', 'Pedrollo', 'PKm 60',         'B_IMPORTANT'),
        ('BMP-002', 'Bomba presurizadora hidroneumática #2', 'AUX', 'PLUMB', 'Pedrollo', 'PKm 60',         'C_GENERAL'),
        ('CCT-001', 'Sistema CCTV NVR + 64 cámaras',     'AUX', 'SEC',   'Hikvision', 'iDS-7716NXI-I4',    'C_GENERAL'),
        # Pista
        ('AVI-001', 'Tablero ayudas visuales pista',     'PIS', 'OTHER', 'Hella',     'AVI-2000',          'A_CRITICAL'),
        # --- Equipos adicionales (cobertura ampliada para demo comercial) ---
        # Sala de máquinas — energía y respaldo (+6)
        ('CHL-003', 'Chiller tornillo respaldo 250 ton', 'SDM', 'HVAC',  'Trane',     'RTAC-250',          'B_IMPORTANT'),
        ('UPS-001', 'UPS BMS y servidores 80 kVA',       'SDM', 'GEN',   'Eaton',     '93PM-80',           'A_CRITICAL'),
        ('UPS-002', 'UPS torre control 30 kVA',          'SDM', 'GEN',   'APC',       'Symmetra LX 30',    'A_CRITICAL'),
        ('TBL-001', 'Tablero MT 13.2 kV principal',      'SDM', 'GEN',   'Schneider', 'PIX-13.2',          'A_CRITICAL'),
        ('TBL-002', 'Tablero BT 400 V Sala Máquinas',    'SDM', 'GEN',   'Schneider', 'Prisma Plus P',     'A_CRITICAL'),
        ('BNC-001', 'Banco condensadores 200 kvar',      'SDM', 'GEN',   'ABB',       'CLMD63',            'B_IMPORTANT'),
        # Pista — iluminación y mantenimiento (+5)
        ('LUM-001', 'Sistema iluminación pista RWY 02',  'PIS', 'OTHER', 'ADB Safegate', 'IDM-9000',       'A_CRITICAL'),
        ('LUM-002', 'Sistema iluminación calle rodaje',  'PIS', 'OTHER', 'ADB Safegate', 'IDM-7000',       'A_CRITICAL'),
        ('LUM-003', 'Balizas aproximación ALSF-2',       'PIS', 'OTHER', 'ADB Safegate', 'ALSF-II',        'A_CRITICAL'),
        ('PAPI-001', 'Sistema PAPI ópticas RWY 02',      'PIS', 'OTHER', 'ADB Safegate', 'PAPI-LED',       'A_CRITICAL'),
        ('BAR-001', 'Barredora pista mecánica',          'PIS', 'OTHER', 'Schmidt',   'TJS-630',           'B_IMPORTANT'),
        # Terminal — equipos pasajeros (+20)
        ('ESC-005', 'Escalera mecánica zona check-in ↑', 'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        ('ESC-006', 'Escalera mecánica zona check-in ↓', 'TRM', 'ELEVATOR', 'Otis',   '506 NCE',           'B_IMPORTANT'),
        ('ESC-007', 'Escalera mecánica conexión nivel 2', 'TRM', 'ELEVATOR', 'Schindler', '9300AE',        'B_IMPORTANT'),
        ('ESC-008', 'Escalera mecánica conexión nivel 3', 'TRM', 'ELEVATOR', 'Schindler', '9300AE',        'B_IMPORTANT'),
        ('CB-001',  'Cinta equipajes claim #1',          'TRM', 'OTHER', 'Vanderlande', 'BAGCAT-1',        'A_CRITICAL'),
        ('CB-002',  'Cinta equipajes claim #2',          'TRM', 'OTHER', 'Vanderlande', 'BAGCAT-1',        'A_CRITICAL'),
        ('CB-003',  'Cinta equipajes claim #3',          'TRM', 'OTHER', 'Vanderlande', 'BAGCAT-1',        'B_IMPORTANT'),
        ('CB-004',  'Cinta equipajes oversize',          'TRM', 'OTHER', 'Vanderlande', 'OOG-2',           'B_IMPORTANT'),
        ('CB-005',  'Cinta check-in mostrador 1-4',      'TRM', 'OTHER', 'Vanderlande', 'BAGCAT-CI',       'A_CRITICAL'),
        ('CB-006',  'Cinta check-in mostrador 5-8',      'TRM', 'OTHER', 'Vanderlande', 'BAGCAT-CI',       'A_CRITICAL'),
        ('FCU-001', 'Fan coil oficinas administración',  'TRM', 'HVAC',  'Trane',     'GEHE-04',           'C_GENERAL'),
        ('FCU-002', 'Fan coil sala VIP',                 'TRM', 'HVAC',  'Trane',     'GEHE-06',           'C_GENERAL'),
        ('FCU-003', 'Fan coil torres control acceso',    'TRM', 'HVAC',  'Trane',     'GEHE-04',           'C_GENERAL'),
        ('FCU-004', 'Fan coil sala migraciones',         'TRM', 'HVAC',  'Trane',     'GEHE-04',           'B_IMPORTANT'),
        ('DET-001', 'Detección humo zona embarque',      'TRM', 'FIRE',  'Notifier',  'NFS2-3030',         'A_CRITICAL'),
        ('DET-002', 'Detección humo zona check-in',      'TRM', 'FIRE',  'Notifier',  'NFS2-3030',         'A_CRITICAL'),
        ('DET-003', 'Detección humo zona llegadas',      'TRM', 'FIRE',  'Notifier',  'NFS2-3030',         'A_CRITICAL'),
        ('DET-004', 'Detección humo oficinas',           'TRM', 'FIRE',  'Notifier',  'NFS-320',           'B_IMPORTANT'),
        ('ACC-001', 'Control accesos terminal principal', 'TRM', 'SEC',  'Lenel',     'OnGuard',           'A_CRITICAL'),
        ('ACC-002', 'Control accesos áreas restringidas', 'TRM', 'SEC',  'Lenel',     'OnGuard',           'A_CRITICAL'),
        # Servicios auxiliares — agua, combustible, CCTV (+11)
        ('BMP-003', 'Bomba presurizadora servicios',     'AUX', 'PLUMB', 'Pedrollo',  'PKm 60',            'C_GENERAL'),
        ('WTR-001', 'Tanque agua potable 50 m³',         'AUX', 'PLUMB', 'Rotoplas',  'TT-50000',          'A_CRITICAL'),
        ('WTR-002', 'Tanque agua reuso 30 m³',           'AUX', 'PLUMB', 'Rotoplas',  'TT-30000',          'B_IMPORTANT'),
        ('BLR-001', 'Caldera ACS principal 200 kW',      'AUX', 'HVAC',  'Bosch',     'CG-200',            'A_CRITICAL'),
        ('BLR-002', 'Caldera respaldo ACS 100 kW',       'AUX', 'HVAC',  'Bosch',     'CG-100',            'B_IMPORTANT'),
        ('FUL-001', 'Tanque diesel 30 m³',               'AUX', 'FIRE',  'Westeel',   'WT-30000',          'A_CRITICAL'),
        ('FUL-002', 'Sistema bombeo combustible',        'AUX', 'FIRE',  'Tecalemit', 'HDM-3000',          'A_CRITICAL'),
        ('WST-001', 'Planta tratamiento agua gris',      'AUX', 'PLUMB', 'Veolia',    'BioBox-50',         'B_IMPORTANT'),
        ('CCT-002', 'NVR secundario CCTV exteriores',    'AUX', 'SEC',   'Hikvision', 'iDS-7716NXI-I4',    'B_IMPORTANT'),
        ('CCT-003', 'Sistema CCTV pista y plataforma',   'AUX', 'SEC',   'Axis',      'Q1798-LE',          'A_CRITICAL'),
        ('EFF-001', 'Tanque efluentes industriales',     'AUX', 'PLUMB', 'Westeel',   'WT-15000',          'C_GENERAL'),
    ]

    def _create_equipment(self):
        self.equipment = {}
        for suffix, name, area_code, cat_code, brand, model, criticality in self.EQUIPMENT_TEMPLATE:
            full_code = f'{suffix}'
            eq = Equipment.objects.filter(
                code=full_code, area__division__company=self.company,
            ).first()
            if eq is None:
                eq = Equipment.objects.create(
                    code=full_code,
                    area=self.areas[area_code],
                    system_category=self.cats[cat_code],
                    name=name,
                    brand=brand,
                    model=model,
                    manufacturer=brand,
                    criticality=getattr(Equipment.Criticality, criticality),
                    status=Equipment.Status.OPERATIONAL,
                    qr_code=f'QR-CCP-{full_code}',
                    year_installed=2018,
                )
            self.equipment[full_code] = eq
        self.stdout.write(f'  Equipment: {len(self.equipment)}')

    # ------------------------------------------------------------------
    # Failure / cause / remedy taxonomy específica de FM
    # ------------------------------------------------------------------
    def _create_failure_taxonomy(self):
        failure_specs = [
            # HVAC (chillers, AHU)
            ('FM-CHL-01', 'Low refrigerant charge (fuga lenta)',     'MECHANICAL'),
            ('FM-CHL-02', 'Compressor failure (sobrecarga / lubricación)', 'MECHANICAL'),
            ('FM-CHL-03', 'High condensing pressure (suciedad torre)', 'MECHANICAL'),
            ('FM-CHL-04', 'Sensor drift (BMS lee fuera de rango)',   'INSTRUMENTATION'),
            ('FM-AHU-01', 'Filtros saturados (ΔP elevado)',          'MECHANICAL'),
            ('FM-AHU-02', 'Correa rota o tensión incorrecta',        'MECHANICAL'),
            # Ascensores
            ('FM-ELV-01', 'Governor trip (regulador velocidad)',     'MECHANICAL'),
            ('FM-ELV-02', 'Door fault (timing cierre / sensor obstrucción)', 'ELECTRICAL'),
            ('FM-ELV-03', 'Encoder desalineado / falla VFD',         'ELECTRICAL'),
            # Generadores
            ('FM-GEN-01', 'Failure to start (batería / gobernador / combustible)', 'ELECTRICAL'),
            ('FM-GEN-02', 'Engine overheating',                      'MECHANICAL'),
            ('FM-GEN-03', 'AVR trip alternador',                     'ELECTRICAL'),
            # Sistema CI
            ('FM-CI-01',  'Bomba jockey ciclando demasiado (fuga red)', 'MECHANICAL'),
            ('FM-CI-02',  'Fail to start bomba principal (test NFPA 25)', 'ELECTRICAL'),
            # BMS
            ('FM-BMS-01', 'Pérdida comunicación BACnet',             'INSTRUMENTATION'),
        ]
        self.failure_codes = {}
        for code, desc, cat in failure_specs:
            obj, _ = FailureCode.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(description=desc, category=cat),
            )
            self.failure_codes[code] = obj

        cause_specs = [
            ('CA-WEAR-01',  'Desgaste normal'),
            ('CA-LEAK-01',  'Fuga de refrigerante o agua'),
            ('CA-DUST-01',  'Suciedad / material particulado'),
            ('CA-ELEC-01',  'Falla aislación / sobretensión'),
            ('CA-OPER-01',  'Operación fuera condiciones diseño'),
            ('CA-SOFT-01',  'Falla software / configuración BMS'),
            ('CA-BAT-01',   'Batería gastada (generador / UPS)'),
            ('CA-COM-01',   'Pérdida de comunicación red'),
        ]
        self.cause_codes = {}
        for code, desc in cause_specs:
            obj, _ = CauseCode.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(description=desc),
            )
            self.cause_codes[code] = obj

        remedy_specs = [
            ('RM-RECH-01',  'Recarga de refrigerante + caza fugas'),
            ('RM-CLN-01',   'Limpieza física (filtros, condensador, torre)'),
            ('RM-CAL-01',   'Calibración / cambio sensor'),
            ('RM-OVER-01',  'Overhaul completo'),
            ('RM-PART-01',  'Cambio repuesto'),
            ('RM-SOFT-01',  'Update software / reconfiguración BMS'),
            ('RM-LUBE-01',  'Engrase / cambio aceite'),
            ('RM-ALIGN-01', 'Alineación / ajuste mecánico'),
        ]
        self.remedy_codes = {}
        for code, desc in remedy_specs:
            obj, _ = RemedyCode.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(description=desc),
            )
            self.remedy_codes[code] = obj

    # ------------------------------------------------------------------
    # Maintenance plans típicos de FM
    # ------------------------------------------------------------------
    PLANS = [
        # (code, name, type, freq_days, equipment_codes, specialty_codes)
        ('PM-CHL-A', 'PM anual chillers',                'PM_TIME', 365,
            ['CHL-001', 'CHL-002'], ['HVAC', 'MECHANICAL']),
        ('PM-AHU-T', 'PM trimestral AHUs',               'PM_TIME', 90,
            ['AHU-001', 'AHU-002', 'AHU-003', 'AHU-004'], ['HVAC']),
        ('PM-GEN-B', 'PM bimestral generadores',         'PM_TIME', 60,
            ['GEN-001', 'GEN-002'], ['ELECTRICAL', 'MECHANICAL']),
        ('PM-ELV-M', 'PM mensual ascensores',            'PM_TIME', 30,
            ['ELV-001', 'ELV-002', 'ELV-003', 'ELV-004', 'ELV-005', 'ELV-006'],
            ['ELEVATOR']),
        ('PM-CI-M',  'PM mensual sistema CI (NFPA 25)',  'PM_TIME', 30,
            ['FCI-001', 'FCI-002', 'FCI-003'], ['FIRE_SYSTEM']),
        ('PM-BMS-S', 'PM semestral BMS',                 'PM_TIME', 180,
            ['BMS-001'], ['BMS', 'AUTOMATION']),
        # --- Planes adicionales (cobertura ampliada para demo comercial) ---
        ('PM-CHL-T', 'PM trimestral chillers',           'PM_TIME', 90,
            ['CHL-001', 'CHL-002', 'CHL-003'], ['HVAC', 'MECHANICAL']),
        ('PM-LUM-M', 'PM mensual iluminación pista',     'PM_TIME', 30,
            ['LUM-001', 'LUM-002', 'LUM-003'], ['ELECTRICAL']),
        ('PM-PAPI-T', 'PM trimestral PAPI (calibración)', 'PM_TIME', 90,
            ['PAPI-001'], ['ELECTRICAL', 'INSTRUMENTATION']),
        ('PM-CB-M',  'PM mensual cintas equipajes',      'PM_TIME', 30,
            ['CB-001', 'CB-002', 'CB-003', 'CB-004', 'CB-005', 'CB-006'],
            ['MECHANICAL', 'ELECTRICAL']),
        ('PM-FCU-S', 'PM semestral fan coils',           'PM_TIME', 180,
            ['FCU-001', 'FCU-002', 'FCU-003', 'FCU-004'], ['HVAC']),
        ('PM-DET-T', 'PM trimestral detección humo',     'PM_TIME', 90,
            ['DET-001', 'DET-002', 'DET-003', 'DET-004'], ['FIRE_SYSTEM']),
        ('PM-UPS-S', 'PM semestral UPS',                 'PM_TIME', 180,
            ['UPS-001', 'UPS-002'], ['ELECTRICAL', 'ELECTRICAL_LV']),
        ('PM-TBL-A', 'PM anual termografía tableros',    'PM_TIME', 365,
            ['TBL-001', 'TBL-002', 'BNC-001'], ['ELECTRICAL']),
        ('PM-BLR-T', 'PM trimestral calderas ACS',       'PM_TIME', 90,
            ['BLR-001', 'BLR-002'], ['HVAC', 'MECHANICAL']),
        ('PM-BMP-T', 'PM trimestral bombas presurizadoras', 'PM_TIME', 90,
            ['BMP-001', 'BMP-002', 'BMP-003'], ['MECHANICAL', 'PLUMBING']),
        ('PM-WTR-S', 'PM semestral tanques agua/efluentes', 'PM_TIME', 180,
            ['WTR-001', 'WTR-002', 'EFF-001'], ['PLUMBING']),
        ('PM-FUL-T', 'PM trimestral combustible diesel', 'PM_TIME', 90,
            ['FUL-001', 'FUL-002'], ['FIRE_SYSTEM', 'MECHANICAL']),
        ('PM-CCT-S', 'PM semestral CCTV',                'PM_TIME', 180,
            ['CCT-001', 'CCT-002', 'CCT-003'], ['ELECTRICAL_LV', 'AUTOMATION']),
        ('PM-WST-T', 'PM trimestral planta tratamiento',  'PM_TIME', 90,
            ['WST-001'], ['PLUMBING', 'MECHANICAL']),
    ]

    def _create_maintenance_plans(self):
        creator = self.users.get('planner.ccp') or self.users.get('superintendente.ccp')
        # Mapeo code → checklist (para que cada procedure tenga pasos
        # ejecutables visibles desde el perfil del técnico).
        checklists = {
            'PM-CHL-A':  self._ccp_chillers_anual_checklist(),
            'PM-AHU-T':  self._ccp_ahu_trim_checklist(),
            'PM-GEN-B':  self._ccp_gen_bim_checklist(),
            'PM-ELV-M':  self._ccp_elv_mens_checklist(),
            'PM-CI-M':   self._ccp_ci_nfpa25_checklist(),
            'PM-BMS-S':  self._ccp_bms_sem_checklist(),
            'PM-CHL-T':  self._ccp_chillers_trim_checklist(),
            'PM-LUM-M':  self._ccp_lum_pista_checklist(),
            'PM-PAPI-T': self._ccp_papi_checklist(),
            'PM-CB-M':   self._ccp_cintas_eq_checklist(),
            'PM-FCU-S':  self._ccp_fcu_checklist(),
            'PM-DET-T':  self._ccp_deteccion_humo_checklist(),
            'PM-UPS-S':  self._ccp_ups_checklist(),
            'PM-TBL-A':  self._ccp_tableros_checklist(),
            'PM-BLR-T':  self._ccp_calderas_checklist(),
            'PM-BMP-T':  self._ccp_bombas_checklist(),
            'PM-WTR-S':  self._ccp_tanques_agua_checklist(),
            'PM-FUL-T':  self._ccp_combustible_checklist(),
            'PM-CCT-S':  self._ccp_cctv_checklist(),
            'PM-WST-T':  self._ccp_planta_tratamiento_checklist(),
        }
        plan_count = 0
        checklist_items_count = 0
        for code, name, mtype, freq_days, eq_codes, specs in self.PLANS:
            plan, _ = MaintenancePlan.objects.get_or_create(
                company=self.company, code=code,
                defaults=dict(
                    name=name,
                    maintenance_type=getattr(MaintenanceType, mtype),
                    created_by=creator,
                ),
            )
            plan_count += 1
            for eq_code in eq_codes:
                eq = self.equipment.get(eq_code)
                if eq is None:
                    continue
                MaintenancePlanEquipment.objects.get_or_create(plan=plan, equipment=eq)
            # Procedure base — lookup per-tenant (company, name).
            # Si dos plans del mismo company piden el mismo proc_name,
            # se reusa la misma fila vía PlanProcedure (M2M reusable
            # post-2.A.6.c).
            procedure, _ = MaintenanceProcedure.objects.get_or_create(
                company=plan.company,
                name=f'{name} — rutina estándar',
                defaults=dict(
                    estimated_duration_minutes=120 if mtype != 'PM_TIME' else 240,
                    required_personnel_count=2,
                ),
            )
            PlanProcedure.objects.get_or_create(
                plan=plan, procedure=procedure,
                defaults={'order': 1, 'frequency_override': None},
            )
            procedure.required_specialties.set([
                self.specialties[c] for c in specs if c in self.specialties
            ])
            # Calendar trigger
            MaintenanceTrigger.objects.get_or_create(
                plan=plan,
                trigger_type=MaintenanceTrigger.TriggerType.CALENDAR,
                defaults=dict(
                    interval_days=freq_days,
                    next_due=self.now + timedelta(days=freq_days),
                ),
            )
            # ChecklistTemplate — pasos ejecutables por el técnico.
            for order, (text, step_type, options) in enumerate(checklists.get(code, []), start=1):
                ChecklistTemplate.objects.get_or_create(
                    procedure=procedure, order=order,
                    defaults=dict(
                        description=text,
                        step_type=step_type,
                        is_required=True,
                        options=options,
                    ),
                )
                checklist_items_count += 1
        self.stdout.write(
            f'  Maintenance plans: {plan_count} · checklist items: {checklist_items_count}'
        )

    # ------------------------------------------------------------------
    # Checklists CCP — pasos ejecutables que el técnico ve en su perfil
    # ------------------------------------------------------------------
    @staticmethod
    def _ccp_chillers_anual_checklist():
        return [
            ('Bloqueo LOTO eléctrico e hidráulico antes de intervención.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar carga de refrigerante (subenfriamiento y recalentamiento).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Limpieza condensador con químico aprobado + enjuague.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza evaporador y verificación incrustaciones.', ChecklistTemplate.StepType.CHECK, None),
            ('Análisis aceite compresor (acidez, humedad, partículas).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test funcional bomba primaria y verificación delta-T.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Calibración sensores BMS (temperatura suministro/retorno).', ChecklistTemplate.StepType.CHECK, None),
            ('Test de seguridades (alta presión, baja presión, flujo).', ChecklistTemplate.StepType.CHECK, None),
            ('Foto registro de la unidad post-mantenimiento.', ChecklistTemplate.StepType.PHOTO, None),
            ('Registro horas operadas y bitácora firmada.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_ahu_trim_checklist():
        return [
            ('Reemplazo de filtros (pre-filtro y filtro final).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección estado correa motor-ventilador y tensión.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza serpentín de enfriamiento y bandeja drenaje.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar amperaje motor en operación (vs nominal).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Lubricación rodamientos motor.', ChecklistTemplate.StepType.CHECK, None),
            ('Test de damper actuator (apertura/cierre completo).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación calidad de aire suministro (CO2, partículas).', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    @staticmethod
    def _ccp_gen_bim_checklist():
        return [
            ('Test de arranque automático con simulación de corte AC.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar nivel y estado del combustible diesel.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección batería arranque (voltaje y densidad electrolito).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar nivel aceite motor y refrigerante.', ChecklistTemplate.StepType.CHECK, None),
            ('Drenar agua del separador combustible/agua.', ChecklistTemplate.StepType.CHECK, None),
            ('Test de carga al 50% por 30 minutos (ensayo bajo carga).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificación tensiones generador AVR (400V ±5%).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección termográfica tablero de control y AVR.', ChecklistTemplate.StepType.CHECK, None),
            ('Registro horas operadas + foto display panel.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _ccp_elv_mens_checklist():
        return [
            ('Inspección visual cabina, paredes y luminarias.', ChecklistTemplate.StepType.CHECK, None),
            ('Test funcional botoneras de cabina y rellanos.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación operación de puertas (sensores obstrucción).', ChecklistTemplate.StepType.CHECK, None),
            ('Test gobernador de velocidad (trip mecánico).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección guías y zapatas (sin desgaste excesivo).', ChecklistTemplate.StepType.CHECK, None),
            ('Lubricación cables tracción según especificación OEM.', ChecklistTemplate.StepType.CHECK, None),
            ('Test alarma cabina y sistema comunicación intercom.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación nivelación parada en cada piso (±5 mm).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección freno electromagnético (espesor zapatas).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test funcional rescate manual (manivela / volante).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_ci_nfpa25_checklist():
        return [
            ('Inspección visual válvulas de control (posición correcta).', ChecklistTemplate.StepType.CHECK, None),
            ('Test arranque bomba principal eléctrica (sin descargar red).', ChecklistTemplate.StepType.CHECK, None),
            ('Test arranque bomba diesel (10 min en operación).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar presión sistema en reposo (jockey activa).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Drenaje punto bajo y test de flujo (drain test NFPA).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección sprinklers visibles (sin pintura ni daño).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar nivel combustible bomba diesel.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar batería arranque bomba diesel (voltaje en reposo).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Foto sistema completo + reporte NFPA 25 firmado.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _ccp_bms_sem_checklist():
        return [
            ('Verificar comunicación BACnet con todos los puntos críticos.', ChecklistTemplate.StepType.CHECK, None),
            ('Backup de configuración y exportar a almacenamiento externo.', ChecklistTemplate.StepType.CHECK, None),
            ('Calibración sensores temperatura (puntos críticos AHU/Chiller).', ChecklistTemplate.StepType.CHECK, None),
            ('Revisar registro de alarmas no resueltas en últimos 6 meses.', ChecklistTemplate.StepType.CHECK, None),
            ('Update firmware controladores (si OEM lo recomienda).', ChecklistTemplate.StepType.CHECK, None),
            ('Test de notificaciones email/SMS al supervisor.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_chillers_trim_checklist():
        return [
            ('Verificación visual de fugas (refrigerante y agua).', ChecklistTemplate.StepType.CHECK, None),
            ('Lectura presiones operación (alta y baja).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar consumo eléctrico vs nominal.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual aislamiento térmico tuberías.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza filtros del agua (antes evaporador).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_lum_pista_checklist():
        return [
            ('Inspección visual de balizas (todas encendidas).', ChecklistTemplate.StepType.CHECK, None),
            ('Test sistema regulador intensidad (5 niveles).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar tableros aislación a tierra.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Cambio de balizas falladas registradas en bitácora.', ChecklistTemplate.StepType.CHECK, None),
            ('Test conmutación a generador respaldo (tiempo respuesta).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Limpieza vidrios balizas (zona aproximación crítica).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_papi_checklist():
        return [
            ('Verificar alineación óptica con instrumento OEM.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual filtros rojo/blanco (sin decoloración).', ChecklistTemplate.StepType.CHECK, None),
            ('Test conmutación entre lámparas principal/respaldo.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar ángulo aproximación (3.0° ± 0.05° calibrado).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Limpieza ópticas con paño microfibra y solución aprobada.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_cintas_eq_checklist():
        return [
            ('Inspección visual estado de cintas (sin desgarros).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar tensión y alineación cinta.', ChecklistTemplate.StepType.CHECK, None),
            ('Lubricación rodamientos cabezal y cola.', ChecklistTemplate.StepType.CHECK, None),
            ('Test pull-cord emergencia (cuerda de paro).', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección sensor velocidad cero / atascamiento.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar funcionamiento botón paro emergencia.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza zonas de carga y descarga.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_fcu_checklist():
        return [
            ('Cambio de filtros aire.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza serpentín y bandeja condensados.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar drenaje (sin obstrucción, sifón con agua).', ChecklistTemplate.StepType.CHECK, None),
            ('Test funcional ventilador (3 velocidades).', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_deteccion_humo_checklist():
        return [
            ('Test funcional detectores humo con humo sintético.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar comunicación con central NFS.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza interior de cámaras detectoras.', ChecklistTemplate.StepType.CHECK, None),
            ('Test de sirenas y luces estroboscópicas evacuación.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar batería respaldo central (autonomía 24h).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Registro en bitácora con sello empresa certificadora.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_ups_checklist():
        return [
            ('Verificar log de eventos UPS (transferencias, alarmas).', ChecklistTemplate.StepType.CHECK, None),
            ('Test de baterías (impedancia interna por celda).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificar carga en operación vs capacidad nominal.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test de transferencia a bypass manual y de regreso.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza filtros entrada aire UPS.', ChecklistTemplate.StepType.CHECK, None),
            ('Test descarga controlada bajo carga simulada.', ChecklistTemplate.StepType.CHECK, None),
            ('Foto display panel + registro fecha próxima cambio batería.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _ccp_tableros_checklist():
        return [
            ('Termografía conexiones MT 13.2 kV (sin puntos calientes).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Termografía barras BT y derivaciones.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificación par de apriete conexiones críticas.', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza interior tableros con aspiradora ESD.', ChecklistTemplate.StepType.CHECK, None),
            ('Test funcional protecciones (selectividad si aplica).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar continuidad puesta a tierra (resistencia).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Foto IR de cada tablero post-mantenimiento.', ChecklistTemplate.StepType.PHOTO, None),
        ]

    @staticmethod
    def _ccp_calderas_checklist():
        return [
            ('Inspección visual quemador y boquilla (sin hollín).', ChecklistTemplate.StepType.CHECK, None),
            ('Análisis combustión (CO, NOx, O2 en gases).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Verificación válvula seguridad (apertura calibrada).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza filtros agua de alimentación.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar nivel y dureza agua red.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test sondas seguridad temperatura y presión.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_bombas_checklist():
        return [
            ('Inspección visual sello mecánico (sin goteo > especificación).', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación presión descarga vs curva característica.', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Lubricación rodamientos según pauta OEM.', ChecklistTemplate.StepType.CHECK, None),
            ('Test funcional protección contra marcha en seco.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar amperaje motor en operación.', ChecklistTemplate.StepType.MEASUREMENT, None),
        ]

    @staticmethod
    def _ccp_tanques_agua_checklist():
        return [
            ('Inspección visual interior (vaciado parcial si aplica).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza sedimentos del fondo del tanque.', ChecklistTemplate.StepType.CHECK, None),
            ('Test cloración y muestra para análisis bacteriológico.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar funcionamiento de boya / sensor nivel.', ChecklistTemplate.StepType.CHECK, None),
            ('Inspección estado de juntas y bridas (sin filtración).', ChecklistTemplate.StepType.CHECK, None),
            ('Reporte calidad agua firmado por laboratorio acreditado.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_combustible_checklist():
        return [
            ('Verificar nivel combustible (lectura calibrada).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual cubeto contención secundaria (sin agua/derrames).', ChecklistTemplate.StepType.CHECK, None),
            ('Test sistema bombeo (caudal y presión).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Drenaje agua decantada en fondo del tanque.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar venteos y arrestaflamas.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar señalética NFPA 704 vigente.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_cctv_checklist():
        return [
            ('Verificar grabación continua últimos 30 días en NVR.', ChecklistTemplate.StepType.CHECK, None),
            ('Test de cada cámara (encuadre, foco, iluminación).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza domos y carcasas exteriores.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificar disco duro NVR (S.M.A.R.T. status).', ChecklistTemplate.StepType.CHECK, None),
            ('Backup configuración NVR a USB cifrado.', ChecklistTemplate.StepType.CHECK, None),
        ]

    @staticmethod
    def _ccp_planta_tratamiento_checklist():
        return [
            ('Verificar parámetros agua salida (DBO, sólidos suspendidos, pH).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Inspección visual reactor biológico (espuma, color).', ChecklistTemplate.StepType.CHECK, None),
            ('Limpieza rejillas pre-tratamiento.', ChecklistTemplate.StepType.CHECK, None),
            ('Verificación sopladores (presión y caudal aire).', ChecklistTemplate.StepType.MEASUREMENT, None),
            ('Test bombas dosificadoras químicos (cloración).', ChecklistTemplate.StepType.CHECK, None),
            ('Registro en libro autoridad sanitaria con firma operador.', ChecklistTemplate.StepType.CHECK, None),
        ]
