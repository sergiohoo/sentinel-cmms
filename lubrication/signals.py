"""
Signals for the lubrication module.
DEPRECATED: Lógica movida a services.py para mejor trazabilidad.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import OilAnalysisSample

@receiver(post_save, sender=OilAnalysisSample)
def create_oil_analysis_alert(sender, instance, **kwargs):
    pass
