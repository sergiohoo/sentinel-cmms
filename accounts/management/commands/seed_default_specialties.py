"""Seed default Specialty rows for a Company based on its industry profile.

Idempotent: re-running on a tenant that already has the catalog is a noop
(get_or_create per row). Useful for:

- Aligning a production tenant after `industry_profile` changes (e.g.
  reclassified from MINING_GENERAL to FACILITY_MANAGEMENT).
- Bulk-seeding all tenants after introducing the per-company Specialty
  shape (1.C.2).

Usage:
    python manage.py seed_default_specialties               # all tenants
    python manage.py seed_default_specialties --code AUS    # single tenant
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.specialties import ensure_default_specialties
from core.models import Company


class Command(BaseCommand):
    help = 'Seed default Specialty rows per Company.industry_profile.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--code', default=None,
            help='Restrict to a single tenant by Company.code.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        qs = Company.objects.all().order_by('name')
        if options['code']:
            qs = qs.filter(code=options['code'])
        for company in qs:
            catalog = ensure_default_specialties(company)
            self.stdout.write(
                f'  {company.code} ({company.industry_profile or "—"}): '
                f'{len(catalog)} specialties OK'
            )
        self.stdout.write(self.style.SUCCESS('Default specialties seeded.'))
