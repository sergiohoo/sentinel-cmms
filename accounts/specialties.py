"""Default Specialty catalogs per Company.IndustryProfile.

Centralizes the trades a tenant gets when it is first seeded. Used by:
- `seed_demo_data` / `seed_chancado_demo` / `seed_sanitaria_demo` /
  `seed_airport_demo` to seed their demo tenants.
- The `seed_default_specialties` management command for any production
  tenant that needs to be aligned with its profile catalog.

All entries are `(code, name)` tuples in español neutro for the visible
label. Adding more verticals later means appending a new key here and
documenting it in the same place.
"""
from __future__ import annotations

from typing import Iterable

from .models import Specialty


# Universal trades — present in every profile.
BASE_TRADES: tuple[tuple[str, str], ...] = (
    ('MECHANICAL', 'Mecánico'),
    ('ELECTRICAL', 'Eléctrico'),
    ('INSTRUMENTATION', 'Instrumentación'),
    ('HYDRAULIC', 'Hidráulico'),
    ('WELDING', 'Soldadura'),
    ('CIVIL', 'Civil'),
    ('GENERAL', 'General'),
)

# Profile-specific extensions. Each profile's full catalog is the union
# of `BASE_TRADES` plus its own list. Profiles not listed here only get
# the base set.
PROFILE_EXTRA_TRADES: dict[str, tuple[tuple[str, str], ...]] = {
    'FACILITY_MANAGEMENT': (
        ('HVAC', 'HVAC (climatización)'),
        ('ELEVATOR', 'Ascensores'),
        ('FIRE_SYSTEM', 'Sistema contra incendio'),
        ('BMS', 'BMS / control de edificio'),
        ('AUTOMATION', 'Automatización'),
        ('ELECTRICAL_LV', 'Eléctrico baja tensión'),
        ('PLUMBING', 'Sanitario / plomería'),
        ('GENERAL_BUILDING', 'General edificio'),
    ),
}


def trades_for_profile(profile: str | None) -> Iterable[tuple[str, str]]:
    """Return the (code, name) tuples for the given profile.

    Always yields the base trades first, then any profile-specific extras.
    Unknown profiles get only the base set.
    """
    yield from BASE_TRADES
    if profile and profile in PROFILE_EXTRA_TRADES:
        yield from PROFILE_EXTRA_TRADES[profile]


def ensure_default_specialties(company) -> dict[str, Specialty]:
    """Idempotently seed `company` with its profile's default specialties.

    Returns a `{code: Specialty}` map for callers that want to wire users
    or procedures to the catalog right after seeding.
    """
    catalog: dict[str, Specialty] = {}
    profile = getattr(company, 'industry_profile', None)
    for code, name in trades_for_profile(profile):
        obj, _ = Specialty.objects.get_or_create(
            company=company, code=code,
            defaults={'name': name},
        )
        # Backfill the display name if a prior run left it blank.
        if not obj.name:
            obj.name = name
            obj.save(update_fields=['name'])
        catalog[code] = obj
    return catalog
