from django.db import migrations, models


def backfill_range_bounds(apps, schema_editor):
    """For any existing RANGE point, copy scalar warning/critical into the
    high-side bounds so legacy rows keep firing alerts. No-op if seed data
    uses only UPPER (the current state)."""
    MeasurementPoint = apps.get_model('predictive', 'MeasurementPoint')
    for mp in MeasurementPoint.objects.filter(alarm_type='RANGE'):
        dirty = False
        if mp.warning_high is None and mp.warning_value is not None:
            mp.warning_high = mp.warning_value
            dirty = True
        if mp.critical_high is None and mp.critical_value is not None:
            mp.critical_high = mp.critical_value
            dirty = True
        if dirty:
            mp.save(update_fields=['warning_high', 'critical_high'])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('predictive', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='measurementpoint',
            name='warning_low',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='measurementpoint',
            name='warning_high',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='measurementpoint',
            name='critical_low',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='measurementpoint',
            name='critical_high',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.RunPython(backfill_range_bounds, noop_reverse),
    ]
