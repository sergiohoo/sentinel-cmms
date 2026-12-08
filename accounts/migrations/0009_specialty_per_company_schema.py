"""1.C.2 step 1/3 — Specialty schema additions.

Renames the existing `name` field (which stored the machine code, e.g.
'MECHANICAL') to `code`, then introduces a new `name` field for the
display label and a nullable `company` FK. The next migration
(`0010_specialty_per_company_data`) backfills per-company rows and
rewires `User.specialties`, `MaintenanceProcedure.required_specialties`
and `LubricationRoute.assigned_specialty`. The third migration
(`0011_specialty_per_company_finalize`) makes `company` non-null and
adds `unique_together = (company, code)`.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0008_userrolemembership_data'),
        ('core', '0008_add_facility_management_profile'),
    ]

    operations = [
        # 1) Drop choices from Specialty.name (it became free text once we
        #    moved away from the global enum).
        migrations.AlterField(
            model_name='specialty',
            name='name',
            field=models.CharField(max_length=100),
        ),
        # 2) Rename `name` → `code`. Existing rows already store machine
        #    codes ('MECHANICAL', 'ELECTRICAL', …) so the rename is
        #    semantically lossless.
        migrations.RenameField(
            model_name='specialty',
            old_name='name',
            new_name='code',
        ),
        # 3) Re-introduce `name` as the human-readable label, blank for
        #    now — backfilled in 0010.
        migrations.AddField(
            model_name='specialty',
            name='name',
            field=models.CharField(default='', max_length=100),
            preserve_default=False,
        ),
        # 4) Nullable company FK for the per-company catalog. The data
        #    migration replicates each global row per Company and rewires
        #    relationships before the next schema migration enforces NOT NULL.
        migrations.AddField(
            model_name='specialty',
            name='company',
            field=models.ForeignKey(
                null=True, blank=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='specialties',
                to='core.company',
            ),
        ),
        # Tighten code length to match the rest of the codebase.
        migrations.AlterField(
            model_name='specialty',
            name='code',
            field=models.CharField(max_length=30),
        ),
    ]
