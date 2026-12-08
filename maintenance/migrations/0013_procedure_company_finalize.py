"""Phase 2 Bloque 2.A.6.a step 3/3 — flip MaintenanceProcedure.company to NOT NULL.

After 0012 every row has a non-null ``company``. This migration
removes the temporary nullability and locks the column down so a
future write that omits ``company`` fails at the DB layer.

The model in ``maintenance/models.py`` already declares the field
without ``null=True``; this migration aligns the schema with the
model.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0012_procedure_company_data'),
    ]

    operations = [
        migrations.AlterField(
            model_name='maintenanceprocedure',
            name='company',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='maintenance_procedures',
                to='core.company',
            ),
        ),
    ]
