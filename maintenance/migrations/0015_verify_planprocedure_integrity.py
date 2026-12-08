"""Phase 2 Bloque 2.A.6.c.1 — verify ``PlanProcedure`` consistency.

Guard rail (no-op cuando la DB está consistente) que precede al drop
destructivo de la FK ``MaintenanceProcedure.plan`` en 0016. Para cada
procedure con ``plan_id NOT NULL`` busca el row equivalente en
``PlanProcedure`` (M2M introducido en 2.A.1, migración 0009). Si
encuentra orphans aborta antes de tocar el schema, así nunca se
ejecuta el drop sobre datos rotos.

Procedures con ``plan_id=NULL`` no se verifican — son los standalone
nacidos en 2.A.6.b después de que la FK pasara a nullable. No tienen
PlanProcedure asociado por diseño y el drop los deja intactos.

Esta migración es idempotente y reversible (reverse no-op): puede
correrse en staging/prod como guard rail sin tocar el schema. El
backfill defensivo final corre en 0016.
"""
from django.db import migrations


def verify_planprocedure_consistency(apps, schema_editor):
    MaintenanceProcedure = apps.get_model(
        'maintenance', 'MaintenanceProcedure',
    )
    PlanProcedure = apps.get_model('maintenance', 'PlanProcedure')

    procedures_with_legacy_plan = MaintenanceProcedure.objects.filter(
        plan_id__isnull=False,
    )
    total = procedures_with_legacy_plan.count()

    orphans = []
    for procedure in procedures_with_legacy_plan.iterator():
        exists = PlanProcedure.objects.filter(
            plan_id=procedure.plan_id,
            procedure_id=procedure.id,
        ).exists()
        if not exists:
            orphans.append({
                'procedure_id': str(procedure.id),
                'procedure_name': procedure.name,
                'plan_id': str(procedure.plan_id),
            })

    if orphans:
        details = '\n'.join(
            f"  - Procedure {o['procedure_id']} "
            f"({o['procedure_name']!r}) tiene plan_id={o['plan_id']} "
            f"sin registro en PlanProcedure"
            for o in orphans
        )
        raise RuntimeError(
            f"Verificación de integridad PlanProcedure falló: "
            f"{len(orphans)} procedures con FK plan pero sin "
            f"registro M2M.\n\n{details}\n\n"
            f"La migración 0009 (introducción del M2M en 2.A.1) "
            f"debería haber backfilleado todos. Antes de continuar "
            f"con 0016, reparar manualmente o dejar que 0016 lo "
            f"backfillee defensivamente."
        )

    print(
        f"[0015] Verificación OK: {total} procedures con FK plan "
        f"verificados, todos tienen su registro PlanProcedure."
    )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('maintenance', '0014_procedure_plan_nullable'),
    ]

    operations = [
        migrations.RunPython(
            verify_planprocedure_consistency,
            reverse_noop,
        ),
    ]
