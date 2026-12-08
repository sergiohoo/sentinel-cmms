"""1.C.2 step 2/3 — replicate Specialty per company and rewire links.

Pre-state (after 0009): each `Specialty` row is global (`company IS NULL`)
and stores its machine code in `code`. `name` is blank.

Strategy:
  1. Capture every existing global row.
  2. For each Company, create one Specialty(company=co, code=<old.code>,
     name=<display_label>) per old code. Idempotent via get_or_create.
  3. Walk every M2M / FK link pointing to the global row and rewire it
     to the matching per-company row (using the related object's
     company_id as the scope key).
  4. Hard-delete the original global rows.

If the table is empty (fresh DB), the migration is a noop.
"""
from __future__ import annotations

from django.db import migrations


# Display labels for the trades that historically lived in the
# `Specialty.Name` TextChoices enum. New tenants seed these (and any
# vertical-specific extras) via `seed_default_specialties`.
_LEGACY_LABELS = {
    'MECHANICAL': 'Mecánico',
    'ELECTRICAL': 'Eléctrico',
    'INSTRUMENTATION': 'Instrumentación',
    'HYDRAULIC': 'Hidráulico',
    'WELDING': 'Soldadura',
    'CIVIL': 'Civil',
    'GENERAL': 'General',
}


def replicate_per_company(apps, schema_editor):
    Specialty = apps.get_model('accounts', 'Specialty')
    Company = apps.get_model('core', 'Company')
    User = apps.get_model('accounts', 'User')
    LubricationRoute = apps.get_model('lubrication', 'LubricationRoute')
    MaintenanceProcedure = apps.get_model('maintenance', 'MaintenanceProcedure')

    legacy_rows = list(Specialty.objects.filter(company__isnull=True))
    if not legacy_rows:
        return

    legacy_by_id = {r.id: r for r in legacy_rows}

    # 1) Replicate per company.
    # `code_to_company_specialty[(company_id, code)] -> Specialty`
    code_to_company_specialty: dict[tuple, object] = {}
    for company in Company.objects.all():
        for legacy in legacy_rows:
            code = legacy.code or ''
            if not code:
                continue
            label = _LEGACY_LABELS.get(code, code.title().replace('_', ' '))
            new_specialty, _ = Specialty.objects.get_or_create(
                company=company,
                code=code,
                defaults={'name': label, 'description': legacy.description or ''},
            )
            # Backfill display label if the row already existed without one.
            if not new_specialty.name:
                new_specialty.name = label
                new_specialty.save(update_fields=['name'])
            code_to_company_specialty[(company.id, code)] = new_specialty

    def lookup(company_id, legacy_id):
        legacy = legacy_by_id.get(legacy_id)
        if legacy is None or not company_id:
            return None
        return code_to_company_specialty.get((company_id, legacy.code))

    # 2) Rewire User.specialties (M2M).
    UserSpecialtyM2M = User.specialties.through
    for link in UserSpecialtyM2M.objects.all():
        user = User.objects.filter(pk=link.user_id).only('company_id').first()
        if user is None:
            link.delete()
            continue
        new_spec = lookup(user.company_id, link.specialty_id)
        if new_spec is None:
            link.delete()
            continue
        UserSpecialtyM2M.objects.get_or_create(
            user_id=link.user_id, specialty_id=new_spec.id,
        )
        link.delete()

    # 3) Rewire MaintenanceProcedure.required_specialties (M2M).
    ProcedureSpecialtyM2M = MaintenanceProcedure.required_specialties.through
    for link in ProcedureSpecialtyM2M.objects.all():
        procedure = (
            MaintenanceProcedure.objects
            .filter(pk=link.maintenanceprocedure_id)
            .select_related('plan')
            .only('plan__company_id')
            .first()
        )
        company_id = getattr(getattr(procedure, 'plan', None), 'company_id', None) if procedure else None
        new_spec = lookup(company_id, link.specialty_id)
        if new_spec is None:
            link.delete()
            continue
        ProcedureSpecialtyM2M.objects.get_or_create(
            maintenanceprocedure_id=link.maintenanceprocedure_id,
            specialty_id=new_spec.id,
        )
        link.delete()

    # 4) Rewire LubricationRoute.assigned_specialty (FK).
    routes = LubricationRoute.objects.filter(
        assigned_specialty__isnull=False,
        assigned_specialty__company__isnull=True,
    ).select_related('division').only('id', 'assigned_specialty_id', 'division__company_id')
    for route in routes:
        company_id = route.division.company_id if route.division_id else None
        new_spec = lookup(company_id, route.assigned_specialty_id)
        if new_spec is None:
            route.assigned_specialty_id = None
        else:
            route.assigned_specialty_id = new_spec.id
        route.save(update_fields=['assigned_specialty_id'])

    # 5) Delete original global rows.
    Specialty.objects.filter(company__isnull=True).delete()


def reverse_replicate(apps, schema_editor):
    # Best-effort reverse: collapse per-company rows back to global rows
    # keyed by code. Data is partially lossy (per-company `description`
    # tweaks merge into the first row for that code), so this is intended
    # for dev rollback only.
    Specialty = apps.get_model('accounts', 'Specialty')
    User = apps.get_model('accounts', 'User')
    LubricationRoute = apps.get_model('lubrication', 'LubricationRoute')
    MaintenanceProcedure = apps.get_model('maintenance', 'MaintenanceProcedure')

    code_to_global: dict[str, object] = {}
    for spec in Specialty.objects.exclude(company__isnull=True):
        if spec.code in code_to_global:
            continue
        global_row = Specialty.objects.create(
            company=None, code=spec.code, name=spec.name,
            description=spec.description or None,
        )
        code_to_global[spec.code] = global_row

    UserSpecialtyM2M = User.specialties.through
    for link in UserSpecialtyM2M.objects.all():
        spec = Specialty.objects.filter(pk=link.specialty_id).first()
        if spec is None or spec.company_id is None:
            continue
        global_row = code_to_global.get(spec.code)
        if global_row is None:
            continue
        UserSpecialtyM2M.objects.get_or_create(
            user_id=link.user_id, specialty_id=global_row.id,
        )
        link.delete()

    ProcedureSpecialtyM2M = MaintenanceProcedure.required_specialties.through
    for link in ProcedureSpecialtyM2M.objects.all():
        spec = Specialty.objects.filter(pk=link.specialty_id).first()
        if spec is None or spec.company_id is None:
            continue
        global_row = code_to_global.get(spec.code)
        if global_row is None:
            continue
        ProcedureSpecialtyM2M.objects.get_or_create(
            maintenanceprocedure_id=link.maintenanceprocedure_id,
            specialty_id=global_row.id,
        )
        link.delete()

    for route in LubricationRoute.objects.filter(assigned_specialty__isnull=False):
        spec = Specialty.objects.filter(pk=route.assigned_specialty_id).first()
        if spec is None or spec.company_id is None:
            continue
        global_row = code_to_global.get(spec.code)
        if global_row is None:
            continue
        route.assigned_specialty_id = global_row.id
        route.save(update_fields=['assigned_specialty_id'])

    Specialty.objects.exclude(company__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0009_specialty_per_company_schema'),
        ('core', '0008_add_facility_management_profile'),
        ('lubrication', '0002_unique_code_per_tenant'),
        ('maintenance', '0008_unique_code_per_tenant'),
    ]

    operations = [
        migrations.RunPython(replicate_per_company, reverse_replicate),
    ]
