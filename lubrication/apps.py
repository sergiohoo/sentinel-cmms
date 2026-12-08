from django.apps import AppConfig


class LubricationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'lubrication'

    def ready(self):
        import lubrication.signals  # noqa: F401

        from core.audit import register_audit_model
        from .models import OilAnalysisThreshold
        register_audit_model(OilAnalysisThreshold)
