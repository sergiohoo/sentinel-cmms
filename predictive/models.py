import secrets
import uuid

from django.conf import settings
from django.db import models


class UnitOfMeasure(models.Model):
    """Global catalog of engineering units of measure.

    Managed by PLATFORM_ADMIN (cross-tenant). Every tenant sees the same
    read-only catalog and references units from ScadaTag and, eventually,
    MeasurementPoint. Baseline follows ISO 80000 / SI plus the extensions
    typically seen in mining maintenance (mm/s for vibration, bar for oil
    pressure, etc.). Not per-company by design: engineering units are
    industry-wide and a tenant-local catalog would encourage divergence.
    """

    class Category(models.TextChoices):
        TEMPERATURE = 'TEMPERATURE', 'Temperature'
        PRESSURE = 'PRESSURE', 'Pressure'
        VIBRATION = 'VIBRATION', 'Vibration'
        FLOW = 'FLOW', 'Flow'
        LEVEL = 'LEVEL', 'Level'
        CURRENT = 'CURRENT', 'Electric current'
        VOLTAGE = 'VOLTAGE', 'Voltage'
        POWER = 'POWER', 'Power'
        ROTATIONAL_SPEED = 'ROTATIONAL_SPEED', 'Rotational speed'
        LENGTH = 'LENGTH', 'Length'
        MASS = 'MASS', 'Mass'
        TIME = 'TIME', 'Time'
        FREQUENCY = 'FREQUENCY', 'Frequency'
        ENERGY = 'ENERGY', 'Energy'
        DENSITY = 'DENSITY', 'Density'
        VISCOSITY = 'VISCOSITY', 'Viscosity'
        CONCENTRATION = 'CONCENTRATION', 'Concentration'
        ANGLE = 'ANGLE', 'Angle'
        PERCENTAGE = 'PERCENTAGE', 'Percentage'
        DIMENSIONLESS = 'DIMENSIONLESS', 'Dimensionless'
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=30, unique=True)
    symbol = models.CharField(max_length=30)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'predictive_unit_of_measure'
        ordering = ['category', 'code']

    def __str__(self):
        return f'{self.symbol} ({self.name})'


