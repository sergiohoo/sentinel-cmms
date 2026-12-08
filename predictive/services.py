"""
Predictive Analysis Service.
- Evaluates readings against thresholds.
- Detects degradation trends via simple linear regression.
- Auto-generates corrective WOs on CRITICAL readings.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Max
from django.utils import timezone
from core.models import Alert

from .models import MeasurementPoint, PredictiveReading, PredictiveTechnique, ScadaAlarmConfig, ScadaReading


def create_predictive_alert(instance):
    """Crea o resuelve una alerta en el dashboard para anomalías predictivas."""
    if instance.condition == 'NORMAL':
        Alert.objects.filter(
            source_type='predictive_reading',
            source_id=instance.id,
        ).update(is_resolved=True)
        return

    equipment = instance.point.equipment
    company = equipment.area.division.company

    severity_map = {
        'WARNING': Alert.Severity.WARNING,
        'ALERT': Alert.Severity.ALERT,
        'CRITICAL': Alert.Severity.CRITICAL,
    }

    title = f'Alerta predictiva {instance.condition}: {equipment.code} - {instance.point.code}'
    message = (
        f'Lectura {instance.value} {instance.point.unit} registrada en {instance.point.name}. '
        f'Condición: {instance.condition}.'
    )
    if instance.generated_work_order:
        message += f' OT generada: {instance.generated_work_order.number}.'

    Alert.objects.update_or_create(
        source_type='predictive_reading',
        source_id=instance.id,
        defaults={
            'company': company,
            'category': Alert.Category.PREDICTIVE,
            'severity': severity_map.get(instance.condition, Alert.Severity.INFO),
            'title': title,
            'message': message,
            'equipment': equipment,
            'is_resolved': False,
        },
    )


def evaluate_reading(reading):
    """
    Compare a reading value against its measurement point thresholds.
    Sets reading.condition and optionally generates a WorkOrder.
    Returns the condition string.
    """
    point = reading.point
    value = float(reading.value)
    condition = 'NORMAL'

    if point.alarm_type == 'UPPER':
        if point.critical_value is not None and value >= float(point.critical_value):
            condition = 'CRITICAL'
        elif point.warning_value is not None and value >= float(point.warning_value):
            condition = 'WARNING'
        elif point.normal_max is not None and value > float(point.normal_max):
            condition = 'ALERT'
    elif point.alarm_type == 'LOWER':
        if point.critical_value is not None and value <= float(point.critical_value):
            condition = 'CRITICAL'
        elif point.warning_value is not None and value <= float(point.warning_value):
            condition = 'WARNING'
        elif point.normal_min is not None and value < float(point.normal_min):
            condition = 'ALERT'
    elif point.alarm_type == 'RANGE':
        # RANGE uses symmetric bounds: critical_low < warning_low < normal_min
        # < normal_max < warning_high < critical_high. Each bound is optional;
        # a missing bound means that side is unchecked.
        crit_low = float(point.critical_low) if point.critical_low is not None else None
        crit_high = float(point.critical_high) if point.critical_high is not None else None
        warn_low = float(point.warning_low) if point.warning_low is not None else None
        warn_high = float(point.warning_high) if point.warning_high is not None else None
        n_min = float(point.normal_min) if point.normal_min is not None else None
        n_max = float(point.normal_max) if point.normal_max is not None else None

        if (crit_low is not None and value <= crit_low) or (crit_high is not None and value >= crit_high):
            condition = 'CRITICAL'
        elif (warn_low is not None and value <= warn_low) or (warn_high is not None and value >= warn_high):
            condition = 'WARNING'
        elif (n_min is not None and value < n_min) or (n_max is not None and value > n_max):
            condition = 'ALERT'

    reading.condition = condition
    reading.save(update_fields=['condition'])

    # Notificación explícita de alerta
    create_predictive_alert(reading)

    # Generate corrective WO on CRITICAL
    if condition == 'CRITICAL':
        _generate_corrective_wo(reading)

    return condition


def _generate_corrective_wo(reading):
    """Create a corrective WO from a critical predictive reading."""
    from maintenance.models import WorkOrder, WorkOrderStatusLog
    from maintenance.services import create_work_order_with_generated_number

    point = reading.point
    equipment = point.equipment

    # Check if there's already an open WO for this equipment from predictive
    existing = WorkOrder.objects.filter(
        equipment=equipment,
        maintenance_type='CM_PLANNED',
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
        predictive_readings__isnull=False,
    ).exists()
    if existing:
        return None

    now = timezone.now()

    if point.alarm_type == 'RANGE':
        limits = []
        if point.critical_low is not None:
            limits.append(f'≤ {point.critical_low}')
        if point.critical_high is not None:
            limits.append(f'≥ {point.critical_high}')
        limit_text = ' / '.join(limits) if limits else 'fuera de banda crítica'
    else:
        limit_text = str(point.critical_value) if point.critical_value is not None else 'fuera de rango'

    wo = create_work_order_with_generated_number(
        now=now,
        company=equipment.area.division.company,
        division=equipment.area.division,
        equipment=equipment,
        maintenance_type='CM_PLANNED',
        priority='HIGH',
        status='REQUESTED',
        title=f'Alerta predictiva: {point.technique.name} - {equipment.name}',
        description=(
            f'Lectura crítica detectada en punto {point.code} ({point.name}).\n'
            f'Valor: {reading.value} {point.unit} (límite: {limit_text} {point.unit}).\n'
            f'Técnica: {point.technique.name}.\n'
            f'Acción requerida: inspección y reparación.'
        ),
        window_start=now,
        window_ideal=now + timedelta(days=1),
        window_end=now + timedelta(days=3),
        estimated_hours=Decimal('4'),
        requested_by=reading.recorded_by,
    )

    WorkOrderStatusLog.objects.create(
        work_order=wo,
        from_status='',
        to_status='REQUESTED',
        changed_by=reading.recorded_by,
        reason=f'Auto-generated from predictive reading {point.code}: {reading.value} {point.unit}',
    )

    reading.generated_work_order = wo
    reading.save(update_fields=['generated_work_order'])
    return wo


def calculate_trend(point, num_readings=6):
    """
    Simple linear regression over last N readings.
    Returns slope, projected days to warning, and projected days to critical.
    """
    readings = list(
        PredictiveReading.objects.filter(point=point)
        .order_by('-reading_date')
        .values_list('reading_date', 'value')[:num_readings]
    )
    readings.reverse()  # Back to chronological order

    if len(readings) < 3:
        return {'slope': None, 'days_to_warning': None, 'days_to_critical': None, 'trend': 'INSUFFICIENT_DATA'}

    # Convert to (days_from_first, value) pairs
    first_date = readings[0][0]
    xs = [(r[0] - first_date).total_seconds() / 86400 for r in readings]
    ys = [float(r[1]) for r in readings]

    n = len(xs)
    sum_x = sum(xs)
    sum_y = sum(ys)
    sum_xy = sum(x * y for x, y in zip(xs, ys))
    sum_x2 = sum(x * x for x in xs)

    denom = n * sum_x2 - sum_x * sum_x
    if denom == 0:
        return {'slope': 0, 'days_to_warning': None, 'days_to_critical': None, 'trend': 'STABLE'}

    slope = (n * sum_xy - sum_x * sum_y) / denom
    intercept = (sum_y - slope * sum_x) / n

    # Current projected value
    last_x = xs[-1]

    # Determine trend direction
    if abs(slope) < 0.001:
        trend = 'STABLE'
    elif slope > 0:
        trend = 'INCREASING'
    else:
        trend = 'DECREASING'

    # Project days to thresholds
    days_to_warning = None
    days_to_critical = None

    if point.alarm_type == 'UPPER' and slope > 0:
        if point.warning_value is not None:
            target = float(point.warning_value)
            current = intercept + slope * last_x
            if current < target:
                days_to_warning = round((target - current) / slope)
        if point.critical_value is not None:
            target = float(point.critical_value)
            current = intercept + slope * last_x
            if current < target:
                days_to_critical = round((target - current) / slope)
    elif point.alarm_type == 'LOWER' and slope < 0:
        if point.warning_value is not None:
            target = float(point.warning_value)
            current = intercept + slope * last_x
            if current > target:
                days_to_warning = round((target - current) / slope)
    elif point.alarm_type == 'RANGE':
        # Project toward whichever side the trend is heading.
        current = intercept + slope * last_x
        warn_target = point.warning_high if slope > 0 else point.warning_low
        crit_target = point.critical_high if slope > 0 else point.critical_low
        if slope != 0 and warn_target is not None:
            target = float(warn_target)
            diff = target - current
            if diff * slope > 0:
                days_to_warning = round(diff / slope)
        if slope != 0 and crit_target is not None:
            target = float(crit_target)
            diff = target - current
            if diff * slope > 0:
                days_to_critical = round(diff / slope)

    return {
        'slope': round(slope, 4),
        'days_to_warning': days_to_warning if days_to_warning and days_to_warning > 0 else None,
        'days_to_critical': days_to_critical if days_to_critical and days_to_critical > 0 else None,
        'trend': trend,
    }


def get_equipment_health_summary(company):
    """
    Build a health matrix: equipment x technique with worst condition.
    Used for the heatmap widget.
    """
    from assets.models import Equipment

    equipment_list = Equipment.objects.filter(
        area__division__company=company, is_active=True,
        measurement_points__isnull=False,
    ).distinct().values('id', 'code', 'name')

    techniques = list(
        PredictiveTechnique.objects.filter(company=company).values('id', 'code', 'name')
    )

    from django.db.models import Subquery, OuterRef
    result = []
    for eq in equipment_list:
        row = {
            'equipment_id': str(eq['id']),
            'equipment_code': eq['code'],
            'equipment_name': eq['name'],
            'techniques': {},
        }
        for tech in techniques:
            # Get the latest reading condition for this equipment+technique
            latest = PredictiveReading.objects.filter(
                point__equipment_id=eq['id'],
                point__technique_id=tech['id'],
            ).order_by('-reading_date').values('condition').first()

            row['techniques'][tech['code']] = latest['condition'] if latest else None

        result.append(row)

    return {
        'techniques': [{'code': t['code'], 'name': t['name']} for t in techniques],
        'equipment': result,
    }


# Need to import here to avoid circular imports in evaluate_reading
from .models import PredictiveTechnique


# ---------------------------------------------------------------------------
# SCADA ingestion (Etapa C upgrade)
# ---------------------------------------------------------------------------

def create_scada_alert(reading):
    """Create or resolve a dashboard alert tied to a SCADA reading.

    Mirrors create_oil_analysis_alert: (source_type, source_id) identifies
    the alert row, and we update_or_create so repeated crossings of the
    same reading update the existing alert instead of spamming the feed.
    """
    if not reading.severity or reading.severity == 'NORMAL':
        Alert.objects.filter(
            source_type='scada_reading',
            source_id=reading.id,
        ).update(is_resolved=True)
        return

    equipment = reading.equipment
    company = equipment.area.division.company
    config = reading.alarm_triggered

    severity_map = {
        'WARNING': Alert.Severity.WARNING,
        'ALERT': Alert.Severity.ALERT,
        'CRITICAL': Alert.Severity.CRITICAL,
    }

    title = f'Alarma SCADA {reading.severity}: {equipment.code} - {reading.tag_name}'
    descriptor = config.description if config else reading.tag_name
    message = (
        f'{descriptor}: valor {reading.value} {reading.unit or ""} '
        f'registrado a las {reading.timestamp:%Y-%m-%d %H:%M}.'
    ).strip()

    Alert.objects.update_or_create(
        source_type='scada_reading',
        source_id=reading.id,
        defaults=dict(
            company=company,
            category=Alert.Category.SCADA,
            severity=severity_map.get(reading.severity, Alert.Severity.INFO),
            title=title,
            message=message,
            equipment=equipment,
            is_resolved=False,
        ),
    )


def _classify_scada_value(value, config):
    """Return severity string for a reading given one alarm config.

    HIGH/HIGH_HIGH: value >= trip_value → CRITICAL; >= alarm_value → WARNING.
    LOW/LOW_LOW:   value <= trip_value → CRITICAL; <= alarm_value → WARNING.
    Otherwise → None (i.e. not crossing this config).
    """
    alarm = float(config.alarm_value) if config.alarm_value is not None else None
    trip = float(config.trip_value) if config.trip_value is not None else None
    v = float(value)

    if config.alarm_type in (ScadaAlarmConfig.AlarmType.HIGH, ScadaAlarmConfig.AlarmType.HIGH_HIGH):
        if trip is not None and v >= trip:
            return 'CRITICAL'
        if alarm is not None and v >= alarm:
            return 'WARNING'
    elif config.alarm_type in (ScadaAlarmConfig.AlarmType.LOW, ScadaAlarmConfig.AlarmType.LOW_LOW):
        if trip is not None and v <= trip:
            return 'CRITICAL'
        if alarm is not None and v <= alarm:
            return 'WARNING'
    return None


_SEVERITY_RANK = {None: 0, 'WARNING': 1, 'CRITICAL': 2}


def evaluate_scada_reading(reading):
    """Compare reading.value against every active ScadaAlarmConfig matching
    (equipment, parameter=tag_name) and set reading.severity + alarm_triggered.

    Returns the severity string or None. Also creates/resolves the Alert.
    """
    configs = list(
        ScadaAlarmConfig.objects.filter(
            equipment=reading.equipment,
            parameter=reading.tag_name,
            is_active=True,
        )
    )

    worst_severity = None
    hit_config = None
    for cfg in configs:
        sev = _classify_scada_value(reading.value, cfg)
        if _SEVERITY_RANK.get(sev, 0) > _SEVERITY_RANK.get(worst_severity, 0):
            worst_severity = sev
            hit_config = cfg

    reading.severity = worst_severity
    reading.alarm_triggered = hit_config
    reading.save(update_fields=['severity', 'alarm_triggered'])

    create_scada_alert(reading)
    return worst_severity
