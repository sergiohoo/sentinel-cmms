"""Phase 2 Bloque 2.A.6.a step 1/3 — schema addition.

Adds a nullable ``company`` FK to ``MaintenanceProcedure``. The next
migration (``0012_procedure_company_data``) backfills it from
``procedure.plan.company``. The third (``0013_procedure_company_finalize``)
flips it to NOT NULL.

Why a direct ``company`` FK instead of resolving through
``PlanProcedure.plan.company``: the M2M is many-to-many and a
procedure may end up orphan from any plan (post-2.A.5 duplicate is
already an example, and post-2.A.6.c the legacy ``plan`` FK is
dropped). Multi-tenant scoping needs an authoritative answer even
for orphan procedures.

Pattern follows ``accounts/migrations/0009..0011`` (specialty
per-company).
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0010_workorder_procedure_snapshot'),
        ('core', '0008_add_facility_management_profile'),
    ]

    operations = [
        migrations.AddField(
            model_name='maintenanceprocedure',
            name='company',
            field=models.ForeignKey(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='maintenance_procedures',
                to='core.company',
            ),
        ),
    ]
