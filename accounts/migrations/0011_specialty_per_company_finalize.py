"""1.C.2 step 3/3 — finalize Specialty schema.

After 0010 every Specialty row has a non-null `company`. This migration
flips the FK to NOT NULL and adds the per-tenant unique constraint
`(company, code)` so two tenants can hold rows with the same code (e.g.
both have `MECHANICAL`) but a single tenant cannot duplicate it.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0010_specialty_per_company_data'),
    ]

    operations = [
        migrations.AlterField(
            model_name='specialty',
            name='company',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='specialties',
                to='core.company',
            ),
        ),
        migrations.AlterUniqueTogether(
            name='specialty',
            unique_together={('company', 'code')},
        ),
        migrations.AlterModelOptions(
            name='specialty',
            options={
                'ordering': ['company', 'code'],
                'verbose_name_plural': 'specialties',
            },
        ),
    ]
