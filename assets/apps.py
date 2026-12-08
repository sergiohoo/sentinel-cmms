from django.apps import AppConfig


class AssetsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'assets'

    def ready(self):
        from core.audit import register_audit_model
        from core.sync_tombstones import register_tombstoned_model
        from .models import Equipment, EquipmentDocument, SystemCategory
        register_audit_model(SystemCategory)
        register_audit_model(EquipmentDocument)
        register_tombstoned_model(Equipment)
