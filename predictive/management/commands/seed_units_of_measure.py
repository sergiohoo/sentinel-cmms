"""Seed the global UnitOfMeasure catalog.

Idempotent by `code`. Run standalone with:

    python manage.py seed_units_of_measure

Also invoked at the top of `seed_chancado_demo` so the demo tenant has a
complete catalog to reference when the SCADA tags and alarms are created.

The list below is intentionally broad — it covers the ISO 80000 / SI base
and the everyday mining-maintenance extensions (mm/s for ISO 10816, bar
for hydraulic oil, cSt for lubricant viscosity, etc.). PLATFORM_ADMIN can
add further units from the UI afterwards.
"""
from django.core.management.base import BaseCommand

from predictive.models import UnitOfMeasure

Category = UnitOfMeasure.Category


# (code, symbol, name, category)
UNIT_CATALOG = [
    # Temperature
    ('deg_c', '°C', 'Grados Celsius', Category.TEMPERATURE),
    ('deg_f', '°F', 'Grados Fahrenheit', Category.TEMPERATURE),
    ('kelvin', 'K', 'Kelvin', Category.TEMPERATURE),

    # Pressure
    ('pascal', 'Pa', 'Pascal', Category.PRESSURE),
    ('kpa', 'kPa', 'Kilopascal', Category.PRESSURE),
    ('mpa', 'MPa', 'Megapascal', Category.PRESSURE),
    ('bar', 'bar', 'Bar', Category.PRESSURE),
    ('mbar', 'mbar', 'Milibar', Category.PRESSURE),
    ('psi', 'psi', 'Libra fuerza por pulgada cuadrada', Category.PRESSURE),
    ('atm', 'atm', 'Atmósfera estándar', Category.PRESSURE),
    ('mmhg', 'mmHg', 'Milímetros de mercurio', Category.PRESSURE),

    # Vibration
    ('mm_s', 'mm/s', 'Milímetros por segundo (ISO 10816 RMS)', Category.VIBRATION),
    ('mm_s2', 'mm/s²', 'Milímetros por segundo cuadrado', Category.VIBRATION),
    ('um', 'µm', 'Micrómetros (desplazamiento)', Category.VIBRATION),
    ('g_accel', 'g', 'Aceleración g', Category.VIBRATION),
    ('ips', 'in/s', 'Pulgadas por segundo', Category.VIBRATION),

    # Flow
    ('l_min', 'L/min', 'Litros por minuto', Category.FLOW),
    ('l_s', 'L/s', 'Litros por segundo', Category.FLOW),
    ('m3_h', 'm³/h', 'Metros cúbicos por hora', Category.FLOW),
    ('m3_s', 'm³/s', 'Metros cúbicos por segundo', Category.FLOW),
    ('t_h', 't/h', 'Toneladas por hora', Category.FLOW),
    ('gpm', 'gpm', 'Galones por minuto', Category.FLOW),

    # Level
    ('m_level', 'm', 'Metros (nivel)', Category.LEVEL),
    ('mm_level', 'mm', 'Milímetros (nivel)', Category.LEVEL),
    ('ft_level', 'ft', 'Pies (nivel)', Category.LEVEL),

    # Electric current
    ('ampere', 'A', 'Ampere', Category.CURRENT),
    ('milliampere', 'mA', 'Miliampere', Category.CURRENT),

    # Voltage
    ('volt', 'V', 'Volt', Category.VOLTAGE),
    ('millivolt', 'mV', 'Milivolt', Category.VOLTAGE),
    ('kvolt', 'kV', 'Kilovolt', Category.VOLTAGE),

    # Power
    ('watt', 'W', 'Watt', Category.POWER),
    ('kwatt', 'kW', 'Kilowatt', Category.POWER),
    ('mwatt', 'MW', 'Megawatt', Category.POWER),
    ('hp', 'hp', 'Caballo de fuerza mecánico', Category.POWER),

    # Rotational speed
    ('rpm', 'rpm', 'Revoluciones por minuto', Category.ROTATIONAL_SPEED),
    ('rad_s', 'rad/s', 'Radianes por segundo', Category.ROTATIONAL_SPEED),

    # Frequency
    ('hertz', 'Hz', 'Hertz', Category.FREQUENCY),
    ('khertz', 'kHz', 'Kilohertz', Category.FREQUENCY),

    # Length
    ('mm', 'mm', 'Milímetro', Category.LENGTH),
    ('cm', 'cm', 'Centímetro', Category.LENGTH),
    ('m', 'm', 'Metro', Category.LENGTH),
    ('km', 'km', 'Kilómetro', Category.LENGTH),
    ('inch', 'in', 'Pulgada', Category.LENGTH),

    # Mass
    ('gram', 'g', 'Gramo', Category.MASS),
    ('kg', 'kg', 'Kilogramo', Category.MASS),
    ('tonne', 't', 'Tonelada métrica', Category.MASS),
    ('lb', 'lb', 'Libra', Category.MASS),

    # Time
    ('second', 's', 'Segundo', Category.TIME),
    ('minute', 'min', 'Minuto', Category.TIME),
    ('hour', 'h', 'Hora', Category.TIME),
    ('day', 'd', 'Día', Category.TIME),

    # Energy
    ('joule', 'J', 'Joule', Category.ENERGY),
    ('kjoule', 'kJ', 'Kilojoule', Category.ENERGY),
    ('kwh', 'kWh', 'Kilowatt-hora', Category.ENERGY),

    # Density
    ('kg_m3', 'kg/m³', 'Kilogramo por metro cúbico', Category.DENSITY),
    ('g_cm3', 'g/cm³', 'Gramo por centímetro cúbico', Category.DENSITY),

    # Viscosity
    ('cst', 'cSt', 'Centistokes (viscosidad cinemática)', Category.VISCOSITY),
    ('cp_visc', 'cP', 'Centipoise (viscosidad dinámica)', Category.VISCOSITY),
    ('sus', 'SUS', 'Saybolt Universal Seconds', Category.VISCOSITY),

    # Concentration
    ('ppm', 'ppm', 'Partes por millón', Category.CONCENTRATION),
    ('ppb', 'ppb', 'Partes por billón', Category.CONCENTRATION),
    ('mg_l', 'mg/L', 'Miligramos por litro', Category.CONCENTRATION),

    # Angle
    ('degree', '°', 'Grado sexagesimal', Category.ANGLE),
    ('radian', 'rad', 'Radián', Category.ANGLE),

    # Percentage / dimensionless
    ('percent', '%', 'Porcentaje', Category.PERCENTAGE),
    ('count', '—', 'Adimensional / conteo', Category.DIMENSIONLESS),
]


class Command(BaseCommand):
    help = 'Seed the global UnitOfMeasure catalog (idempotent).'

    def handle(self, *args, **options):
        created = 0
        updated = 0
        for code, symbol, name, category in UNIT_CATALOG:
            obj, was_created = UnitOfMeasure.objects.get_or_create(
                code=code,
                defaults={
                    'symbol': symbol,
                    'name': name,
                    'category': category,
                    'is_active': True,
                },
            )
            if was_created:
                created += 1
                continue
            # Refresh metadata if it drifted (seed is the source of truth).
            fields = []
            if obj.symbol != symbol:
                obj.symbol = symbol
                fields.append('symbol')
            if obj.name != name:
                obj.name = name
                fields.append('name')
            if obj.category != category:
                obj.category = category
                fields.append('category')
            if fields:
                obj.save(update_fields=fields)
                updated += 1
        self.stdout.write(self.style.SUCCESS(
            f'UnitOfMeasure seed: {created} created, {updated} updated, '
            f'{len(UNIT_CATALOG)} total in catalog.',
        ))
