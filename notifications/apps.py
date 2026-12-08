from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'notifications'

    def ready(self):
        # Notification is intentionally NOT registered for audit:
        # one row per WO assignment / proposal event would flood the audit log.
        # Same convention as ScadaReading (see Etapa 7/C convention).
        return
