import uuid

from django.conf import settings
from django.db import models


class LubricantCatalog(models.Model):
    class LubricantType(models.TextChoices):
        OIL = 'OIL', 'Oil'
        GREASE = 'GREASE', 'Grease'
        PASTE = 'PASTE', 'Paste'
        SPRAY = 'SPRAY', 'Spray'
        COOLANT = 'COOLANT', 'Coolant'

    class BaseType(models.TextChoices):
        MINERAL = 'MINERAL', 'Mineral'
        SYNTHETIC = 'SYNTHETIC', 'Synthetic'
        SEMI_SYNTHETIC = 'SEMI_SYNTHETIC', 'Semi-Synthetic'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='lubricants')
    name = models.CharField(max_length=200)
    brand = models.CharField(max_length=100)
    specification = models.CharField(max_length=100)
    lubricant_type = models.CharField(max_length=20, choices=LubricantType.choices)
    viscosity_grade = models.CharField(max_length=30, null=True, blank=True)
    base_type = models.CharField(max_length=20, choices=BaseType.choices)
    application = models.CharField(max_length=200)
    operating_temp_min = models.IntegerField(null=True, blank=True)
    operating_temp_max = models.IntegerField(null=True, blank=True)
    approved_equivalents = models.JSONField(default=list, blank=True)
    safety_datasheet_url = models.URLField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'lubrication_lubricant_catalog'
        ordering = ['name']

    def __str__(self):
        return f'{self.brand} {self.name} ({self.specification})'


