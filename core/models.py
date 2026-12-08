import uuid

from django.conf import settings
from django.db import models


class Company(models.Model):
    class Industry(models.TextChoices):
        MINING = 'MINING', 'Mining'
        ENERGY = 'ENERGY', 'Energy'
        MANUFACTURING = 'MANUFACTURING', 'Manufacturing'
        CONSTRUCTION = 'CONSTRUCTION', 'Construction'
        WATER_SANITATION = 'WATER_SANITATION', 'Water & Sanitation'
        OTHER = 'OTHER', 'Other'

    class IndustryProfile(models.TextChoices):
        """Vertical-specific UI/KPI profile.

        Drives which dashboard widgets, vocabulary and default KPIs the
        frontend should render. Each profile maps to a specific operational
        context within an industry (e.g. a mining company can run a crushing,
        grinding or general profile depending on the plant).
        """
        MINING_CRUSHING = 'MINING_CRUSHING', 'Mining - Crushing plant'
        MINING_GRINDING = 'MINING_GRINDING', 'Mining - Grinding plant'
        MINING_GENERAL = 'MINING_GENERAL', 'Mining - General'
        WATER_UTILITY = 'WATER_UTILITY', 'Water utility - Potable + wastewater'
        FACILITY_MANAGEMENT = (
            'FACILITY_MANAGEMENT',
            'Facility management - Buildings, airports, hospitals',
        )
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, unique=True)
    industry = models.CharField(max_length=50, choices=Industry.choices, default=Industry.OTHER)
    industry_profile = models.CharField(
        max_length=30,
        choices=IndustryProfile.choices,
        default=IndustryProfile.OTHER,
        help_text='Vertical profile that determines dashboard widgets and vocabulary.',
    )
    logo = models.ImageField(upload_to='companies/logos/', null=True, blank=True)
    timezone = models.CharField(max_length=50, default='America/Santiago')
    language = models.CharField(max_length=5, default='es')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'core_company'
        verbose_name_plural = 'companies'
        ordering = ['name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class Division(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='divisions')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20)
    location_description = models.TextField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'core_division'
        unique_together = [('company', 'code')]
        ordering = ['name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class Area(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='areas')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20)
    description = models.TextField(null=True, blank=True)
    map_svg = models.TextField(null=True, blank=True)
    map_origin_x = models.FloatField(default=0)
    map_origin_y = models.FloatField(default=0)

    class Meta:
        db_table = 'core_area'
        unique_together = [('division', 'code')]
        ordering = ['name']

    def __str__(self):
        return f'{self.code} - {self.name}'


class SyncTombstone(models.Model):
    """Hard-delete record for offline clients doing delta sync.

    When a model registered via ``core.sync_tombstones.register_tombstoned_model``
    is hard-deleted, a post_delete signal records (company_id, model_name,
    object_id, deleted_at) here. The /sync/download/ endpoint reads this
    table in delta mode and returns the ids grouped by resource so the
    client can purge its IndexedDB cache before merging fresh data.

    Retention: unbounded by default. If the table grows too large, a
    management command can prune rows older than N days — hard-deletes are
    rare in this domain (soft-delete via is_active=False is preferred for
    most resources), so growth is minimal in practice.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='sync_tombstones',
        null=True, blank=True,
    )
    model_name = models.CharField(max_length=60, db_index=True)
    object_id = models.CharField(max_length=64)
    deleted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'core_sync_tombstone'
        ordering = ['-deleted_at']
        indexes = [
            models.Index(fields=['company', 'deleted_at']),
        ]

    def __str__(self):
        return f'{self.model_name}:{self.object_id} deleted @ {self.deleted_at}'


class AuditLog(models.Model):
    """Generic write-action audit log for critical entities."""

    class Action(models.TextChoices):
        CREATE = 'CREATE', 'Create'
        UPDATE = 'UPDATE', 'Update'
        DELETE = 'DELETE', 'Delete'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='audit_logs',
        null=True, blank=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='audit_actions',
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    entity_type = models.CharField(max_length=80, db_index=True)
    entity_id = models.CharField(max_length=64, db_index=True)
    entity_label = models.CharField(max_length=300, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'core_audit_log'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.action} {self.entity_type}:{self.entity_id} @ {self.created_at}'


class Alert(models.Model):
    """Cross-module alert/notification for dashboards. Created via signals."""

    class Severity(models.TextChoices):
        INFO = 'INFO', 'Info'
        WARNING = 'WARNING', 'Warning'
        ALERT = 'ALERT', 'Alert'
        CRITICAL = 'CRITICAL', 'Critical'

    class Category(models.TextChoices):
        OIL_ANALYSIS = 'OIL_ANALYSIS', 'Oil Analysis'
        PREDICTIVE = 'PREDICTIVE', 'Predictive'
        LUBRICATION = 'LUBRICATION', 'Lubrication'
        STOCK = 'STOCK', 'Stock'
        WORK_ORDER = 'WORK_ORDER', 'Work Order'
        SCADA = 'SCADA', 'SCADA'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='alerts')
    category = models.CharField(max_length=20, choices=Category.choices)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    title = models.CharField(max_length=300)
    message = models.TextField()
    source_type = models.CharField(max_length=50)
    source_id = models.UUIDField()
    equipment = models.ForeignKey(
        'assets.Equipment', on_delete=models.SET_NULL, null=True, blank=True, related_name='alerts',
    )
    is_read = models.BooleanField(default=False)
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_alerts',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_alert'
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.severity}] {self.title}'
