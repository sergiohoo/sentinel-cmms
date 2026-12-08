from django.apps import AppConfig


class PredictiveConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'predictive'

    def ready(self):
        import predictive.signals  # noqa: F401

        from core.audit import register_audit_model
        from .models import (
            MeasurementPoint,
            PredictiveTechnique,
            ScadaAlarmConfig,
            ScadaIngestionToken,
            ScadaSourceSystem,
            ScadaTag,
            UnitOfMeasure,
        )
        register_audit_model(MeasurementPoint)
        register_audit_model(ScadaAlarmConfig)
        register_audit_model(PredictiveTechnique)
        register_audit_model(ScadaIngestionToken)
        register_audit_model(UnitOfMeasure)
        register_audit_model(ScadaSourceSystem)
        register_audit_model(ScadaTag)
