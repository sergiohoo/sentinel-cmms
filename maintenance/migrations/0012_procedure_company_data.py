"""Phase 2 Bloque 2.A.6.a step 2/3 — backfill MaintenanceProcedure.company.

Pre-state (after 0011): every existing procedure has ``company=NULL``.
``MaintenanceProcedure.plan`` is still NOT NULL at the DB level (it
remains until 2.A.6.c), so every row has a valid plan whose
``company`` is the authoritative source.

Strategy: iterate procedures with ``company__isnull=True``, copy
``plan.company_id`` into ``company_id``, and persist via
``save(update_fields=['company'])``. The historical model used here
does NOT carry the live ``save()`` shim added in 2.A.6.a — Django
freezes the model state at this migration's point in history, so the
backfill is explicit.

Defensive abort: if any procedure has ``plan_id=NULL`` (a state the
current schema does not allow but a future schema change might), the
migration aborts with a clear ``RuntimeError`` listing the offending
``id`` values so the operator can repair before re-running.
"""
from django.db import migrations


def backfill_company(apps, schema_editor):
    MaintenanceProcedure = apps.get_model('maintenance', 'MaintenanceProcedure')

    orphan_ids = list(
        MaintenanceProcedure.objects
        .filter(plan__isnull=True)
        .values_list('id', flat=True)
    )
    if orphan_ids:
        formatted = ', '.join(str(pid) for pid in orphan_ids)
        raise RuntimeError(
            f'[0012_procedure_company_data] {len(orphan_ids)} procedures '
            f'tienen plan_id=NULL y no se puede inferir company. IDs: '
            f'{formatted}. Reparar antes de continuar con la migración.'
        )

    qs = (
        MaintenanceProcedure.objects
        .select_related('plan')
        .filter(company__isnull=True)
    )
    updated = 0
    for procedure in qs.iterator():
        procedure.company_id = procedure.plan.company_id
        procedure.save(update_fields=['company'])
        updated += 1

    print(
        f'[0012_procedure_company_data] backfill completado: '
        f'{updated} procedures actualizados.'
    )


def reverse_backfill(apps, schema_editor):
    """Reverse: clear company on every procedure.

    Safe because 0011 left the column nullable. Combined with rolling
    back 0011 (RemoveField), the rollback path is deterministic.
    """
    MaintenanceProcedure = apps.get_model('maintenance', 'MaintenanceProcedure')
    MaintenanceProcedure.objects.update(company=None)


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0011_procedure_company_schema'),
    ]

    operations = [
        migrations.RunPython(backfill_company, reverse_backfill),
    ]
