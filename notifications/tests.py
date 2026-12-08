"""A1 tests for Notification — defaults + audit silence."""
from django.test import TestCase

from accounts.models import User
from core.models import AuditLog, Company

from .models import Notification


class NotificationDefaultsTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Test Co', code='TEST')
        self.user = User.objects.create_user(
            username='someuser',
            password='secret',
            company=self.company,
            role=User.Role.SUPERVISOR,
        )

    def test_defaults_unread_no_read_at(self):
        notif = Notification.objects.create(
            company=self.company,
            recipient=self.user,
            kind=Notification.Kind.WO_ASSIGNED,
            title='Assigned',
        )
        self.assertFalse(notif.is_read)
        self.assertIsNone(notif.read_at)
        self.assertEqual(notif.body, '')
        self.assertEqual(notif.link, '')

    def test_create_does_not_emit_audit_log(self):
        """Notification is high-frequency and intentionally not audited."""
        before = AuditLog.objects.filter(entity_type='Notification').count()
        Notification.objects.create(
            company=self.company,
            recipient=self.user,
            kind=Notification.Kind.WO_ASSIGNED,
            title='No audit please',
        )
        after = AuditLog.objects.filter(entity_type='Notification').count()
        self.assertEqual(before, after)

    def test_kind_choices_validated(self):
        """All Kind choices accepted, garbage rejected at full_clean."""
        notif = Notification(
            company=self.company,
            recipient=self.user,
            kind='NOT_A_KIND',
            title='x',
        )
        with self.assertRaises(Exception):
            notif.full_clean()
