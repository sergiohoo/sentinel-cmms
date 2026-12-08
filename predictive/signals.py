"""
Signals for the predictive module.
DEPRECATED: Lógica movida a services.py para evitar efectos secundarios ocultos.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import PredictiveReading

@receiver(post_save, sender=PredictiveReading)
def create_predictive_alert(sender, instance, **kwargs):
    pass
