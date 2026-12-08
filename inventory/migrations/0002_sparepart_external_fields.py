from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='sparepart',
            name='external_id',
            field=models.CharField(blank=True, db_index=True, max_length=80, null=True),
        ),
        migrations.AddField(
            model_name='sparepart',
            name='sku_erp',
            field=models.CharField(blank=True, db_index=True, max_length=80, null=True),
        ),
    ]
