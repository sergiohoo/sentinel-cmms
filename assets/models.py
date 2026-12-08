import uuid

from django.conf import settings
from django.db import models


class SystemCategory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='system_categories',
    )
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'assets_system_category'
        verbose_name_plural = 'system categories'
        unique_together = [('company', 'code')]
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class Equipment(models.Model):
    class Criticality(models.TextChoices):
        A_CRITICAL = 'A_CRITICAL', 'A - Critical'
        B_IMPORTANT = 'B_IMPORTANT', 'B - Important'
        C_GENERAL = 'C_GENERAL', 'C - General'

    class Status(models.TextChoices):
        OPERATIONAL = 'OPERATIONAL', 'Operational'
        DEGRADED = 'DEGRADED', 'Degraded'
        OUT_OF_SERVICE = 'OUT_OF_SERVICE', 'Out of Service'
        DECOMMISSIONED = 'DECOMMISSIONED', 'Decommissioned'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    area = models.ForeignKey('core.Area', on_delete=models.CASCADE, related_name='equipment')
    system_category = models.ForeignKey(
        SystemCategory, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='equipment',
    )
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=50)
    serial_number = models.CharField(max_length=100, null=True, blank=True)
    brand = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    manufacturer = models.CharField(max_length=200, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    photo = models.ImageField(upload_to='equipment/photos/', null=True, blank=True)
    year_manufactured = models.IntegerField(null=True, blank=True)
    year_installed = models.IntegerField(null=True, blank=True)
    criticality = models.CharField(
        max_length=20, choices=Criticality.choices, default=Criticality.C_GENERAL,
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPERATIONAL,
    )
    rated_power = models.CharField(max_length=50, null=True, blank=True)
    rated_capacity = models.CharField(max_length=100, null=True, blank=True)
    operating_conditions = models.TextField(null=True, blank=True)
    qr_code = models.CharField(max_length=100, null=True, blank=True)
    map_position_x = models.FloatField(null=True, blank=True)
    map_position_y = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'assets_equipment'
        verbose_name_plural = 'equipment'
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class Component(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='components')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=50)
    part_number = models.CharField(max_length=100, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    is_replaceable = models.BooleanField(default=True)

    class Meta:
        db_table = 'assets_component'
        unique_together = [('equipment', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class EquipmentMeter(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='meters')
    name = models.CharField(max_length=100)
    unit = models.CharField(max_length=30)
    current_reading = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    last_reading_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'assets_equipment_meter'

    def __str__(self):
        return f'{self.equipment.code} - {self.name}: {self.current_reading} {self.unit}'


class MeterReading(models.Model):
    class Source(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        AUTOMATIC = 'AUTOMATIC', 'Automatic'
        SYNC = 'SYNC', 'Sync'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meter = models.ForeignKey(EquipmentMeter, on_delete=models.CASCADE, related_name='readings')
    value = models.DecimalField(max_digits=12, decimal_places=2)
    reading_date = models.DateTimeField()
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='meter_readings',
    )
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'assets_meter_reading'
        ordering = ['-reading_date']

    def __str__(self):
        return f'{self.meter} = {self.value} @ {self.reading_date}'


class EquipmentDocument(models.Model):
    class DocumentType(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        DATASHEET = 'DATASHEET', 'Datasheet'
        DRAWING = 'DRAWING', 'Drawing'
        PHOTO = 'PHOTO', 'Photo'
        CERTIFICATE = 'CERTIFICATE', 'Certificate'
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='documents')
    title = models.CharField(max_length=200)
    document_type = models.CharField(max_length=20, choices=DocumentType.choices)
    file = models.FileField(upload_to='equipment/documents/')
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='uploaded_documents',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'assets_equipment_document'

    def __str__(self):
        return f'{self.equipment.code} - {self.title}'
