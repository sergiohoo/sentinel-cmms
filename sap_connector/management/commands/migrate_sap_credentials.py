"""One-time migration: encrypt plaintext SAP credentials with Fernet."""
from django.core.management.base import BaseCommand

from sap_connector.encryption import encrypt_secret, is_encrypted
from sap_connector.models import SapConfiguration


class Command(BaseCommand):
    help = 'One-time migration: encrypt plaintext SAP credentials with Fernet.'

    def handle(self, *args, **opts):
        migrated = 0
        for cfg in SapConfiguration.objects.all():
            changed = False
            if cfg.password_encrypted and not is_encrypted(cfg.password_encrypted):
                cfg.password_encrypted = encrypt_secret(cfg.password_encrypted)
                changed = True
                migrated += 1
            if cfg.client_secret_encrypted and not is_encrypted(cfg.client_secret_encrypted):
                cfg.client_secret_encrypted = encrypt_secret(cfg.client_secret_encrypted)
                changed = True
                migrated += 1
            if changed:
                cfg.save(update_fields=['password_encrypted', 'client_secret_encrypted'])
        self.stdout.write(self.style.SUCCESS(
            f'Migrated {migrated} credential field(s) to Fernet encryption.'
        ))
