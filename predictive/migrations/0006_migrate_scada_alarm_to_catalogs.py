"""Stage F — SCADA catalogs (Part 2: data backfill).

Converts the free-text `unit` and `source_system` fields on every
ScadaAlarmConfig into proper FKs pointing at UnitOfMeasure,
ScadaSourceSystem, and ScadaTag. The catalogs are created on demand:

* **UnitOfMeasure** (global): for every distinct `unit` symbol still in
  use, a row is created. A lookup table maps well-known symbols (°C, bar,
  mm/s, ...) to their name and Category. Unknown symbols land in
  `category=OTHER` with the symbol as name — the PLATFORM_ADMIN can
  rename them afterwards.
* **ScadaSourceSystem** (per-tenant): for every distinct (company,
  source_system) pair, a row is created with `protocol=OTHER`. Empty or
  NULL source_system collapses onto a single "LEGACY" source per tenant
  so no alarm is left orphan.
* **ScadaTag** (per-tenant): one row per (equipment, parameter) pair,
  linked to the source system and unit resolved above.

Every ScadaAlarmConfig then gets its `scada_tag` and `unit_of_measure`
set. The legacy `unit`/`source_system` columns are removed in 0007.
"""
from django.db import migrations
from django.utils.text import slugify


# Baseline known units — keyed by exact symbol string seen in seed/demo data.
# `OTHER` is used when the lookup fails (see _resolve_unit below).
KNOWN_UNITS = {
    '°C': ('deg_c', 'Grados Celsius', 'TEMPERATURE'),
    'C': ('deg_c', 'Grados Celsius', 'TEMPERATURE'),
    '°F': ('deg_f', 'Grados Fahrenheit', 'TEMPERATURE'),
    'K': ('kelvin', 'Kelvin', 'TEMPERATURE'),
    'bar': ('bar', 'Bar', 'PRESSURE'),
    'psi': ('psi', 'Libra fuerza por pulgada cuadrada', 'PRESSURE'),
    'kPa': ('kpa', 'Kilopascal', 'PRESSURE'),
    'MPa': ('mpa', 'Megapascal', 'PRESSURE'),
    'mm/s': ('mm_s', 'Milímetros por segundo (RMS)', 'VIBRATION'),
    'mm/s²': ('mm_s2', 'Milímetros por segundo cuadrado', 'VIBRATION'),
    'µm': ('um', 'Micrómetros (desplazamiento)', 'VIBRATION'),
    'um': ('um', 'Micrómetros (desplazamiento)', 'VIBRATION'),
    'g': ('g_accel', 'Aceleración g', 'VIBRATION'),
    'L/min': ('l_min', 'Litros por minuto', 'FLOW'),
    'm³/h': ('m3_h', 'Metros cúbicos por hora', 'FLOW'),
    't/h': ('t_h', 'Toneladas por hora', 'FLOW'),
    '%': ('percent', 'Porcentaje', 'PERCENTAGE'),
    'A': ('ampere', 'Ampere', 'CURRENT'),
    'V': ('volt', 'Volt', 'VOLTAGE'),
    'kV': ('kvolt', 'Kilovolt', 'VOLTAGE'),
    'W': ('watt', 'Watt', 'POWER'),
    'kW': ('kwatt', 'Kilowatt', 'POWER'),
    'MW': ('mwatt', 'Megawatt', 'POWER'),
    'rpm': ('rpm', 'Revoluciones por minuto', 'ROTATIONAL_SPEED'),
    'Hz': ('hertz', 'Hertz', 'FREQUENCY'),
    'mm': ('mm', 'Milímetro', 'LENGTH'),
    'cm': ('cm', 'Centímetro', 'LENGTH'),
    'm': ('m', 'Metro', 'LENGTH'),
    'kg': ('kg', 'Kilogramo', 'MASS'),
    't': ('tonne', 'Tonelada métrica', 'MASS'),
    's': ('second', 'Segundo', 'TIME'),
    'min': ('minute', 'Minuto', 'TIME'),
    'h': ('hour', 'Hora', 'TIME'),
}


def _resolve_unit(apps, symbol):
    """Get-or-create a UnitOfMeasure for the given symbol."""
    UnitOfMeasure = apps.get_model('predictive', 'UnitOfMeasure')
    normalized = (symbol or '').strip()
    if not normalized:
        # Dimensionless fallback — alarms without a unit still need a valid
        # FK target once 0007 promotes the column to NOT NULL on the serializer.
        normalized = '—'
    spec = KNOWN_UNITS.get(normalized)
    if spec:
        code, name, category = spec
    else:
        code = 'legacy_' + slugify(normalized) or 'legacy_unknown'
        code = code[:30]
        name = normalized
        category = 'OTHER'
    unit, _ = UnitOfMeasure.objects.get_or_create(
        code=code,
        defaults={'symbol': normalized, 'name': name, 'category': category},
    )
    return unit


def _resolve_source_system(apps, company, source_system_name):
    """Get-or-create a ScadaSourceSystem for the given (company, name)."""
    ScadaSourceSystem = apps.get_model('predictive', 'ScadaSourceSystem')
    name = (source_system_name or '').strip() or 'Legacy (no source)'
    code = slugify(name).upper().replace('-', '_')[:30] or 'LEGACY'
    source, _ = ScadaSourceSystem.objects.get_or_create(
        company=company, code=code,
        defaults={'name': name, 'protocol': 'OTHER'},
    )
    return source


def _resolve_tag(apps, company, equipment, parameter, source, unit):
    """Get-or-create a ScadaTag for (company, equipment, parameter)."""
    ScadaTag = apps.get_model('predictive', 'ScadaTag')
    tag, _ = ScadaTag.objects.get_or_create(
        company=company, equipment=equipment, tag_name=parameter,
        defaults={
            'source_system': source,
            'unit_of_measure': unit,
            'description': parameter,
            'measurement_type': 'OTHER',
        },
    )
    # If it already existed without a unit, fill it in from the alarm's data.
    if tag.unit_of_measure_id is None and unit is not None:
        tag.unit_of_measure = unit
        tag.save(update_fields=['unit_of_measure'])
    return tag


def forwards(apps, schema_editor):
    ScadaAlarmConfig = apps.get_model('predictive', 'ScadaAlarmConfig')

    alarms = ScadaAlarmConfig.objects.select_related('equipment__area__division__company').all()
    for alarm in alarms:
        company = alarm.equipment.area.division.company
        unit = _resolve_unit(apps, alarm.unit)
        source = _resolve_source_system(apps, company, alarm.source_system)
        tag = _resolve_tag(apps, company, alarm.equipment, alarm.parameter, source, unit)
        alarm.scada_tag = tag
        alarm.unit_of_measure = unit
        alarm.save(update_fields=['scada_tag', 'unit_of_measure'])


def backwards(apps, schema_editor):
    # Best-effort reverse: clear the FKs but do not delete the catalog rows
    # (the user may have added more tags/sources through the UI by then).
    ScadaAlarmConfig = apps.get_model('predictive', 'ScadaAlarmConfig')
    ScadaAlarmConfig.objects.update(scada_tag=None, unit_of_measure=None)


class Migration(migrations.Migration):

    dependencies = [
        ('predictive', '0005_scada_catalogs'),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
