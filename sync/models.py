import uuid

from django.conf import settings
from django.db import models


class SyncQueue(models.Model):
    class Action(models.TextChoices):
        CREATE = 'CREATE', 'Create'
        UPDATE = 'UPDATE', 'Update'
        DELETE = 'DELETE', 'Delete'

    class SyncStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        SYNCED = 'SYNCED', 'Synced'
        CONFLICT = 'CONFLICT', 'Conflict'
        FAILED = 'FAILED', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sync_queue',
    )
    entity_type = models.CharField(max_length=50)
    entity_id = models.UUIDField()
    action = models.CharField(max_length=10, choices=Action.choices)
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    synced_at = models.DateTimeField(null=True, blank=True)
    sync_status = models.CharField(
        max_length=10, choices=SyncStatus.choices, default=SyncStatus.PENDING,
    )
    conflict_resolution = models.JSONField(null=True, blank=True)
    retry_count = models.IntegerField(default=0)

    class Meta:
        db_table = 'sync_queue'
        ordering = ['created_at']

    def __str__(self):
        return f'{self.entity_type}:{self.entity_id} [{self.sync_status}]'


class SyncSnapshot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sync_snapshots',
    )
    snapshot_type = models.CharField(max_length=50)
    downloaded_at = models.DateTimeField(auto_now_add=True)
    data_hash = models.CharField(max_length=64)
    record_count = models.IntegerField()

    class Meta:
        db_table = 'sync_snapshot'
        ordering = ['-downloaded_at']

    def __str__(self):
        return f'{self.user} - {self.snapshot_type} @ {self.downloaded_at}'


class AIFeedbackLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_feedback_logs',
    )
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='ai_feedback_logs',
        null=True, blank=True,
    )
    original_text = models.TextField()
    assistant_response = models.TextField(null=True, blank=True)
    correction = models.TextField()
    source = models.CharField(max_length=20, default='OFFLINE')
    locale = models.CharField(max_length=10, default='es', blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sync_ai_feedback_log'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} @ {self.created_at:%Y-%m-%d %H:%M} - {self.source}'
