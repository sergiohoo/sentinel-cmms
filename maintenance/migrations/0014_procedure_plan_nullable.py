"""Phase 2 Bloque 2.A.6.b — flip ``MaintenanceProcedure.plan`` to nullable.

Drives the new create flow: POST /maintenance-procedures/ without
``plan`` in the body lands a standalone procedure (company FK is
the authoritative tenant scope from 2.A.6.a). The legacy ``plan``
FK itself is dropped entirely in 2.A.6.c (migration 0016) along
with the rename of ``procedures_link`` → ``procedures``.

Coexistence during 2.A.6.b → 2.A.6.c:
- Pre-existing rows keep their non-null plan_id.
- Duplicate flow keeps inheriting plan from the source (decision 1
  of the 2.A.6.b prompt — duplicates self-repair into PlanProcedure
  during the defensive backfill in 2.A.6.c migration 0016).
- New ``POST`` without plan creates rows with plan_id=NULL.

Reverse direction is destructive on the schema layer (NOT NULL
re-enforced) but data-safe for the rolled-back state because every
row that existed at this point in history had plan_id NOT NULL.
"""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0013_procedure_company_finalize'),
    ]

    operations = [
        migrations.AlterField(
            model_name='maintenanceprocedure',
            name='plan',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='procedures',
                to='maintenance.maintenanceplan',
            ),
        ),
    ]