class LubricationPoint(models.Model):
    class Method(models.TextChoices):
        PUMP_CENTRALIZED = 'PUMP_CENTRALIZED', 'Centralized pump system'
        GREASE_GUN_MANUAL = 'GREASE_GUN_MANUAL', 'Manual grease gun'
        GREASE_GUN_AUTO = 'GREASE_GUN_AUTO', 'Automatic grease gun'
        OIL_BATH = 'OIL_BATH', 'Oil bath'
        DRIP = 'DRIP', 'Drip'
        SPLASH = 'SPLASH', 'Splash'
        BRUSH = 'BRUSH', 'Brush'
        SPRAY = 'SPRAY', 'Spray'

    class FrequencyType(models.TextChoices):
        SHIFT = 'SHIFT', 'Per shift'
        DAILY = 'DAILY', 'Daily'
        WEEKLY = 'WEEKLY', 'Weekly'
        MONTHLY = 'MONTHLY', 'Monthly'
        QUARTERLY = 'QUARTERLY', 'Quarterly'
        SEMIANNUAL = 'SEMIANNUAL', 'Semi-annual'
        ANNUAL = 'ANNUAL', 'Annual'
        ON_CONDITION = 'ON_CONDITION', 'On condition'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey('assets.Equipment', on_delete=models.CASCADE, related_name='lubrication_points')
    component = models.ForeignKey('assets.Component', on_delete=models.SET_NULL, null=True, blank=True, related_name='lubrication_points')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    lubricant = models.ForeignKey(LubricantCatalog, on_delete=models.PROTECT, related_name='lubrication_points')
    method = models.CharField(max_length=30, choices=Method.choices)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    quantity_unit = models.CharField(max_length=20)
    total_capacity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    frequency_type = models.CharField(max_length=20, choices=FrequencyType.choices)
    frequency_days = models.IntegerField(null=True, blank=True)
    access_instructions = models.TextField(null=True, blank=True)
    requires_equipment_stopped = models.BooleanField(default=False)
    safety_notes = models.TextField(null=True, blank=True)
    photo = models.ImageField(upload_to='lubrication/points/', null=True, blank=True)
    map_position_x = models.FloatField(null=True, blank=True)
    map_position_y = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'lubrication_point'
        ordering = ['equipment', 'code']
        unique_together = [('equipment', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class LubricationRoute(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    division = models.ForeignKey('core.Division', on_delete=models.CASCADE, related_name='lubrication_routes')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    frequency_type = models.CharField(max_length=20, choices=LubricationPoint.FrequencyType.choices)
    estimated_duration_minutes = models.IntegerField()
    points = models.ManyToManyField(LubricationPoint, through='LubricationRoutePoint', related_name='routes')
    assigned_specialty = models.ForeignKey(
        'accounts.Specialty', on_delete=models.SET_NULL, null=True, blank=True, related_name='lubrication_routes',
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'lubrication_route'
        ordering = ['code']
        unique_together = [('division', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class LubricationRoutePoint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(LubricationRoute, on_delete=models.CASCADE, related_name='route_points')
    point = models.ForeignKey(LubricationPoint, on_delete=models.CASCADE, related_name='route_assignments')
    order = models.IntegerField()
    special_instructions = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'lubrication_route_point'
        ordering = ['route', 'order']
        unique_together = [('route', 'point')]

    def __str__(self):
        return f'{self.route.code} #{self.order} → {self.point.code}'


class LubricationExecution(models.Model):
    class Status(models.TextChoices):
        COMPLETED = 'COMPLETED', 'Completed'
        SKIPPED = 'SKIPPED', 'Skipped'
        INACCESSIBLE = 'INACCESSIBLE', 'Inaccessible'
        EQUIPMENT_RUNNING = 'EQUIPMENT_RUNNING', 'Equipment running'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(LubricationRoute, on_delete=models.SET_NULL, null=True, blank=True, related_name='executions')
    point = models.ForeignKey(LubricationPoint, on_delete=models.CASCADE, related_name='executions')
    executed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='lubrication_executions')
    executed_at = models.DateTimeField()
    quantity_applied = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    lubricant_used = models.ForeignKey(LubricantCatalog, on_delete=models.PROTECT, related_name='executions')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    skip_reason = models.TextField(null=True, blank=True)
    observations = models.TextField(null=True, blank=True)
    photo = models.ImageField(upload_to='lubrication/executions/', null=True, blank=True)
    synced = models.BooleanField(default=False)

    class Meta:
        db_table = 'lubrication_execution'
        ordering = ['-executed_at']

    def __str__(self):
        return f'{self.point.code} @ {self.executed_at} [{self.status}]'


class OilAnalysisSample(models.Model):
    class Status(models.TextChoices):
        SAMPLED = 'SAMPLED', 'Sampled'
        SENT = 'SENT', 'Sent to lab'
        RECEIVED = 'RECEIVED', 'Received by lab'
        ANALYZED = 'ANALYZED', 'Analyzed'
        ACTION_REQUIRED = 'ACTION_REQUIRED', 'Action required'
        CLOSED = 'CLOSED', 'Closed'

    class Condition(models.TextChoices):
        NORMAL = 'NORMAL', 'Normal'
        WATCH = 'WATCH', 'Watch'
        ALERT = 'ALERT', 'Alert'
        CRITICAL = 'CRITICAL', 'Critical'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lubrication_point = models.ForeignKey(LubricationPoint, on_delete=models.CASCADE, related_name='oil_samples')
    work_order = models.ForeignKey('maintenance.WorkOrder', on_delete=models.SET_NULL, null=True, blank=True, related_name='oil_samples')
    sample_number = models.CharField(max_length=50, unique=True)
    sampled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='oil_samples_taken')
    sampled_at = models.DateTimeField()
    sent_to_lab = models.CharField(max_length=100, null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    oil_hours = models.IntegerField(null=True, blank=True)
    equipment_hours = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SAMPLED)
    results_received_at = models.DateTimeField(null=True, blank=True)
    # Lab results
    viscosity_40 = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    viscosity_100 = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    tan_value = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    tbn_value = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    water_content_pct = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    iso_cleanliness = models.CharField(max_length=30, null=True, blank=True)
    fe_ppm = models.IntegerField(null=True, blank=True)
    cu_ppm = models.IntegerField(null=True, blank=True)
    cr_ppm = models.IntegerField(null=True, blank=True)
    al_ppm = models.IntegerField(null=True, blank=True)
    si_ppm = models.IntegerField(null=True, blank=True)
    pb_ppm = models.IntegerField(null=True, blank=True)
    sn_ppm = models.IntegerField(null=True, blank=True)
    ferrography_notes = models.TextField(null=True, blank=True)
    lab_report_file = models.FileField(upload_to='oil_analysis/reports/', null=True, blank=True)
    # Evaluation
    overall_condition = models.CharField(max_length=20, choices=Condition.choices, null=True, blank=True)
    recommended_action = models.TextField(null=True, blank=True)
    action_taken = models.TextField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='oil_samples_closed')
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'lubrication_oil_analysis_sample'
        ordering = ['-sampled_at']

    def __str__(self):
        return f'{self.sample_number} - {self.lubrication_point.equipment.code} [{self.status}]'


class OilAnalysisThreshold(models.Model):
    class Parameter(models.TextChoices):
        VISCOSITY_40 = 'VISCOSITY_40', 'Viscosity @40°C'
        VISCOSITY_100 = 'VISCOSITY_100', 'Viscosity @100°C'
        TAN = 'TAN', 'Total Acid Number'
        TBN = 'TBN', 'Total Base Number'
        WATER = 'WATER', 'Water Content'
        ISO_CLEANLINESS = 'ISO_CLEANLINESS', 'ISO Cleanliness'
        FE = 'FE', 'Iron (Fe)'
        CU = 'CU', 'Copper (Cu)'
        CR = 'CR', 'Chromium (Cr)'
        AL = 'AL', 'Aluminum (Al)'
        SI = 'SI', 'Silicon (Si)'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lubricant = models.ForeignKey(LubricantCatalog, on_delete=models.CASCADE, related_name='thresholds')
    parameter = models.CharField(max_length=20, choices=Parameter.choices)
    warning_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    warning_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    critical_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    critical_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=30)

    class Meta:
        db_table = 'lubrication_oil_analysis_threshold'
        unique_together = [('lubricant', 'parameter')]

    def __str__(self):
        return f'{self.lubricant.name} - {self.get_parameter_display()}'
