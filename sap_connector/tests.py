from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from django.urls import reverse
from cryptography.fernet import Fernet
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from core.models import AuditLog, Company

from .encryption import decrypt_secret, encrypt_secret
from .models import SapConfiguration


TEST_KEY = Fernet.generate_key().decode()


@override_settings(SAP_FERNET_KEY=TEST_KEY)
class EncryptionHelperTests(APITestCase):
    def test_encrypt_decrypt_roundtrip(self):
        ciphertext = encrypt_secret('hunter2')
        self.assertNotEqual(ciphertext, 'hunter2')
        self.assertTrue(ciphertext)
        self.assertEqual(decrypt_secret(ciphertext), 'hunter2')

    def test_decrypt_invalid_returns_empty(self):
        self.assertEqual(decrypt_secret('not-a-valid-token'), '')

    def test_encrypt_empty_is_empty(self):
        self.assertEqual(encrypt_secret(''), '')
        self.assertEqual(decrypt_secret(''), '')


@override_settings(SAP_FERNET_KEY='')
class EncryptionMissingKeyTests(APITestCase):
    def test_missing_key_raises(self):
        with self.assertRaises(ImproperlyConfigured):
            encrypt_secret('x')


@override_settings(SAP_FERNET_KEY=TEST_KEY)
class SapConfigurationEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='SAP Test Mining', code='SAPT')
        self.user = User.objects.create_user(
            username='sap_admin',
            password='super-secret-123',
            company=self.company,
            role=User.Role.SUPERINTENDENT,
        )
        self.client.force_authenticate(self.user)

    def test_put_encrypts_password(self):
        response = self.client.put(
            reverse('sap-config'),
            {
                'base_url': 'https://sap.example.com/sap/opu/odata/sap/',
                'username': 'SAPUSER',
                'password': 'test123',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        config = SapConfiguration.objects.get(company=self.company)
        self.assertTrue(config.password_encrypted)
        self.assertNotIn('test123', config.password_encrypted)
        self.assertEqual(decrypt_secret(config.password_encrypted), 'test123')

    def test_get_does_not_expose_password(self):
        SapConfiguration.objects.create(
            company=self.company,
            base_url='https://sap.example.com/',
            password_encrypted=encrypt_secret('topsecret'),
        )
        response = self.client.get(reverse('sap-config'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('password', response.data)
        self.assertNotIn('password_encrypted', response.data)
        self.assertNotIn('client_secret', response.data)
        self.assertNotIn('client_secret_encrypted', response.data)


@override_settings(SAP_FERNET_KEY=TEST_KEY)
class SapConfigurationAuditTests(APITestCase):
    """Phase 1.A.4 — `SapConfiguration` ahora está registrado en
    core.audit.register_audit_model. Cualquier mutación deja entry
    en AuditLog. Crítico porque modifica credenciales de integración
    SAP (sensible).
    """

    def setUp(self):
        self.company = Company.objects.create(name='SAP Audit Co', code='SAPAU')
        self.user = User.objects.create_user(
            username='sap_audit_admin', password='x',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )

    def test_sap_config_create_audited(self):
        before = AuditLog.objects.filter(entity_type='SapConfiguration').count()
        SapConfiguration.objects.create(
            company=self.company,
            base_url='https://sap.example.com/',
            enabled=False,
        )
        after = AuditLog.objects.filter(entity_type='SapConfiguration').count()
        self.assertEqual(after - before, 1)
        entry = AuditLog.objects.filter(entity_type='SapConfiguration', action='CREATE').last()
        self.assertIsNotNone(entry)

    def test_sap_config_update_audited(self):
        config = SapConfiguration.objects.create(
            company=self.company,
            base_url='https://sap.example.com/',
            enabled=False,
        )
        config.enabled = True
        config.save()
        update_entry = AuditLog.objects.filter(
            entity_type='SapConfiguration', entity_id=str(config.id), action='UPDATE',
        ).last()
        self.assertIsNotNone(update_entry)
        self.assertIn('enabled', update_entry.changes)
