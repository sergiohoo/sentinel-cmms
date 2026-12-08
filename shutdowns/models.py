import uuid

from django.conf import settings
from django.db import models


class ExternalProvider(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='external_providers')
    name = models.CharField(max_length=200)
    contact_name = models.CharField(max_length=200, null=True, blank=True)
    contact_email = models.EmailField(null=True, blank=True)
    contact_phone = models.CharField(max_length=30, null=True, blank=True)
    specialty = models.CharField(max_length=200)
    contract_reference = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'shutdowns_external_provider'
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.specialty})'


class PlannedShutdown(models.Model):
    class ShutdownType(models.TextChoices):
        SEMIANNUAL = 'SEMIANNUAL', 'Semi-annual'
        ANNUAL = 'ANNUAL', 'Annual'
        EMERGENCY = 'EMERGENCY', 'Emergency'
        OPPORTUNITY = 'OPPORTUNITY', 'Opportunity'

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        PLANNING = 'PLANNING', 'Planning'
        APPROVED = 'APPROVED', 'Approved'
        IN_PREPARATION = 'IN_PREPARATION', 'In Preparation'
        IN_EXECUTION = 'IN_EXECUTION', 'In Execution'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='shutdowns')
    division = models.ForeignKey('core.Division', on_delete=models.CASCADE, related_name='shutdowns')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    shutdown_type = models.CharField(max_length=20, choices=ShutdownType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    equipment = models.ManyToManyField('assets.Equipment', blank=True, related_name='shutdowns')
    # Schedule
    planned_start = models.DateTimeField()
    planned_end = models.DateTimeField()
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    planning_deadline = models.DateField()
    notification_date = models.DateField()
    # Resources
    estimated_man_hours = models.DecimalField(max_digits=8, decimal_places=2)
    actual_man_hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    actual_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Responsible
    coordinator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='coordinated_shutdowns')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_shutdowns')
    # Special requirements
    external_resources = models.JSONField(default=list, blank=True)
    special_permits = models.JSONField(default=list, blank=True)
    # Documentation
    scope_document = models.FileField(upload_to='shutdowns/scope/', null=True, blank=True)
    final_report = models.FileField(upload_to='shutdowns/reports/', null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'shutdowns_planned_shutdown'
        ordering = ['-planned_start']
        unique_together = [('company', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'

    @property
    def planned_duration_hours(self):
        delta = self.planned_end - self.planned_start
        return round(delta.total_seconds() / 3600, 1)


class ShutdownPhase(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        DELAYED = 'DELAYED', 'Delayed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shutdown = models.ForeignKey(PlannedShutdown, on_delete=models.CASCADE, related_name='phases')
    name = models.CharField(max_length=200)
    order = models.IntegerField()
    planned_start = models.DateTimeField()
    planned_end = models.DateTimeField()
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    class Meta:
        db_table = 'shutdowns_phase'
        ordering = ['shutdown', 'order']

    def __str__(self):
        return f'{self.shutdown.code} - Phase {self.order}: {self.name}'


class ShutdownWorkOrder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shutdown = models.ForeignKey(PlannedShutdown, on_delete=models.CASCADE, related_name='shutdown_work_orders')
    phase = models.ForeignKey(ShutdownPhase, on_delete=models.CASCADE, related_name='shutdown_work_orders')
    work_order = models.ForeignKey('maintenance.WorkOrder', on_delete=models.CASCADE, related_name='shutdown_links')
    sequence = models.IntegerField()
    depends_on = models.ManyToManyField('self', blank=True, symmetrical=False, related_name='dependents')
    is_critical_path = models.BooleanField(default=False)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'shutdowns_work_order'
        ordering = ['phase__order', 'sequence']

    def __str__(self):
        return f'{self.shutdown.code} P{self.phase.order}.{self.sequence} -> {self.work_order.number}'


class ShutdownResource(models.Model):
    class ResourceType(models.TextChoices):
        INTERNAL_CREW = 'INTERNAL_CREW', 'Internal Crew'
        OEM_REPRESENTATIVE = 'OEM_REPRESENTATIVE', 'OEM Representative'
        CONTRACTOR = 'CONTRACTOR', 'Contractor'
        CRANE = 'CRANE', 'Crane'
        SPECIAL_TOOL = 'SPECIAL_TOOL', 'Special Tool'
        MATERIAL = 'MATERIAL', 'Material'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shutdown = models.ForeignKey(PlannedShutdown, on_delete=models.CASCADE, related_name='resources')
    resource_type = models.CharField(max_length=20, choices=ResourceType.choices)
    description = models.CharField(max_length=300)
    provider = models.ForeignKey(ExternalProvider, on_delete=models.SET_NULL, null=True, blank=True, related_name='shutdown_resources')
    quantity = models.IntegerField(default=1)
    required_from = models.DateTimeField()
    required_until = models.DateTimeField()
    confirmed = models.BooleanField(default=False)
    cost_estimate = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'shutdowns_resource'
        ordering = ['shutdown', 'resource_type']

    def __str__(self):
        return f'{self.shutdown.code} - {self.get_resource_type_display()}: {self.description}'
