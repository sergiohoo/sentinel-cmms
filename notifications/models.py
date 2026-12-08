import uuid

from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app + push notification.

    Not audited by design — high frequency (one row per WO assignment, proposal
    event, reschedule, etc.). Same flooding-prevention pattern as ScadaReading.
    """

    class Kind(models.TextChoices):
        WO_ASSIGNED = 'WO_ASSIGNED', 'Work order assigned'
        WO_RESCHEDULED = 'WO_RESCHEDULED', 'Work order rescheduled'
        WO_CANCELLED = 'WO_CANCELLED', 'Work order cancelled'
        PROPOSAL_PENDING = 'PROPOSAL_PENDING', 'Planning proposal awaiting approval'
        PROPOSAL_APPROVED = 'PROPOSAL_APPROVED', 'Proposal approved'
        PROPOSAL_REJECTED = 'PROPOSAL_REJECTED', 'Proposal rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='notifications')
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications',
    )
    kind = models.CharField(max_length=30, choices=Kind.choices)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default='')
    link = models.CharField(max_length=500, blank=True, default='')
    related_work_order = models.ForeignKey(
        'maintenance.WorkOrder', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='notifications',
    )
    related_proposal = models.ForeignKey(
        'maintenance.PlanningProposal', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='notifications',
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'notifications_notification'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
            models.Index(fields=['company', '-created_at']),
        ]

    def __str__(self):
        return f'{self.kind} -> {self.recipient_id} ({"read" if self.is_read else "unread"})'
