from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        # Register audit signals for models owned by this app. `User` is
        # already wired from core.audit.install_audit_signals; each later
        # stage appends its own model here.
        from core.audit import register_audit_model
        from .models import CrewAssignment, Shift, UserRoleMembership
        register_audit_model(Shift)
        register_audit_model(CrewAssignment)
        register_audit_model(UserRoleMembership)
