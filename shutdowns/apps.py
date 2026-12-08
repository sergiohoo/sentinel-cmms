from django.apps import AppConfig


class ShutdownsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'shutdowns'

    def ready(self):
        from core.audit import register_audit_model
        from .models import ExternalProvider
        register_audit_model(ExternalProvider)
