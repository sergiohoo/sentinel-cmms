"""Phase 2 Bloque 2.A.6.c.2 — drop FK + rename M2M + Meta.ordering.

Cierre del refactor 2.A.6 (procedure ↔ plan FK → company FK + M2M
``PlanProcedure``). Este es el commit destructivo:

- Backfill defensivo idempotente: para cada procedure con
  ``plan_id NOT NULL`` que aún no tenga su PlanProcedure, lo crea
  con un ``order`` defensivo (el siguiente disponible para ese
  plan). Cubre el caso "0015 corrió antes pero alguien insertó
  datos inconsistentes en el medio" — segunda capa después del
  guard rail de 0015.
- ``RemoveField`` de ``MaintenanceProcedure.plan`` libera el
  reverse accessor ``procedures`` que ocupaba la FK reversa en
  ``MaintenancePlan``.
- ``RenameField`` mueve el M2M ``procedures_link`` →
  ``procedures`` en ``MaintenancePlan`` para que el nombre
  semánticamente correcto (``plan.procedures``) quede asignado al
  M2M definitivo. El orden importa: si renombramos ANTES del
  drop, Django levanta clash porque el reverse accessor de la FK
  legacy todavía ocupa ``procedures``.
- ``AlterModelOptions`` agrega ``ordering = ['name']`` a
  ``MaintenanceProcedure`` (deuda de [LOG-DEBUG.md] reportada en
  2.A.6.b: ``UnorderedObjectListWarning`` en endpoints paginados).

El related_name reverso ``plan_procedures`` (en
``MaintenanceProcedure``) se mantiene intacto — ``procedure
.plan_procedures.all()`` sigue devolviendo through-rows con
``order`` y ``frequency_override``, semánticamente distinto al
M2M reverso ``procedure.plans``.

Reverse direction: no-op (perder la FK ``plan`` en producción es
destructivo y no se intenta revertir; el rename y el ordering sí
podrían revertirse pero la migración ya no tiene sentido sin el
field).
"""
from django.db import migrations, models


def backfill_missing_planprocedures(apps, schema_editor):
    MaintenanceProcedure = apps.get_model(
        'maintenance', 'MaintenanceProcedure',
    )
    PlanProcedure = apps.get_model('maintenance', 'PlanProcedure')

    procedures_with_legacy_plan = MaintenanceProcedure.objects.filter(
        plan_id__isnull=False,
    )

    created_count = 0
    for procedure in procedures_with_legacy_plan.iterator():
        existing_max_order = PlanProcedure.objects.filter(
            plan_id=procedure.plan_id,
        ).aggregate(models.Max('order'))['order__max']
        next_order = (existing_max_order or 0) + 1

        _, created = PlanProcedure.objects.get_or_create(
            plan_id=procedure.plan_id,
            procedure_id=procedure.id,
            defaults={
                'order': next_order,
                'frequency_override': None,
            },
        )
        if created:
            created_count += 1

    if created_count > 0:
        print(
            f"[0016] Backfill defensivo: {created_count} "
            f"PlanProcedure creados antes del drop."
        )
    else:
        print(
            f"[0016] Backfill defensivo: 0 creados, "
            f"PlanProcedure ya consistente con FK legacy."
        )


def reverse_drop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0015_verify_planprocedure_integrity'),
    ]

    operations = [
        migrations.RunPython(
            backfill_missing_planprocedures,
            reverse_drop,
        ),
        migrations.RemoveField(
            model_name='maintenanceprocedure',
            name='plan',
        ),
        migrations.RenameField(
            model_name='maintenanceplan',
            old_name='procedures_link',
            new_name='procedures',
        ),
        migrations.AlterModelOptions(
            name='maintenanceprocedure',
            options={'ordering': ['name']},
        ),
    ]
