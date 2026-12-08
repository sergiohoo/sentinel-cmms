from django.apps import AppConfig


class SapConnectorConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'sap_connector'

    def ready(self):
        from core.audit import register_audit_model

        from .models import SapConfiguration

        register_audit_model(SapConfiguration)
