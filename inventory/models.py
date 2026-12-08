import uuid

from django.conf import settings
from django.db import models


class Warehouse(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    division = models.ForeignKey(
        'core.Division', on_delete=models.CASCADE, related_name='warehouses',
    )
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20)
    location_description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'inventory_warehouse'
        unique_together = [('division', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class SparePart(models.Model):
    class UnitOfMeasure(models.TextChoices):
        UNIT = 'UNIT', 'Unit'
        LITER = 'LITER', 'Liter'
        METER = 'METER', 'Meter'
        KG = 'KG', 'Kilogram'
        SET = 'SET', 'Set'

    class Criticality(models.TextChoices):
        A = 'A', 'A - Critical'
        B = 'B', 'B - Important'
        C = 'C', 'C - General'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='spare_parts',
    )
    sku = models.CharField(max_length=30, unique=True)
    external_id = models.CharField(max_length=80, null=True, blank=True, db_index=True)
    sku_erp = models.CharField(max_length=80, null=True, blank=True, db_index=True)
    part_number = models.CharField(max_length=100)
    name = models.CharField(max_length=200)
    description = models.TextField(null=True, blank=True)
    category = models.CharField(max_length=100)
    unit_of_measure = models.CharField(
        max_length=20, choices=UnitOfMeasure.choices, default=UnitOfMeasure.UNIT,
    )
    criticality = models.CharField(
        max_length=5, choices=Criticality.choices, default=Criticality.C,
    )
    compatible_equipment = models.ManyToManyField(
        'assets.Equipment', blank=True, related_name='compatible_spare_parts',
    )
    photo = models.ImageField(upload_to='spare_parts/photos/', null=True, blank=True)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    lead_time_days = models.IntegerField(default=30)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'inventory_spare_part'
        ordering = ['sku']

    def __str__(self):
        return f'{self.sku} - {self.name}'


class StockLevel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    spare_part = models.ForeignKey(SparePart, on_delete=models.CASCADE, related_name='stock_levels')
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='stock_levels')
    quantity_on_hand = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quantity_reserved = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    min_stock = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    max_stock = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_point = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bin_location = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        db_table = 'inventory_stock_level'
        unique_together = [('spare_part', 'warehouse')]

    def __str__(self):
        return f'{self.spare_part.sku} @ {self.warehouse.code}: {self.quantity_on_hand}'

    @property
    def quantity_available(self):
        return self.quantity_on_hand - self.quantity_reserved

    @property
    def is_below_min(self):
        return self.quantity_on_hand < self.min_stock

    @property
    def is_below_reorder(self):
        return self.quantity_on_hand <= self.reorder_point


class StockMovement(models.Model):
    class MovementType(models.TextChoices):
        IN_PURCHASE = 'IN_PURCHASE', 'Purchase'
        IN_RETURN = 'IN_RETURN', 'Return'
        OUT_WORK_ORDER = 'OUT_WORK_ORDER', 'Work Order'
        OUT_ADJUSTMENT = 'OUT_ADJUSTMENT', 'Adjustment'
        TRANSFER = 'TRANSFER', 'Transfer'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    spare_part = models.ForeignKey(SparePart, on_delete=models.CASCADE, related_name='movements')
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name='movements')
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    work_order = models.ForeignKey(
        'maintenance.WorkOrder', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='stock_movements',
    )
    reference = models.CharField(max_length=100, null=True, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='stock_movements',
    )
    performed_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'inventory_stock_movement'
        ordering = ['-performed_at']

    def __str__(self):
        return f'{self.get_movement_type_display()} {self.spare_part.sku}: {self.quantity}'


class SparePartUsage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.ForeignKey(
        'maintenance.WorkOrder', on_delete=models.CASCADE, related_name='spare_part_usages',
    )
    spare_part = models.ForeignKey(SparePart, on_delete=models.CASCADE, related_name='usages')
    quantity_used = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost_at_usage = models.DecimalField(max_digits=12, decimal_places=2)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'inventory_spare_part_usage'

    def __str__(self):
        return f'{self.work_order.number} - {self.spare_part.sku} x{self.quantity_used}'
