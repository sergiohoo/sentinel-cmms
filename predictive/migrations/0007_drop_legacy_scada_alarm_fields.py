"""Stage F — SCADA catalogs (Part 3: drop legacy CharFields).

After 0006 backfilled `scada_tag` / `unit_of_measure`, the legacy
`unit` and `source_system` fields on ScadaAlarmConfig become redundant:
the serializer exposes their values derived from scada_tag. Removing
them prevents future writes from bypassing the catalog.

The DB column for `scada_tag` stays nullable — enforcement happens at
the serializer level (simpler forward-compat path if a future migration
ever needs a two-phase backfill again).
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('predictive', '0006_migrate_scada_alarm_to_catalogs'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='scadaalarmconfig',
            name='unit',
        ),
        migrations.RemoveField(
            model_name='scadaalarmconfig',
            name='source_system',
        ),
    ]
