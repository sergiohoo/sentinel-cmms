"""
Management command to seed the database with realistic mining demo data.
Usage: python manage.py seed_demo_data
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.demo import DEMO_PASSWORD

from accounts.models import CrewAssignment, Shift, Specialty, User
from assets.models import Component, Equipment, EquipmentMeter, MeterReading, SystemCategory
from core.models import Area, Company, Division
from inventory.models import SparePart, StockLevel, StockMovement, Warehouse
from maintenance.models import (
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    PlanProcedure,
    RemedyCode,
    WorkOrder,
    WorkOrderStatusLog,
)
from maintenance.services import create_or_replace_procedure_snapshot


class Command(BaseCommand):
    help = 'Seed database with realistic mining demo data'

    def handle(self, *args, **options):
        self.stdout.write('Seeding demo data...')
        self.now = timezone.now()

        self._create_company()
        self._create_specialties()
        self._create_divisions_and_areas()
        self._create_users()
        self._create_shifts_and_crews()
        self._create_system_categories()
        self._create_equipment()
        self._create_codes()
        self._create_maintenance_plans()
        self._create_work_orders()
        self._create_warehouses_and_inventory()

        self.stdout.write(self.style.SUCCESS('Demo data seeded successfully!'))

    # ------------------------------------------------------------------
    # Company
    # ------------------------------------------------------------------
    def _create_company(self):
        self.company, _ = Company.objects.get_or_create(
            code='MCB',
            defaults=dict(
                name='Minera Cerro Blanco SpA',
                industry=Company.Industry.MINING,
                timezone='America/Santiago',
                language='es',
            ),
        )
        self.stdout.write(f'  Company: {self.company}')

    # ------------------------------------------------------------------
    # Specialties
    # ------------------------------------------------------------------
    def _create_specialties(self):
        from accounts.specialties import ensure_default_specialties
        self.specialties = ensure_default_specialties(self.company)
        self.stdout.write(f'  Specialties: {len(self.specialties)}')

    # ------------------------------------------------------------------
    # Divisions & Areas
    # ------------------------------------------------------------------
    def _create_divisions_and_areas(self):
        div_area_map = {
            ('PC', 'Planta Concentradora', -27.3668, -70.3322): [
                ('CHP', 'Chancado Primario'),
                ('MOL', 'Molienda SAG'),
                ('FLO', 'Flotación'),
            ],
            ('MRA', 'Mina Rajo Abierto', -27.3701, -70.3290): [
                ('PIT', 'Pit Principal'),
                ('BOT', 'Botadero Norte'),
                ('TAL', 'Taller Mina'),
            ],
            ('SRV', 'Servicios Generales', -27.3650, -70.3350): [
                ('ENE', 'Subestación Eléctrica'),
                ('TCE', 'Taller Central'),
            ],
        }
        self.divisions = {}
        self.areas = {}
        for (d_code, d_name, lat, lon), area_list in div_area_map.items():
            div, _ = Division.objects.get_or_create(
                company=self.company, code=d_code,
                defaults=dict(name=d_name, latitude=Decimal(str(lat)), longitude=Decimal(str(lon))),
            )
            self.divisions[d_code] = div
            for a_code, a_name in area_list:
                area, _ = Area.objects.get_or_create(
                    division=div, code=a_code,
                    defaults=dict(name=a_name),
                )
                self.areas[a_code] = area

        self.stdout.write(f'  Divisions: {len(self.divisions)}, Areas: {len(self.areas)}')

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------
    def _create_users(self):
        self.users = {}
        user_specs = [
            # (username, first, last, role, division_code, employee_code, specialties, is_field)
            ('cmorales', 'Carlos', 'Morales', 'SUPERINTENDENT', None, 'EMP-001', [], False),
            ('jlopez', 'Juan', 'López', 'SUPERVISOR', 'PC', 'EMP-010', ['MECHANICAL'], False),
            ('mcastro', 'María', 'Castro', 'SUPERVISOR', 'MRA', 'EMP-011', ['ELECTRICAL'], False),
            ('rdiaz', 'Roberto', 'Díaz', 'SUPERVISOR', 'SRV', 'EMP-012', ['GENERAL'], False),
            ('ptorres', 'Pedro', 'Torres', 'TECHNICIAN', 'PC', 'EMP-020', ['MECHANICAL'], True),
            ('asoto', 'Ana', 'Soto', 'TECHNICIAN', 'PC', 'EMP-021', ['ELECTRICAL'], True),
            ('lgomez', 'Luis', 'Gómez', 'TECHNICIAN', 'PC', 'EMP-022', ['INSTRUMENTATION'], True),
            ('fherrera', 'Felipe', 'Herrera', 'TECHNICIAN', 'MRA', 'EMP-030', ['MECHANICAL', 'HYDRAULIC'], True),
            ('cnavarro', 'Camila', 'Navarro', 'TECHNICIAN', 'MRA', 'EMP-031', ['ELECTRICAL'], True),
            ('dmoreno', 'Diego', 'Moreno', 'TECHNICIAN', 'MRA', 'EMP-032', ['WELDING'], True),
            ('ovalencia', 'Oscar', 'Valencia', 'TECHNICIAN', 'SRV', 'EMP-040', ['ELECTRICAL'], True),
            ('kruiz', 'Karen', 'Ruiz', 'TECHNICIAN', 'SRV', 'EMP-041', ['MECHANICAL'], True),
            ('jvega', 'Jorge', 'Vega', 'TECHNICIAN', 'SRV', 'EMP-042', ['INSTRUMENTATION'], True),
        ]
        for uname, first, last, role, div_code, emp_code, specs, field in user_specs:
            user, created = User.objects.get_or_create(
                username=uname,
                defaults=dict(
                    first_name=first,
                    last_name=last,
                    email=f'{uname}@demo.example.com',
                    role=role,
                    company=self.company,
                    division=self.divisions.get(div_code),
                    employee_code=emp_code,
                    is_field_worker=field,
                ),
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
                for s in specs:
                    user.specialties.add(self.specialties[s])
            self.users[uname] = user

        self.stdout.write(f'  Users: {len(self.users)}')

    # ------------------------------------------------------------------
    # Shifts & Crews
    # ------------------------------------------------------------------
    def _create_shifts_and_crews(self):
        from datetime import time
        shift_count = 0
        for d_code, div in self.divisions.items():
            day_shift, _ = Shift.objects.get_or_create(
                division=div, name='Turno A - Día',
                defaults=dict(start_time=time(7, 0), end_time=time(19, 0), days_on=7, days_off=7),
            )
            night_shift, _ = Shift.objects.get_or_create(
                division=div, name='Turno B - Noche',
                defaults=dict(start_time=time(19, 0), end_time=time(7, 0), days_on=7, days_off=7),
            )
            shift_count += 2

            # Assign technicians to day shift under their supervisor
            supervisor = None
            for u in self.users.values():
                if u.role == 'SUPERVISOR' and u.division and u.division.code == d_code:
                    supervisor = u
                    break
            for u in self.users.values():
                if u.role == 'TECHNICIAN' and u.division and u.division.code == d_code:
                    CrewAssignment.objects.get_or_create(
                        user=u, shift=day_shift,
                        defaults=dict(supervisor=supervisor, start_date=self.now.date() - timedelta(days=90)),
                    )
        self.stdout.write(f'  Shifts: {shift_count}')

    # ------------------------------------------------------------------
    # System Categories
    # ------------------------------------------------------------------
    def _create_system_categories(self):
        cats = [
            ('SIS-ELE', 'Sistema Eléctrico'),
            ('SIS-MEC', 'Sistema Mecánico'),
            ('SIS-HID', 'Sistema Hidráulico'),
            ('SIS-NEU', 'Sistema Neumático'),
            ('SIS-INS', 'Sistema de Instrumentación'),
            ('SIS-EST', 'Sistema Estructural'),
        ]
        self.sys_categories = {}
        for code, name in cats:
            obj, _ = SystemCategory.objects.get_or_create(
                company=self.company, code=code, defaults=dict(name=name),
            )
            self.sys_categories[code] = obj
        self.stdout.write(f'  System Categories: {len(self.sys_categories)}')

    # ------------------------------------------------------------------
    # Equipment & Components & Meters
    # ------------------------------------------------------------------
    def _create_equipment(self):
        equip_data = [
            # (code, name, brand, model, area, criticality, sys_cat, serial, year_mfg, power, capacity)
            ('CH-001', 'Chancador Primario', 'Metso', 'C160', 'CHP', 'A_CRITICAL', 'SIS-MEC', 'MET-2019-001', 2019, '400 kW', '1500 ton/hr'),
            ('MS-001', 'Molino SAG 36x20', 'FLSmidth', 'SAG 36x20', 'MOL', 'A_CRITICAL', 'SIS-MEC', 'FLS-2018-003', 2018, '22000 kW', '3500 ton/hr'),
            ('CT-005', 'Correa Transportadora #5', 'Continental', 'Pipe Conveyor 2200', 'CHP', 'B_IMPORTANT', 'SIS-MEC', 'CONV-2020-012', 2020, '750 kW', '4000 ton/hr'),
            ('GD-001', 'Generador Diesel', 'Caterpillar', '3516C', 'ENE', 'A_CRITICAL', 'SIS-ELE', 'CAT-2017-008', 2017, '2500 kVA', None),
            ('BP-001', 'Bomba de Pulpa #1', 'Warman', '20/18 AH', 'MOL', 'B_IMPORTANT', 'SIS-HID', 'WAR-2021-005', 2021, '450 kW', '1200 m³/hr'),
            ('CP-001', 'Compresor de Aire', 'Atlas Copco', 'GA 250', 'TCE', 'B_IMPORTANT', 'SIS-NEU', 'ATC-2019-015', 2019, '250 kW', '42 m³/min'),
            ('TR-001', 'Transformador de Poder', 'ABB', '33/4.16kV', 'ENE', 'A_CRITICAL', 'SIS-ELE', 'ABB-2016-022', 2016, '25 MVA', None),
            ('CK-001', 'Camión Komatsu 930E #1', 'Komatsu', '930E-4', 'PIT', 'B_IMPORTANT', 'SIS-MEC', 'KOM-2020-031', 2020, '2500 HP', '290 ton'),
            ('PH-001', 'Pala Hidráulica', 'Liebherr', 'R 9800', 'PIT', 'A_CRITICAL', 'SIS-HID', 'LIE-2019-042', 2019, '4000 HP', '42 m³'),
            ('GP-001', 'Grúa Puente 50 ton', 'Demag', 'EKKE 50', 'TCE', 'B_IMPORTANT', 'SIS-MEC', 'DMG-2018-018', 2018, '75 kW', '50 ton'),
            ('CF-001', 'Celda de Flotación #1', 'Outotec', 'TankCell e300', 'FLO', 'B_IMPORTANT', 'SIS-MEC', 'OTE-2020-025', 2020, '300 kW', '300 m³'),
            ('ES-001', 'Espesador 40m', 'Eimco', 'E-CAT 40', 'FLO', 'B_IMPORTANT', 'SIS-MEC', 'EIM-2017-009', 2017, '55 kW', None),
            ('VP-001', 'Ventilador Principal', 'Howden', 'VAN 3600', 'PIT', 'A_CRITICAL', 'SIS-MEC', 'HOW-2019-033', 2019, '3600 kW', '500 m³/s'),
            ('FP-001', 'Filtro de Prensa', 'Andritz', 'SE 2500', 'FLO', 'B_IMPORTANT', 'SIS-HID', 'AND-2021-011', 2021, '110 kW', '25 ton/hr'),
            ('CK-002', 'Camión Komatsu 930E #2', 'Komatsu', '930E-4', 'PIT', 'B_IMPORTANT', 'SIS-MEC', 'KOM-2020-032', 2020, '2500 HP', '290 ton'),
        ]

        self.equipment = {}
        for code, name, brand, model, area_code, crit, sys_code, serial, year, power, cap in equip_data:
            eq, _ = Equipment.objects.get_or_create(
                code=code,
                defaults=dict(
                    area=self.areas[area_code],
                    system_category=self.sys_categories[sys_code],
                    name=name,
                    brand=brand,
                    model=model,
                    serial_number=serial,
                    manufacturer=brand,
                    year_manufactured=year,
                    year_installed=year + 1,
                    criticality=crit,
                    status=Equipment.Status.OPERATIONAL,
                    rated_power=power,
                    rated_capacity=cap,
                    qr_code=f'QR-{code}',
                ),
            )
            self.equipment[code] = eq

        self.stdout.write(f'  Equipment: {len(self.equipment)}')
        self._create_components()
        self._create_meters()

    def _create_components(self):
        comp_map = {
            'CH-001': [('CH-001-MOT', 'Motor Principal', '500 kW ABB'), ('CH-001-MAN', 'Mandíbula Fija', 'Metso C160'), ('CH-001-EXC', 'Excéntrica', None), ('CH-001-ROD', 'Rodamientos Principales', 'SKF 24060')],
            'MS-001': [('MS-001-COR', 'Corona Dentada', 'FLS SAG 36'), ('MS-001-PIN', 'Piñón de Ataque', None), ('MS-001-REV', 'Revestimientos', 'Mn Steel'), ('MS-001-MOT', 'Motor Ring', '22 MW ABB'), ('MS-001-DES', 'Descansos Principales', None)],
            'GD-001': [('GD-001-RAD', 'Radiador', 'CAT OEM'), ('GD-001-ALT', 'Alternador', 'Caterpillar SR4B'), ('GD-001-TUR', 'Turbocompresor', 'CAT'), ('GD-001-INY', 'Sistema de Inyección', None)],
            'BP-001': [('BP-001-IMP', 'Impulsor', 'Warman A05'), ('BP-001-REV', 'Revestimiento Carcasa', 'Warman A05'), ('BP-001-SEL', 'Sello Mecánico', 'John Crane')],
            'PH-001': [('PH-001-CIL', 'Cilindros Hidráulicos', 'Liebherr OEM'), ('PH-001-BOM', 'Bombas Hidráulicas', 'Rexroth'), ('PH-001-CUC', 'Cucharón', '42 m³'), ('PH-001-ORI', 'Orugas', 'Liebherr')],
            'CK-001': [('CK-001-MOT', 'Motor Diesel', 'Komatsu SDA16V160'), ('CK-001-ALT', 'Alternador de Tracción', 'GE GTA-41'), ('CK-001-NEU', 'Neumáticos', '56/80R63 Bridgestone'), ('CK-001-TOL', 'Tolva', '290 ton')],
            'TR-001': [('TR-001-BOB', 'Bobinado AT', '33 kV'), ('TR-001-BOB2', 'Bobinado BT', '4.16 kV'), ('TR-001-ACE', 'Aceite Dieléctrico', None), ('TR-001-BUC', 'Bushings AT', 'ABB GOB')],
        }
        count = 0
        for eq_code, comps in comp_map.items():
            if eq_code not in self.equipment:
                continue
            for c_code, c_name, pn in comps:
                Component.objects.get_or_create(
                    equipment=self.equipment[eq_code], code=c_code,
                    defaults=dict(name=c_name, part_number=pn),
                )
                count += 1
        self.stdout.write(f'  Components: {count}')

    def _create_meters(self):
        count = 0
        for code, eq in self.equipment.items():
            # Every equipment gets an horómetro
            base_hours = random.randint(2000, 45000)
            meter, _ = EquipmentMeter.objects.get_or_create(
                equipment=eq, name='Horómetro',
                defaults=dict(unit='hours', current_reading=base_hours, last_reading_date=self.now),
            )
            count += 1
            # Generate 6 months of readings
            reading_val = base_hours
            technicians = [u for u in self.users.values() if u.role == 'TECHNICIAN']
            for month_offset in range(6, 0, -1):
                reading_val -= random.randint(300, 700)
                if reading_val < 0:
                    reading_val = 0
                reading_date = self.now - timedelta(days=month_offset * 30)
                MeterReading.objects.get_or_create(
                    meter=meter, reading_date=reading_date,
                    defaults=dict(
                        value=max(reading_val, 0),
                        recorded_by=random.choice(technicians),
                        source='MANUAL',
                    ),
                )

            # Trucks and mobile equipment get odometer
            if code.startswith('CK') or code.startswith('PH'):
                km = random.randint(50000, 200000)
                EquipmentMeter.objects.get_or_create(
                    equipment=eq, name='Odómetro',
                    defaults=dict(unit='km', current_reading=km, last_reading_date=self.now),
                )
                count += 1

        self.stdout.write(f'  Meters: {count}')

    # ------------------------------------------------------------------
    # Failure / Cause / Remedy Codes
    # ------------------------------------------------------------------
    def _create_codes(self):
        failure_codes = [
            ('F-MEC-01', 'Falla por desgaste', 'MECHANICAL'),
            ('F-MEC-02', 'Falla por fatiga', 'MECHANICAL'),
            ('F-MEC-03', 'Rotura mecánica', 'MECHANICAL'),
            ('F-MEC-04', 'Vibración excesiva', 'MECHANICAL'),
            ('F-ELE-01', 'Cortocircuito', 'ELECTRICAL'),
            ('F-ELE-02', 'Sobrecalentamiento eléctrico', 'ELECTRICAL'),
            ('F-ELE-03', 'Falla de aislación', 'ELECTRICAL'),
            ('F-INS-01', 'Falla de sensor', 'INSTRUMENTATION'),
            ('F-INS-02', 'Descalibración', 'INSTRUMENTATION'),
            ('F-HID-01', 'Fuga hidráulica', 'MECHANICAL'),
            ('F-HID-02', 'Contaminación de aceite', 'MECHANICAL'),
            ('F-EST-01', 'Fisura estructural', 'STRUCTURAL'),
        ]
        self.failure_codes = {}
        for code, desc, cat in failure_codes:
            obj, _ = FailureCode.objects.get_or_create(
                company=self.company, code=code, defaults=dict(description=desc, category=cat),
            )
            self.failure_codes[code] = obj

        cause_codes = [
            ('C-01', 'Desgaste normal'),
            ('C-02', 'Fatiga de material'),
            ('C-03', 'Contaminación'),
            ('C-04', 'Error operacional'),
            ('C-05', 'Defecto de fabricación'),
            ('C-06', 'Mantenimiento inadecuado'),
            ('C-07', 'Sobrecarga'),
            ('C-08', 'Corrosión'),
        ]
        self.cause_codes = {}
        for code, desc in cause_codes:
            obj, _ = CauseCode.objects.get_or_create(
                company=self.company, code=code, defaults=dict(description=desc),
            )
            self.cause_codes[code] = obj

        remedy_codes = [
            ('R-01', 'Reemplazo'),
            ('R-02', 'Reparación'),
            ('R-03', 'Ajuste'),
            ('R-04', 'Limpieza'),
            ('R-05', 'Lubricación'),
            ('R-06', 'Calibración'),
            ('R-07', 'Reconstrucción'),
        ]
        self.remedy_codes = {}
        for code, desc in remedy_codes:
            obj, _ = RemedyCode.objects.get_or_create(
                company=self.company, code=code, defaults=dict(description=desc),
            )
            self.remedy_codes[code] = obj

        self.stdout.write(f'  Codes: {len(self.failure_codes)}F, {len(self.cause_codes)}C, {len(self.remedy_codes)}R')

    # ------------------------------------------------------------------
    # Maintenance Plans, Procedures, Checklists
    # ------------------------------------------------------------------
    def _create_maintenance_plans(self):
        plans_data = [
            {
                'code': 'PM-DIA-001', 'name': 'Inspección Diaria Equipos Críticos',
                'type': 'PM_TIME', 'interval_days': 1, 'tolerance_before': 0, 'tolerance_after': 1,
                'equipment': ['CH-001', 'MS-001', 'GD-001', 'PH-001', 'VP-001', 'TR-001'],
                'procedure': {
                    'name': 'Inspección Visual y Operacional Diaria',
                    'duration': 30, 'specialties': ['GENERAL'], 'ppe': ['HELMET', 'GOGGLES', 'GLOVES'],
                    'steps': [
                        ('CHECK', 'Verificar que el equipo no presenta ruidos anormales', None, None, None),
                        ('CHECK', 'Verificar que no hay fugas de aceite o lubricante', None, None, None),
                        ('CHECK', 'Verificar estado de guardas y protecciones', None, None, None),
                        ('MEASUREMENT', 'Registrar temperatura de operación', 20, 95, '°C'),
                        ('MEASUREMENT', 'Registrar nivel de vibración', 0, 4.5, 'mm/s'),
                        ('CHECK', 'Verificar indicadores de panel de control', None, None, None),
                        ('TEXT', 'Observaciones generales', None, None, None),
                    ],
                },
            },
            {
                'code': 'PM-SEM-001', 'name': 'Lubricación Semanal',
                'type': 'PM_TIME', 'interval_days': 7, 'tolerance_before': 1, 'tolerance_after': 2,
                'equipment': ['CH-001', 'MS-001', 'CT-005', 'BP-001', 'CP-001', 'GP-001', 'CF-001'],
                'procedure': {
                    'name': 'Lubricación de Puntos Programados',
                    'duration': 60, 'specialties': ['MECHANICAL'], 'ppe': ['HELMET', 'GLOVES', 'GOGGLES'],
                    'steps': [
                        ('CHECK', 'Verificar nivel de aceite del reductor', None, None, None),
                        ('CHECK', 'Engrasar rodamientos según carta de lubricación', None, None, None),
                        ('MEASUREMENT', 'Registrar presión de lubricación', 1.5, 4.0, 'bar'),
                        ('CHECK', 'Verificar estado de mangueras de lubricación', None, None, None),
                        ('CHECK', 'Limpiar puntos de engrase', None, None, None),
                        ('PHOTO', 'Foto de nivel de aceite del reductor', None, None, None),
                        ('TEXT', 'Observaciones y anomalías detectadas', None, None, None),
                    ],
                },
            },
            {
                'code': 'PM-MEN-001', 'name': 'Mantenimiento Mecánico Mensual',
                'type': 'PM_TIME', 'interval_days': 30, 'tolerance_before': 3, 'tolerance_after': 5,
                'equipment': ['CH-001', 'MS-001', 'CT-005', 'BP-001', 'CP-001'],
                'procedure': {
                    'name': 'Revisión Mecánica Completa Mensual',
                    'duration': 180, 'specialties': ['MECHANICAL'], 'ppe': ['HELMET', 'GLOVES', 'HARNESS', 'GOGGLES'],
                    'permits': ['LOCKOUT_TAGOUT'],
                    'steps': [
                        ('CHECK', 'Realizar bloqueo y etiquetado (LOTO)', None, None, None),
                        ('MEASUREMENT', 'Medir holgura de descansos', 0.05, 0.15, 'mm'),
                        ('TORQUE', 'Verificar torque de pernos de anclaje', 250, 350, 'Nm'),
                        ('MEASUREMENT', 'Medir alineación de acoplamientos', 0, 0.05, 'mm'),
                        ('CHECK', 'Inspeccionar correas de transmisión', None, None, None),
                        ('CHECK', 'Verificar estado de sellos y empaquetaduras', None, None, None),
                        ('MEASUREMENT', 'Medir vibración axial', 0, 3.5, 'mm/s'),
                        ('MEASUREMENT', 'Medir vibración radial', 0, 4.0, 'mm/s'),
                        ('PHOTO', 'Foto de estado general del equipo', None, None, None),
                        ('TEXT', 'Informe de condición', None, None, None),
                    ],
                },
            },
            {
                'code': 'PM-TRI-001', 'name': 'Mantenimiento Eléctrico Trimestral',
                'type': 'PM_TIME', 'interval_days': 90, 'tolerance_before': 7, 'tolerance_after': 7,
                'equipment': ['GD-001', 'TR-001', 'MS-001'],
                'procedure': {
                    'name': 'Revisión Eléctrica y Termografía',
                    'duration': 240, 'specialties': ['ELECTRICAL'], 'ppe': ['HELMET', 'GLOVES', 'GOGGLES'],
                    'permits': ['LOCKOUT_TAGOUT'],
                    'steps': [
                        ('CHECK', 'Verificar estado de conexiones eléctricas', None, None, None),
                        ('MEASUREMENT', 'Medir resistencia de aislación', 50, 10000, 'MΩ'),
                        ('MEASUREMENT', 'Medir temperatura de bobinados', 20, 80, '°C'),
                        ('MEASUREMENT', 'Medir corriente de operación fase R', 0, 500, 'A'),
                        ('MEASUREMENT', 'Medir corriente de operación fase S', 0, 500, 'A'),
                        ('MEASUREMENT', 'Medir corriente de operación fase T', 0, 500, 'A'),
                        ('PHOTO', 'Termografía de tablero eléctrico', None, None, None),
                        ('PHOTO', 'Termografía de motor', None, None, None),
                        ('CHECK', 'Verificar funcionamiento de protecciones', None, None, None),
                        ('TEXT', 'Informe de condición eléctrica', None, None, None),
                    ],
                },
            },
            {
                'code': 'PM-HRS-500', 'name': 'Servicio cada 500 Horas',
                'type': 'PM_USAGE', 'meter_type': 'hours', 'meter_interval': 500,
                'tolerance_before': 3, 'tolerance_after': 3,
                'equipment': ['GD-001', 'CK-001', 'CK-002', 'PH-001', 'CP-001'],
                'procedure': {
                    'name': 'Servicio de 500 Horas - Cambio de Aceite y Filtros',
                    'duration': 120, 'specialties': ['MECHANICAL'], 'ppe': ['HELMET', 'GLOVES', 'GOGGLES'],
                    'steps': [
                        ('CHECK', 'Drenar aceite de motor/reductor', None, None, None),
                        ('CHECK', 'Reemplazar filtro de aceite', None, None, None),
                        ('CHECK', 'Reemplazar filtro de combustible (si aplica)', None, None, None),
                        ('CHECK', 'Reemplazar filtro de aire', None, None, None),
                        ('MEASUREMENT', 'Llenar con aceite nuevo - Verificar nivel', None, None, None),
                        ('CHECK', 'Tomar muestra de aceite para análisis', None, None, None),
                        ('MEASUREMENT', 'Registrar lectura de horómetro', 0, 99999, 'hrs'),
                        ('PHOTO', 'Foto de muestra de aceite', None, None, None),
                        ('TEXT', 'Observaciones del servicio', None, None, None),
                    ],
                },
            },
            {
                'code': 'PM-SEM-002', 'name': 'Mantenimiento Semestral Mayor',
                'type': 'PM_TIME', 'interval_days': 180, 'tolerance_before': 7, 'tolerance_after': 14,
                'equipment': ['CH-001', 'MS-001', 'BP-001'],
                'procedure': {
                    'name': 'Overhaul Parcial Semestral',
                    'duration': 480, 'specialties': ['MECHANICAL', 'ELECTRICAL'],
                    'ppe': ['HELMET', 'GLOVES', 'HARNESS', 'GOGGLES', 'RESPIRATOR'],
                    'permits': ['LOCKOUT_TAGOUT', 'CONFINED_SPACE', 'HEIGHT'],
                    'steps': [
                        ('CHECK', 'Realizar bloqueo LOTO completo', None, None, None),
                        ('CHECK', 'Desmontar guardas y protecciones', None, None, None),
                        ('MEASUREMENT', 'Medir desgaste de revestimientos', 0, 100, 'mm'),
                        ('CHECK', 'Inspeccionar rodamientos principales', None, None, None),
                        ('TORQUE', 'Verificar torque de pernos estructurales', 500, 800, 'Nm'),
                        ('MEASUREMENT', 'Medir holgura de descansos principales', 0.02, 0.12, 'mm'),
                        ('CHECK', 'Inspeccionar sellos y empaquetaduras', None, None, None),
                        ('CHECK', 'Verificar alineación de ejes', None, None, None),
                        ('CHECK', 'Inspección de sistema de lubricación', None, None, None),
                        ('MEASUREMENT', 'Medir resistencia de aislación de motor', 50, 10000, 'MΩ'),
                        ('PHOTO', 'Fotos de componentes inspeccionados', None, None, None),
                        ('PHOTO', 'Fotos de desgaste encontrado', None, None, None),
                        ('TEXT', 'Informe detallado de overhaul', None, None, None),
                        ('SELECTION', 'Estado general del equipo post-overhaul', None, None, None),
                    ],
                },
            },
        ]

        self.plans = {}
        self.procedures = {}
        creator = self.users.get('cmorales') or list(self.users.values())[0]

        for pd in plans_data:
            plan, _ = MaintenancePlan.objects.get_or_create(
                code=pd['code'],
                defaults=dict(
                    company=self.company,
                    name=pd['name'],
                    maintenance_type=pd['type'],
                    is_active=True,
                    created_by=creator,
                ),
            )
            self.plans[pd['code']] = plan

            # Link equipment
            for eq_code in pd['equipment']:
                if eq_code in self.equipment:
                    MaintenancePlanEquipment.objects.get_or_create(
                        plan=plan, equipment=self.equipment[eq_code],
                    )

            # Trigger
            trigger_defaults = dict(
                tolerance_before=pd.get('tolerance_before', 3),
                tolerance_after=pd.get('tolerance_after', 3),
            )
            if pd['type'] in ('PM_TIME',):
                trigger_defaults['trigger_type'] = 'CALENDAR'
                trigger_defaults['interval_days'] = pd.get('interval_days', 30)
            elif pd['type'] == 'PM_USAGE':
                trigger_defaults['trigger_type'] = 'METER'
                trigger_defaults['meter_type'] = pd.get('meter_type', 'hours')
                trigger_defaults['meter_interval'] = pd.get('meter_interval', 500)
            MaintenanceTrigger.objects.get_or_create(
                plan=plan, trigger_type=trigger_defaults['trigger_type'],
                defaults=trigger_defaults,
            )

            # Procedure — lookup per-tenant (company, name).
            # M2M reusable post-2.A.6.c: si dos plans del mismo company
            # comparten proc_data['name'], se reusa la fila y se asocia
            # vía PlanProcedure.
            proc_data = pd['procedure']
            proc, _ = MaintenanceProcedure.objects.get_or_create(
                company=plan.company, name=proc_data['name'],
                defaults=dict(
                    estimated_duration_minutes=proc_data['duration'],
                    required_personnel_count=1,
                    safety_permits=proc_data.get('permits', []),
                    required_ppe=proc_data['ppe'],
                ),
            )
            PlanProcedure.objects.get_or_create(
                plan=plan, procedure=proc,
                defaults={'order': 1, 'frequency_override': None},
            )
            self.procedures[pd['code']] = proc
            for spec_name in proc_data['specialties']:
                if spec_name in self.specialties:
                    proc.required_specialties.add(self.specialties[spec_name])

            # Checklist steps
            for i, (step_type, desc, min_v, max_v, unit) in enumerate(proc_data['steps'], 1):
                options = None
                if step_type == 'SELECTION':
                    options = ['Bueno', 'Regular', 'Malo', 'Crítico']
                ChecklistTemplate.objects.get_or_create(
                    procedure=proc, order=i,
                    defaults=dict(
                        description=desc,
                        step_type=step_type,
                        min_value=min_v,
                        max_value=max_v,
                        unit=unit,
                        options=options,
                        is_required=(step_type != 'TEXT'),
                    ),
                )

        self.stdout.write(f'  Maintenance Plans: {len(self.plans)}')

    # ------------------------------------------------------------------
    # Work Orders
    # ------------------------------------------------------------------
    def _create_work_orders(self):
        if WorkOrder.objects.filter(company=self.company).exists():
            self.stdout.write('  Work Orders: already seeded, skipping')
            return

        technicians = [u for u in self.users.values() if u.role == 'TECHNICIAN']
        supervisors = [u for u in self.users.values() if u.role == 'SUPERVISOR']
        equipment_list = list(self.equipment.values())
        plan_list = list(self.plans.values())
        procedure_list = list(self.procedures.values())

        wo_counter = 0

        def make_wo(status, days_offset, eq=None, mtype=None, priority=None, plan_code=None):
            nonlocal wo_counter
            wo_counter += 1
            number = f'WO-2026-{wo_counter:06d}'

            if eq is None:
                eq = random.choice(equipment_list)
            if mtype is None:
                mtype = random.choice(['PM_TIME', 'PM_USAGE', 'CM_PLANNED'])
            if priority is None:
                priority = random.choice(['MEDIUM', 'MEDIUM', 'HIGH', 'LOW'])

            div = eq.area.division
            tech = random.choice([t for t in technicians if t.division == div] or technicians)
            sup = random.choice([s for s in supervisors if s.division == div] or supervisors)
            plan = self.plans.get(plan_code)
            proc = self.procedures.get(plan_code)

            ideal = self.now + timedelta(days=days_offset)
            window_start = ideal - timedelta(days=2)
            window_end = ideal + timedelta(days=3)

            wo = WorkOrder.objects.create(
                number=number,
                company=self.company,
                division=div,
                equipment=eq,
                plan=plan,
                procedure=proc,
                maintenance_type=mtype,
                priority=priority,
                status=status,
                title=f'{self.plans[plan_code].name if plan_code and plan_code in self.plans else mtype} - {eq.name}',
                description=f'Orden de trabajo para {eq.name} ({eq.code})',
                window_start=window_start,
                window_ideal=ideal,
                window_end=window_end,
                assigned_to=tech if status not in ('REQUESTED',) else None,
                estimated_hours=Decimal(str(random.choice([1, 2, 3, 4, 6, 8]))),
                requested_by=sup,
            )
            if proc is not None:
                create_or_replace_procedure_snapshot(
                    wo, procedure=proc, reason='Initial snapshot at seed',
                )

            # Add execution data for completed/closed
            if status in ('COMPLETED', 'CLOSED'):
                wo.started_at = ideal - timedelta(hours=random.randint(1, 4))
                wo.completed_at = ideal + timedelta(hours=random.randint(0, 2))
                wo.actual_hours = Decimal(str(random.uniform(0.5, 8.0))).quantize(Decimal('0.01'))
                wo.downtime_hours = Decimal(str(random.uniform(0, 4.0))).quantize(Decimal('0.01'))
                if status == 'CLOSED':
                    wo.closed_at = wo.completed_at + timedelta(hours=random.randint(1, 24))
                    wo.closed_by = sup
                if mtype.startswith('CM'):
                    fc_list = list(self.failure_codes.values())
                    cc_list = list(self.cause_codes.values())
                    rc_list = list(self.remedy_codes.values())
                    wo.failure_code = random.choice(fc_list)
                    wo.cause_code = random.choice(cc_list)
                    wo.remedy_code = random.choice(rc_list)
                wo.save()

                # Status logs
                transitions = [('REQUESTED', 'PLANNED'), ('PLANNED', 'SCHEDULED'),
                               ('SCHEDULED', 'IN_PROGRESS'), ('IN_PROGRESS', 'COMPLETED')]
                if status == 'CLOSED':
                    transitions.append(('COMPLETED', 'CLOSED'))
                log_time = ideal - timedelta(days=3)
                for from_s, to_s in transitions:
                    log_time += timedelta(hours=random.randint(1, 12))
                    WorkOrderStatusLog.objects.create(
                        work_order=wo, from_status=from_s, to_status=to_s,
                        changed_by=sup if to_s in ('PLANNED', 'SCHEDULED', 'CLOSED') else tech,
                        reason=None,
                    )

                # Checklist responses for completed WOs
                if proc:
                    templates = ChecklistTemplate.objects.filter(procedure=proc)
                    for tmpl in templates:
                        vals = {}
                        if tmpl.step_type == 'CHECK':
                            vals['value_check'] = True
                        elif tmpl.step_type in ('MEASUREMENT', 'TORQUE'):
                            if tmpl.min_value is not None and tmpl.max_value is not None:
                                v = Decimal(str(random.uniform(float(tmpl.min_value), float(tmpl.max_value))))
                                vals['value_numeric'] = v.quantize(Decimal('0.01'))
                                vals['is_within_spec'] = tmpl.min_value <= vals['value_numeric'] <= tmpl.max_value
                        elif tmpl.step_type == 'TEXT':
                            vals['value_text'] = 'Sin novedad'
                        elif tmpl.step_type == 'SELECTION':
                            vals['value_text'] = random.choice(tmpl.options or ['Bueno'])
                        ChecklistResponse.objects.create(
                            work_order=wo, template=tmpl,
                            completed_by=tech,
                            completed_at=wo.completed_at or self.now,
                            synced=True,
                            **vals,
                        )

            elif status == 'IN_PROGRESS':
                wo.started_at = self.now - timedelta(hours=random.randint(1, 3))
                wo.save()

            elif status == 'ON_HOLD':
                wo.started_at = self.now - timedelta(hours=random.randint(2, 6))
                wo.notes = 'En espera por falta de repuesto'
                wo.save()

            return wo

        # 40% completed/closed in last 30 days (60 WOs)
        for i in range(30):
            make_wo('CLOSED', -random.randint(1, 30), plan_code='PM-DIA-001')
        for i in range(15):
            make_wo('CLOSED', -random.randint(1, 30), plan_code='PM-SEM-001')
        for i in range(15):
            make_wo('COMPLETED', -random.randint(1, 15), plan_code='PM-MEN-001')

        # 20% scheduled for this week (30 WOs)
        for i in range(10):
            make_wo('SCHEDULED', random.randint(0, 6), plan_code='PM-DIA-001')
        for i in range(8):
            make_wo('SCHEDULED', random.randint(0, 6), plan_code='PM-SEM-001')
        for i in range(5):
            make_wo('IN_PROGRESS', 0, plan_code='PM-DIA-001')
        for i in range(7):
            make_wo('PLANNED', random.randint(0, 6), plan_code='PM-MEN-001')

        # 10% overdue (15 WOs)
        for i in range(15):
            wo = make_wo('SCHEDULED', -random.randint(1, 10), plan_code='PM-SEM-001')
            wo.window_end = self.now - timedelta(days=random.randint(1, 5))
            wo.save()

        # 15% upcoming next 2 weeks (22 WOs)
        for i in range(12):
            make_wo('PLANNED', random.randint(7, 14), plan_code='PM-MEN-001')
        for i in range(10):
            make_wo('SCHEDULED', random.randint(7, 14), plan_code='PM-HRS-500')

        # 10% recent corrective (15 WOs)
        for i in range(8):
            make_wo('CLOSED', -random.randint(1, 20), mtype='CM_PLANNED', priority='HIGH', plan_code='PM-DIA-001')
        for i in range(7):
            make_wo('REQUESTED', random.randint(-2, 2), mtype='CM_EMERGENCY', priority='CRITICAL', plan_code='PM-DIA-001')

        # 5% on hold (7 WOs)
        for i in range(7):
            make_wo('ON_HOLD', random.randint(-3, 0), plan_code='PM-HRS-500')

        self.stdout.write(f'  Work Orders: {wo_counter}')

    # ------------------------------------------------------------------
    # Warehouses & Inventory
    # ------------------------------------------------------------------
    def _create_warehouses_and_inventory(self):
        wh_data = [
            ('ALM-PC', 'Almacén Planta Concentradora', 'PC'),
            ('ALM-MRA', 'Almacén Mina', 'MRA'),
            ('ALM-SRV', 'Almacén Central', 'SRV'),
        ]
        self.warehouses = {}
        for code, name, div_code in wh_data:
            wh, _ = Warehouse.objects.get_or_create(
                division=self.divisions[div_code], code=code,
                defaults=dict(name=name),
            )
            self.warehouses[code] = wh

        spare_parts_data = [
            # (sku, part_number, name, category, unit, cost, lead_time, criticality, min, max, reorder, qty)
            ('RP-COR-001', 'CONV-2200-BELT', 'Correa transportadora 2200mm (metro)', 'Correas', 'METER', 450, 45, 'A', 50, 200, 80, 120),
            ('RP-ROD-001', 'SKF-24060-CCK30', 'Rodamiento SKF 24060 CCK30/W33', 'Rodamientos', 'UNIT', 3200, 30, 'A', 4, 12, 6, 8),
            ('RP-ROD-002', 'FAG-22328-E1', 'Rodamiento FAG 22328 E1', 'Rodamientos', 'UNIT', 2800, 30, 'A', 3, 10, 5, 6),
            ('RP-ROD-003', 'SKF-6320-2Z', 'Rodamiento SKF 6320-2Z', 'Rodamientos', 'UNIT', 450, 15, 'B', 6, 20, 10, 14),
            ('RP-FIL-001', '1R-0751', 'Filtro de aceite CAT 1R-0751', 'Filtros', 'UNIT', 35, 15, 'B', 20, 60, 30, 45),
            ('RP-FIL-002', '1R-0750', 'Filtro de combustible CAT 1R-0750', 'Filtros', 'UNIT', 28, 15, 'B', 20, 60, 30, 40),
            ('RP-FIL-003', '6I-2503', 'Filtro de aire CAT 6I-2503', 'Filtros', 'UNIT', 85, 20, 'B', 10, 30, 15, 22),
            ('RP-SEL-001', 'JC-T4200', 'Sello mecánico John Crane T4200', 'Sellos', 'UNIT', 1800, 45, 'A', 2, 8, 3, 2),
            ('RP-SEL-002', 'GP-VITON-DN150', 'Empaquetadura Viton DN150', 'Sellos', 'UNIT', 120, 20, 'B', 10, 40, 15, 25),
            ('RP-ACE-001', 'SHELL-RIM-R4X', 'Aceite Shell Rimula R4 X 15W-40 (20L)', 'Lubricantes', 'UNIT', 95, 10, 'B', 30, 100, 40, 65),
            ('RP-ACE-002', 'MOBIL-DEL-MX', 'Aceite Mobil Delvac MX 15W-40 (20L)', 'Lubricantes', 'UNIT', 88, 10, 'B', 20, 80, 30, 50),
            ('RP-ACE-003', 'SHELL-OMALA-320', 'Aceite Shell Omala S4 GX 320 (20L)', 'Lubricantes', 'UNIT', 280, 15, 'B', 10, 30, 15, 18),
            ('RP-GRA-001', 'SHELL-ALV-RL3', 'Grasa Shell Alvania RL3 (18kg)', 'Lubricantes', 'UNIT', 165, 10, 'C', 15, 50, 20, 30),
            ('RP-CRV-001', 'GATES-SPC-3550', 'Correa en V Gates SPC 3550', 'Correas', 'UNIT', 85, 20, 'B', 8, 24, 12, 16),
            ('RP-CRV-002', 'OPTIBELT-SPB-2650', 'Correa Optibelt SPB 2650', 'Correas', 'UNIT', 65, 20, 'C', 6, 20, 10, 12),
            ('RP-MHI-001', 'PARKER-SAE100-R2', 'Manguera hidráulica Parker SAE100 R2 1"', 'Hidráulica', 'METER', 32, 15, 'B', 30, 100, 40, 60),
            ('RP-MHI-002', 'PARKER-SAE100-R2-2', 'Manguera hidráulica Parker SAE100 R2 2"', 'Hidráulica', 'METER', 65, 15, 'B', 20, 60, 30, 35),
            ('RP-CON-001', 'SIEMENS-3RT1046', 'Contactor Siemens 3RT1046', 'Eléctricos', 'UNIT', 350, 25, 'B', 4, 12, 6, 8),
            ('RP-REL-001', 'SIEMENS-3RU1136', 'Relé térmico Siemens 3RU1136', 'Eléctricos', 'UNIT', 180, 25, 'B', 4, 12, 6, 7),
            ('RP-FUS-001', 'ABB-OFAF-250A', 'Fusible ABB OFAF 250A', 'Eléctricos', 'UNIT', 45, 15, 'C', 10, 30, 15, 20),
            ('RP-ROL-001', 'RULMECA-133-D530', 'Rodillo de carga 133x530mm', 'Transportadores', 'UNIT', 75, 20, 'C', 20, 80, 30, 45),
            ('RP-ROL-002', 'RULMECA-133-R530', 'Rodillo de retorno 133x530mm', 'Transportadores', 'UNIT', 55, 20, 'C', 15, 60, 25, 35),
            ('RP-POL-001', 'RULMECA-PUL-800', 'Polea motriz D800 transportador', 'Transportadores', 'UNIT', 2200, 45, 'A', 1, 4, 2, 3),
            ('RP-IMP-001', 'WARMAN-A05-IMP', 'Impulsor Warman A05 bomba 20/18', 'Bombas', 'UNIT', 4500, 60, 'A', 2, 6, 3, 4),
            ('RP-REV-001', 'WARMAN-A05-LNR', 'Revestimiento carcasa Warman A05', 'Bombas', 'UNIT', 3800, 60, 'A', 2, 6, 3, 3),
            ('RP-REV-002', 'MN-STEEL-LNR-C160', 'Revestimiento mandíbula chancador C160', 'Chancado', 'UNIT', 8500, 90, 'A', 1, 4, 2, 2),
            ('RP-NEU-001', 'BS-56/80R63', 'Neumático Bridgestone 56/80R63', 'Neumáticos', 'UNIT', 45000, 120, 'A', 2, 8, 4, 5),
            ('RP-PER-001', 'ISO-8.8-M30x120', 'Perno hex ISO 8.8 M30x120', 'Ferretería', 'UNIT', 8, 10, 'C', 50, 200, 80, 120),
            ('RP-TUE-001', 'ISO-8-M30', 'Tuerca hex ISO 8 M30', 'Ferretería', 'UNIT', 3, 10, 'C', 50, 200, 80, 150),
            ('RP-ARA-001', 'DIN125-M30', 'Arandela plana DIN125 M30', 'Ferretería', 'UNIT', 1.5, 10, 'C', 100, 400, 150, 250),
        ]

        self.spare_parts = {}
        main_wh = self.warehouses['ALM-SRV']
        tech = random.choice([u for u in self.users.values() if u.role == 'TECHNICIAN'])

        for sku, pn, name, cat, unit, cost, lt, crit, min_s, max_s, reorder, qty in spare_parts_data:
            sp, _ = SparePart.objects.get_or_create(
                sku=sku,
                defaults=dict(
                    company=self.company,
                    part_number=pn,
                    name=name,
                    category=cat,
                    unit_of_measure=unit,
                    criticality=crit,
                    unit_cost=Decimal(str(cost)),
                    lead_time_days=lt,
                ),
            )
            self.spare_parts[sku] = sp

            # Stock level
            StockLevel.objects.get_or_create(
                spare_part=sp, warehouse=main_wh,
                defaults=dict(
                    quantity_on_hand=Decimal(str(qty)),
                    min_stock=Decimal(str(min_s)),
                    max_stock=Decimal(str(max_s)),
                    reorder_point=Decimal(str(reorder)),
                    bin_location=f'{chr(65 + random.randint(0, 5))}{random.randint(1, 9)}-R{random.randint(1, 6)}-N{random.randint(1, 8)}',
                ),
            )

        # Create some low stock alerts (set qty below min for a few items)
        low_stock_skus = ['RP-SEL-001', 'RP-REV-002', 'RP-IMP-001']
        for sku in low_stock_skus:
            sl = StockLevel.objects.filter(spare_part__sku=sku, warehouse=main_wh).first()
            if sl:
                sl.quantity_on_hand = sl.min_stock - 1
                sl.save()

        self.stdout.write(f'  Warehouses: {len(self.warehouses)}, Spare Parts: {len(self.spare_parts)}')
