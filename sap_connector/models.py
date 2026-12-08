import uuid

from django.conf import settings
from django.db import models


class SapConfiguration(models.Model):
    """SAP connection settings per company (multi-tenant)."""

    class AuthType(models.TextChoices):
        BASIC = 'BASIC', 'Basic Auth'
        OAUTH2 = 'OAUTH2', 'OAuth 2.0'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.OneToOneField(
        'core.Company', on_delete=models.CASCADE, related_name='sap_config',
    )
    base_url = models.URLField(help_text='SAP OData gateway URL')
    auth_type = models.CharField(max_length=10, choices=AuthType.choices, default=AuthType.BASIC)
    username = models.CharField(max_length=100, blank=True)
    password_encrypted = models.TextField(blank=True, help_text='Never exposed in API responses.')
    client_id = models.CharField(max_length=200, blank=True)
    client_secret_encrypted = models.TextField(blank=True)
    sap_client = models.CharField(max_length=10, default='100', help_text='SAP mandante')
    enabled = models.BooleanField(default=False)
    dry_run = models.BooleanField(default=True)
    last_test_at = models.DateTimeField(null=True, blank=True)
    last_test_status = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sap_configuration'

    def __str__(self) -> str:
        return f'SAP config for {self.company.code} ({self.auth_type})'


class SapEntityMapping(models.Model):
    """Bidirectional mapping between Sentinel entities and SAP objects."""

    class EntityType(models.TextChoices):
        EQUIPMENT = 'EQUIPMENT', 'Equipment'
        WORK_ORDER = 'WORK_ORDER', 'Work Order'
        MATERIAL = 'MATERIAL', 'Material / Spare Part'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='sap_mappings')
    sentinel_entity_type = models.CharField(max_length=20, choices=EntityType.choices)
    sentinel_id = models.UUIDField()
    sap_id = models.CharField(max_length=80, db_index=True)
    sap_entity_type = models.CharField(max_length=80, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    data_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = 'sap_entity_mapping'
        unique_together = [('company', 'sentinel_entity_type', 'sentinel_id')]

    def __str__(self) -> str:
        return f'{self.sentinel_entity_type} {self.sentinel_id} <> SAP {self.sap_id}'


class SapSyncRun(models.Model):
    """Audit log for each SAP synchronization execution."""

    class Direction(models.TextChoices):
        PULL = 'PULL', 'Pull from SAP'
        PUSH = 'PUSH', 'Push to SAP'

    class Status(models.TextChoices):
        RUNNING = 'RUNNING', 'Running'
        SUCCESS = 'SUCCESS', 'Success'
        PARTIAL = 'PARTIAL', 'Partial'
        FAILED = 'FAILED', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='sap_sync_runs')
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    entity_type = models.CharField(max_length=20, choices=SapEntityMapping.EntityType.choices)
    direction = models.CharField(max_length=10, choices=Direction.choices)
    items_processed = models.IntegerField(default=0)
    items_created = models.IntegerField(default=0)
    items_updated = models.IntegerField(default=0)
    items_failed = models.IntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
    )
    error_summary = models.TextField(blank=True)

    class Meta:
        db_table = 'sap_sync_run'
        ordering = ['-started_at']

    def __str__(self) -> str:
        return f'SAP {self.direction} {self.entity_type} @ {self.started_at} [{self.status}]'


class SapSyncError(models.Model):
    """Individual item errors within a sync run."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(SapSyncRun, on_delete=models.CASCADE, related_name='errors')
    item_external_id = models.CharField(max_length=80)
    item_payload = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=50, blank=True)
    error_message = models.TextField()
    retry_count = models.IntegerField(default=0)

    class Meta:
        db_table = 'sap_sync_error'

    def __str__(self) -> str:
        return f'Error {self.error_code}: {self.item_external_id}'
