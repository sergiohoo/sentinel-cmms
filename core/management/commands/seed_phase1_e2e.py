"""
Management command que prepara el entorno para la suite Playwright
de Phase 1.

Pasos:
    1. Corre los tres seeds demo (mining MDN, water AUS, facility CCP).
    2. Otorga a `supervisor.hvac.ccp` un UserRoleMembership PLANNER
       activo (sin valid_until) — necesario para el E2E multi-rol.

El comando es idempotente: re-ejecutarlo no rompe ni duplica datos.
Pensado para correr antes de `npx playwright test` tanto en local
como en CI (ver `.github/workflows/e2e.yml`).

Uso:
    python manage.py seed_phase1_e2e
    python manage.py seed_phase1_e2e --reset       # wipe & reseed los 3
    python manage.py seed_phase1_e2e --skip-seeds  # solo el grant
"""
from __future__ import annotations

from django.core.management import call_command
from django.core.management.base import BaseCommand

from accounts.models import User, UserRoleMembership


class Command(BaseCommand):
    help = (
        'Prepara los tres tenants demo + roles adicionales requeridos '
        'por la suite E2E Phase 1.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset', action='store_true',
            help='Pasa --reset a cada seed (wipe + reseed).',
        )
        parser.add_argument(
            '--skip-seeds', action='store_true',
            help='No corre los seeds demo, solo asegura los grants.',
        )

    def handle(self, *args, **options):
        reset = options['reset']
        skip_seeds = options['skip_seeds']

        if not skip_seeds:
            self._seed('seed_chancado_demo', reset=reset)
            self._seed('seed_sanitaria_demo', reset=reset)
            self._seed('seed_airport_demo', reset=reset)

        self._ensure_role_membership(
            username='supervisor.hvac.ccp',
            role=User.Role.PLANNER,
        )

        self.stdout.write(self.style.SUCCESS(
            'Phase 1 E2E fixtures listas.'
        ))

    def _seed(self, command_name: str, *, reset: bool):
        self.stdout.write(self.style.NOTICE(f'>>> {command_name}'))
        kwargs = {}
        if reset:
            kwargs['reset'] = True
        call_command(command_name, **kwargs)

    def _ensure_role_membership(self, *, username: str, role: str):
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            self.stdout.write(self.style.WARNING(
                f'Usuario {username} no existe; omito grant {role}.'
            ))
            return
        existing = UserRoleMembership.objects.filter(
            user=user, role=role, valid_until__isnull=True,
        ).first()
        if existing:
            self.stdout.write(
                f'  Grant {role} a {username}: ya existía ({existing.id}).'
            )
            return
        membership = UserRoleMembership.objects.create(
            user=user,
            role=role,
            notes='E2E Phase 1 fixture (multi-role)',
        )
        self.stdout.write(
            f'  Grant {role} a {username}: creado ({membership.id}).'
        )