class ScadaSourceSystem(models.Model):
    """SCADA / historian / PLC gateway configured by the plant admin.

    Per-tenant (one copy per Company). Captures the identity of the upstream
    system (vendor, protocol, endpoint) so that ScadaTag references stay
    decoupled from the concrete wire format, and so the superintendent does
    not have to retype "Metso IC50" on every alarm. The endpoint fields
    (host, input_port, output_port) are informative today — they let the
    admin document how the bridge connects for a future real OPC-UA /
    Modbus integration.
    """

    class Protocol(models.TextChoices):
        OPC_UA = 'OPC_UA', 'OPC-UA'
        OPC_DA = 'OPC_DA', 'OPC-DA (legacy)'
        MODBUS_TCP = 'MODBUS_TCP', 'Modbus TCP'
        MODBUS_RTU = 'MODBUS_RTU', 'Modbus RTU'
        ETHERNET_IP = 'ETHERNET_IP', 'Ethernet/IP'
        PROFINET = 'PROFINET', 'Profinet'
        REST = 'REST', 'REST / HTTP'
        MQTT = 'MQTT', 'MQTT'
        OSI_PI = 'OSI_PI', 'OSIsoft PI'
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='scada_source_systems',
    )
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    vendor = models.CharField(max_length=100, blank=True, default='')
    protocol = models.CharField(
        max_length=20, choices=Protocol.choices, default=Protocol.OTHER,
    )
    host = models.CharField(max_length=200, blank=True, default='')
    input_port = models.IntegerField(null=True, blank=True)
    output_port = models.IntegerField(null=True, blank=True)
    description = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'predictive_scada_source_system'
        unique_together = [('company', 'code')]
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class ScadaTag(models.Model):
    """Master point in the SCADA address space, for a specific equipment.

    A ScadaTag is the tenant's declaration that "equipment X exposes tag
    `temp_aceite_lub_entrada` through source system Y, measured in °C".
    Alarm configurations and readings reference the tag; the bridge still
    ingests tag_name as text (it does not know FKs) and the evaluator
    resolves the text to the ScadaTag via (equipment, tag_name). Creating
    a ScadaTag is a lightweight operation — the superintendent can create
    one inline from the alarm dialog when a bridge surfaces a new tag.
    """

    class MeasurementType(models.TextChoices):
        TEMPERATURE = 'TEMPERATURE', 'Temperature'
        PRESSURE = 'PRESSURE', 'Pressure'
        VIBRATION = 'VIBRATION', 'Vibration'
        FLOW = 'FLOW', 'Flow'
        LEVEL = 'LEVEL', 'Level'
        CURRENT = 'CURRENT', 'Current'
        VOLTAGE = 'VOLTAGE', 'Voltage'
        POWER = 'POWER', 'Power'
        SPEED = 'SPEED', 'Speed'
        POSITION = 'POSITION', 'Position'
        STATUS = 'STATUS', 'Status'
        OTHER = 'OTHER', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='scada_tags',
    )
    source_system = models.ForeignKey(
        ScadaSourceSystem, on_delete=models.CASCADE, related_name='tags',
    )
    equipment = models.ForeignKey(
        'assets.Equipment', on_delete=models.CASCADE, related_name='scada_tags',
    )
    tag_name = models.CharField(max_length=100, db_index=True)
    description = models.CharField(max_length=200, blank=True, default='')
    measurement_type = models.CharField(
        max_length=20, choices=MeasurementType.choices,
        default=MeasurementType.OTHER,
    )
    unit_of_measure = models.ForeignKey(
        UnitOfMeasure, on_delete=models.PROTECT,
        null=True, blank=True, related_name='tags',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'predictive_scada_tag'
        unique_together = [('company', 'equipment', 'tag_name')]
        ordering = ['equipment', 'tag_name']

    def __str__(self):
        return f'{self.equipment.code}:{self.tag_name}'


class PredictiveTechnique(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='predictive_techniques')
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20)
    description = models.TextField(null=True, blank=True)
    standard_reference = models.CharField(max_length=200, null=True, blank=True)
    required_equipment = models.TextField(null=True, blank=True)
    required_certification = models.CharField(max_length=200, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'predictive_technique'
        unique_together = [('company', 'code')]
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class MeasurementPoint(models.Model):
    class AlarmType(models.TextChoices):
        UPPER = 'UPPER', 'Upper limit'
        LOWER = 'LOWER', 'Lower limit'
        RANGE = 'RANGE', 'Range (both limits)'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey('assets.Equipment', on_delete=models.CASCADE, related_name='measurement_points')
    component = models.ForeignKey('assets.Component', on_delete=models.SET_NULL, null=True, blank=True, related_name='measurement_points')
    technique = models.ForeignKey(PredictiveTechnique, on_delete=models.CASCADE, related_name='measurement_points')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    location_description = models.TextField(blank=True, default='')
    parameter = models.CharField(max_length=100)
    unit = models.CharField(max_length=30)
    direction = models.CharField(max_length=30, null=True, blank=True)
    normal_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    normal_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    warning_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    critical_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Range-mode bounds (only used when alarm_type=RANGE). UPPER/LOWER keep the
    # scalar warning_value/critical_value above as source of truth.
    warning_low = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    warning_high = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    critical_low = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    critical_high = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    alarm_type = models.CharField(max_length=10, choices=AlarmType.choices, default=AlarmType.UPPER)
    measurement_frequency_days = models.IntegerField()
    photo = models.ImageField(upload_to='predictive/points/', null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'predictive_measurement_point'
        ordering = ['equipment', 'technique', 'code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class PredictiveRoute(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    division = models.ForeignKey('core.Division', on_delete=models.CASCADE, related_name='predictive_routes')
    technique = models.ForeignKey(PredictiveTechnique, on_delete=models.CASCADE, related_name='routes')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    frequency_days = models.IntegerField()
    estimated_duration_minutes = models.IntegerField()
    points = models.ManyToManyField(MeasurementPoint, through='PredictiveRoutePoint', related_name='routes')
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='predictive_routes',
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'predictive_route'
        ordering = ['code']
        unique_together = [('division', 'code')]

    def __str__(self):
        return f'{self.code} - {self.name}'


class PredictiveRoutePoint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(PredictiveRoute, on_delete=models.CASCADE, related_name='route_points')
    point = models.ForeignKey(MeasurementPoint, on_delete=models.CASCADE, related_name='route_assignments')
    order = models.IntegerField()

    class Meta:
        db_table = 'predictive_route_point'
        ordering = ['route', 'order']
        unique_together = [('route', 'point')]

    def __str__(self):
        return f'{self.route.code} #{self.order} -> {self.point.code}'


class PredictiveRouteExecution(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        PARTIAL = 'PARTIAL', 'Partial'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(PredictiveRoute, on_delete=models.CASCADE, related_name='executions')
    executed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='predictive_executions')
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS)
    points_measured = models.IntegerField(default=0)
    points_total = models.IntegerField()
    observations = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'predictive_route_execution'
        ordering = ['-started_at']

    def __str__(self):
        return f'{self.route.code} @ {self.started_at} [{self.status}]'


class PredictiveReading(models.Model):
    class Condition(models.TextChoices):
        NORMAL = 'NORMAL', 'Normal'
        WARNING = 'WARNING', 'Warning'
        ALERT = 'ALERT', 'Alert'
        CRITICAL = 'CRITICAL', 'Critical'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    point = models.ForeignKey(MeasurementPoint, on_delete=models.CASCADE, related_name='readings')
    route_execution = models.ForeignKey(PredictiveRouteExecution, on_delete=models.SET_NULL, null=True, blank=True, related_name='readings')
    value = models.DecimalField(max_digits=10, decimal_places=3)
    secondary_value = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    reading_date = models.DateTimeField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='predictive_readings')
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.NORMAL)
    spectrum_file = models.FileField(upload_to='predictive/spectra/', null=True, blank=True)
    thermogram_file = models.ImageField(upload_to='predictive/thermograms/', null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    generated_work_order = models.ForeignKey(
        'maintenance.WorkOrder', on_delete=models.SET_NULL, null=True, blank=True, related_name='predictive_readings',
    )
    synced = models.BooleanField(default=False)

    class Meta:
        db_table = 'predictive_reading'
        ordering = ['-reading_date']

    def __str__(self):
        return f'{self.point.code} = {self.value} [{self.condition}] @ {self.reading_date}'


class ScadaAlarmConfig(models.Model):
    class AlarmType(models.TextChoices):
        HIGH = 'HIGH', 'High'
        LOW = 'LOW', 'Low'
        HIGH_HIGH = 'HIGH_HIGH', 'High-High'
        LOW_LOW = 'LOW_LOW', 'Low-Low'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey('assets.Equipment', on_delete=models.CASCADE, related_name='scada_alarms')
    # `parameter` remains a persisted CharField (mirror of scada_tag.tag_name):
    # the SCADA bridge ingests `tag_name` as text and the evaluator joins on
    # (equipment, tag_name), so keeping a denormalised copy avoids an extra
    # resolution hop on every reading.
    parameter = models.CharField(max_length=100)
    description = models.CharField(max_length=200)
    alarm_value = models.DecimalField(max_digits=10, decimal_places=2)
    trip_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    alarm_type = models.CharField(max_length=10, choices=AlarmType.choices)
    # Required link to the master catalog (Stage F). The serializer enforces
    # presence; DB column stays nullable historically because the 0006 data
    # migration back-filled it. on_delete=CASCADE so Company.delete() tears
    # down tags and their alarms together (ViewSets soft-delete, so this
    # cascade only kicks in for tooling / seed --reset).
    scada_tag = models.ForeignKey(
        ScadaTag, on_delete=models.CASCADE, null=True, blank=True,
        related_name='alarms',
    )
    # Optional override when the alarm's unit differs from the tag's unit
    # (rare, but supported for the case where an alarm is configured on a
    # derived quantity). When null, the serializer derives from scada_tag.
    unit_of_measure = models.ForeignKey(
        UnitOfMeasure, on_delete=models.PROTECT, null=True, blank=True,
        related_name='alarms',
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'predictive_scada_alarm'

    def __str__(self):
        return f'{self.equipment.code} - {self.description} ({self.alarm_type})'


def _generate_scada_token() -> str:
    return secrets.token_urlsafe(32)


class ScadaIngestionToken(models.Model):
    """API token used by SCADA bridges to POST readings.

    Audited via register_audit_model (see predictive.apps). The token value
    itself is stored in clear; rotation is the responsibility of the operator.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE, related_name='scada_tokens')
    name = models.CharField(max_length=120)
    token = models.CharField(max_length=64, unique=True, default=_generate_scada_token)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='scada_tokens_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'predictive_scada_ingestion_token'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.company.code} - {self.name}'


class ScadaReading(models.Model):
    """High-frequency SCADA tag reading.

    Not audited by design: one reading per tag per polling cycle would flood
    the audit log. Follows the same pattern as StockLevel writes from
    StockMovement (Etapa 7 convention).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    equipment = models.ForeignKey('assets.Equipment', on_delete=models.CASCADE, related_name='scada_readings')
    tag_name = models.CharField(max_length=100, db_index=True)
    value = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.CharField(max_length=30, blank=True, default='')
    timestamp = models.DateTimeField(db_index=True)
    alarm_triggered = models.ForeignKey(
        ScadaAlarmConfig, on_delete=models.SET_NULL, null=True, blank=True, related_name='readings',
    )
    severity = models.CharField(max_length=10, null=True, blank=True)
    source = models.CharField(max_length=30, default='REST')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'predictive_scada_reading'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['equipment', 'tag_name', '-timestamp']),
        ]

    def __str__(self):
        return f'{self.equipment.code} {self.tag_name}={self.value} @ {self.timestamp}'
