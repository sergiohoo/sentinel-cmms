"""
Elimina un tenant creado por el wizard del demo-automation.

Seguro para re-grabar la demo: NO toca otros tenants (p.ej. MDN del seed),
NO toca el superusuario `admin` (company=None), y NO toca usuarios de otros
tenants. Sólo borra la empresa indicada y todo lo que le cuelga por FK:
división, áreas, equipos, planes, OTs, lubricación, predictivo, etc.

Uso:
    python manage.py reset_wizard_tenant                # borra MAD
    python manage.py reset_wizard_tenant --code MAD
    python manage.py reset_wizard_tenant --code ACME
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
        'Borra un tenant creado por el wizard (empresa + división + áreas + '
        'usuarios + datos). No toca otros tenants ni al admin de plataforma.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--code',
            default='MAD',
            help='Código de la empresa a borrar (default: MAD).',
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
        # seed_chancado_demo._reset: los cascades generarían rows huérfanos
        # que rompen el COMMIT con IntegrityError).
        from core import audit as _audit
        saved_write = _audit._write_entry
        _audit._write_entry = lambda *a, **kw: None
        try:
            # Algunos FKs de lubrication son PROTECT: hay que borrar esas
            # ramas antes que la empresa para que el cascade no explote.
            LubricationExecution.objects.filter(
                point__equipment__area__division__company=company,
            ).delete()
            LubricationPoint.objects.filter(
                equipment__area__division__company=company,
            ).delete()
            LubricantCatalog.objects.filter(company=company).delete()

            company.delete()
        finally:
            _audit._write_entry = saved_write

        self.stdout.write(self.style.SUCCESS(
            f'Tenant "{code}" eliminado. {len(users)} usuario(s) borrado(s): '
            f'{", ".join(users) if users else "(ninguno)"}'
        ))
