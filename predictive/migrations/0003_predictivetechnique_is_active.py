from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('predictive', '0002_measurement_point_range_bounds'),
    ]

    operations = [
        migrations.AddField(
            model_name='predictivetechnique',
            name='is_active',
            field=models.BooleanField(default=True),
        ),
    ]
