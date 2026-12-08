"""
Business logic for lubrication compliance and oil analysis evaluation.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Max, Q
from django.utils import timezone
from core.models import Alert


from .models import (
    LubricationExecution,
    LubricationPoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)


def create_oil_analysis_alert(instance):
    """Crea o resuelve alertas de análisis de aceite."""
    if not instance.overall_condition or instance.overall_condition == 'NORMAL':
        Alert.objects.filter(
            source_type='oil_analysis_sample',
            source_id=instance.id,
        ).update(is_resolved=True)
        return

    equipment = instance.lubrication_point.equipment
    company = equipment.area.division.company

    severity_map = {
        'WATCH': Alert.Severity.WARNING,
        'ALERT': Alert.Severity.ALERT,
        'CRITICAL': Alert.Severity.CRITICAL,
    }

    title = f'Análisis de aceite {instance.overall_condition}: {equipment.code}'
    message = (
        f'Muestra {instance.sample_number} en equipo {equipment.code} '
        f'presenta condición {instance.overall_condition}. '
    )
    if instance.recommended_action:
        message += f'Acción: {instance.recommended_action}'

    Alert.objects.update_or_create(
        source_type='oil_analysis_sample',
        source_id=instance.id,
        defaults=dict(
            company=company,
            category=Alert.Category.OIL_ANALYSIS,
            severity=severity_map.get(instance.overall_condition, Alert.Severity.INFO),
            title=title,
            message=message,
            equipment=equipment,
            is_resolved=False,
        ),
    )


def evaluate_oil_sample(sample):
    """
    Compare oil analysis results against thresholds and set overall_condition.
    Returns the condition string.
    """
    thresholds = OilAnalysisThreshold.objects.filter(
        lubricant=sample.lubrication_point.lubricant,
    )

    param_map = {
        'VISCOSITY_40': sample.viscosity_40,
        'VISCOSITY_100': sample.viscosity_100,
        'TAN': sample.tan_value,
        'TBN': sample.tbn_value,
        'WATER': sample.water_content_pct,
        'FE': Decimal(str(sample.fe_ppm)) if sample.fe_ppm is not None else None,
        'CU': Decimal(str(sample.cu_ppm)) if sample.cu_ppm is not None else None,
        'CR': Decimal(str(sample.cr_ppm)) if sample.cr_ppm is not None else None,
        'AL': Decimal(str(sample.al_ppm)) if sample.al_ppm is not None else None,
        'SI': Decimal(str(sample.si_ppm)) if sample.si_ppm is not None else None,
    }

    severity_order = {'NORMAL': 0, 'WATCH': 1, 'ALERT': 2, 'CRITICAL': 3}
    worst = 'NORMAL'

    for th in thresholds:
        value = param_map.get(th.parameter)
        if value is None:
            continue

        if th.critical_max is not None and value > th.critical_max:
            worst = 'CRITICAL'
            break
        if th.critical_min is not None and value < th.critical_min:
            worst = 'CRITICAL'
            break
        if th.warning_max is not None and value > th.warning_max:
            if severity_order.get('ALERT', 0) > severity_order.get(worst, 0):
                worst = 'ALERT'
        if th.warning_min is not None and value < th.warning_min:
            if severity_order.get('ALERT', 0) > severity_order.get(worst, 0):
                worst = 'ALERT'

    sample.overall_condition = worst
    sample.status = 'ANALYZED'

    if worst == 'CRITICAL':
        sample.recommended_action = 'Cambio inmediato de aceite. Inspeccionar causa raíz de degradación.'
        sample.status = 'ACTION_REQUIRED'
    elif worst == 'ALERT':
        sample.recommended_action = 'Programar cambio de aceite. Monitorear con mayor frecuencia.'
        sample.status = 'ACTION_REQUIRED'
    elif worst == 'WATCH':
        sample.recommended_action = 'Monitorear en próximo muestreo. Sin acción inmediata.'

    sample.results_received_at = timezone.now()
    sample.save()

    # Notificación explícita
    create_oil_analysis_alert(sample)
    return worst


def calculate_lubrication_compliance(division=None, company=None, days=30):
    """
    Calculate lubrication compliance percentage.
    A point is compliant if it was lubricated within its frequency window.
    """
    now = timezone.now()
    since = now - timedelta(days=days)

    points_qs = LubricationPoint.objects.filter(is_active=True)
    if division:
        points_qs = points_qs.filter(equipment__area__division=division)
    elif company:
        points_qs = points_qs.filter(equipment__area__division__company=company)

    total_points = points_qs.count()
    if total_points == 0:
        return {'compliance_pct': 100, 'total_points': 0, 'compliant': 0, 'overdue': 0}

    # Optimización: Usar anotación para obtener la última ejecución en una sola query
    from django.db.models import OuterRef, Subquery
    
    last_exec_subquery = LubricationExecution.objects.filter(
        point=OuterRef('pk'), status='COMPLETED'
    ).order_by('-executed_at').values('executed_at')[:1]

    points_with_last = points_qs.annotate(last_exec_date=Subquery(last_exec_subquery))
    
    compliant = 0
    for p in points_with_last:
        if p.last_exec_date and (not p.frequency_days or p.last_exec_date + timedelta(days=p.frequency_days) >= now):
            compliant += 1

    overdue = total_points - compliant
    compliance_pct = round(compliant / total_points * 100, 1) if total_points > 0 else 100.0

    return {
        'compliance_pct': compliance_pct,
        'total_points': total_points,
        'compliant': compliant,
        'overdue': overdue,
    }


def get_overdue_points(division=None, company=None):
    """Get list of lubrication points that are overdue."""
    now = timezone.now()
    points_qs = LubricationPoint.objects.filter(is_active=True, frequency_days__isnull=False)

    if division:
        points_qs = points_qs.filter(equipment__area__division=division)
    elif company:
        points_qs = points_qs.filter(equipment__area__division__company=company)

    overdue = []
    for point in points_qs.select_related('equipment', 'lubricant'):
        last_exec = LubricationExecution.objects.filter(
            point=point, status='COMPLETED',
        ).order_by('-executed_at').first()

        if not last_exec:
            days_overdue = point.frequency_days  # Never lubricated
        else:
            due_date = last_exec.executed_at + timedelta(days=point.frequency_days)
            if now > due_date:
                days_overdue = (now - due_date).days
            else:
                continue

        overdue.append({
            'point_id': str(point.id),
            'point_code': point.code,
            'point_name': point.name,
            'equipment_code': point.equipment.code,
            'equipment_name': point.equipment.name,
            'lubricant_name': point.lubricant.name,
            'frequency_type': point.frequency_type,
            'frequency_days': point.frequency_days,
            'days_overdue': days_overdue,
            'last_execution': last_exec.executed_at.isoformat() if last_exec else None,
        })

    return sorted(overdue, key=lambda x: -x['days_overdue'])
