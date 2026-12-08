"""
Elimina el tenant "Minera Demo Andina S.A." creado por el script de
onboarding demo (demo-automation/scripts/onboarding/).

Seguro para re-grabar la demo: NO toca otros tenants (p.ej. MDN del seed
ni MAD del wizard), NO toca el superusuario `admin`, y NO toca usuarios
de otros tenants. Sólo borra la empresa ANDINA y todo lo que le cuelga
por FK: división, áreas, equipos, planes, OTs, lubricación, predictivo,
scada sources, tags, alarms, readings, etc.

Simétrico a `reset_wizard_tenant` (wizard MAD).

Uso:
    python manage.py reset_demo_andina_tenant                 # borra ANDINA
    python manage.py reset_demo_andina_tenant --code ANDINA
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from core.models import Company
from lubrication.models import (
    LubricantCatalog,
    LubricationExecution,
    LubricationPoint,
)


class Command(BaseCommand):
    help = (
        'Borra el tenant "Minera Demo Andina S.A." creado por el script de '
        'onboarding demo. No toca otros tenants ni al admin de plataforma.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--code',
            default='ANDINA',
            help='Código de la empresa a borrar (default: ANDINA).',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        code = options['code']
        company = Company.objects.filter(code=code).first()
        if company is None:
            self.stdout.write(self.style.WARNING(
                f'No existe empresa con código "{code}". Nada que borrar.'
            ))
            return

        users = list(
            User.objects.filter(company=company).values_list('username', flat=True)
        )

        # Silenciamos audit-log durante el delete (mismo patrón que
        # reset_wizard_tenant + seed_chancado_demo._reset).
        from core import audit as _audit
        saved_write = _audit._write_entry
        _audit._write_entry = lambda *a, **kw: None
        try:
            # PROTECTs de lubrication: borrar antes de la empresa.
            LubricationExecution.objects.filter(
                point__equipment__area__division__company=company,
            ).delete()
            LubricationPoint.objects.filter(
                equipment__area__division__company=company,
            ).delete()
            LubricantCatalog.objects.filter(company=company).delete()

            # SCADA (Etapa F) — cascade a Company post-0008, pero por
            # robustez explícita borramos en orden de dependencia. Así
            # también detectamos migraciones pendientes temprano.
            from predictive.models import (
                ScadaAlarmConfig,
                ScadaReading,
                ScadaSourceSystem,
                ScadaTag,
            )
            ScadaReading.objects.filter(equipment__area__division__company=company).delete()
            ScadaAlarmConfig.objects.filter(equipment__area__division__company=company).delete()
            ScadaTag.objects.filter(company=company).delete()
            ScadaSourceSystem.objects.filter(company=company).delete()

            company.delete()
        finally:
            _audit._write_entry = saved_write

        self.stdout.write(self.style.SUCCESS(
            f'Tenant "{code}" eliminado. {len(users)} usuario(s) borrado(s): '
            f'{", ".join(users) if users else "(ninguno)"}'
        ))
