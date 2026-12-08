"""
Dashboard and KPI endpoints for each role.
"""
from datetime import timedelta

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess

from assets.models import Equipment
from core.models import Division
from inventory.models import StockLevel

from .models import WorkOrder
from .services import calculate_company_kpis, calculate_division_kpis, calculate_equipment_kpis


@extend_schema(
    responses={200: dict},
    description='Executive dashboard for superintendents with company-wide KPIs.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def superintendent_dashboard(request):
    """Company-wide executive dashboard."""
    company = request.user.company
    now = timezone.now()

    kpis = calculate_company_kpis(company)

    # Critical/overdue WOs needing attention
    critical_wos = WorkOrder.objects.filter(
        company=company,
        status__in=['REQUESTED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).filter(
        Q(priority='CRITICAL') | Q(window_end__lt=now)
    ).select_related('equipment', 'assigned_to', 'division').order_by('window_end')[:10]

    critical_wo_data = [
        {
            'id': str(wo.id),
            'number': wo.number,
            'title': wo.title,
            'status': wo.status,
            'priority': wo.priority,
            'equipment_code': wo.equipment.code,
            'equipment_name': wo.equipment.name,
            'division_name': wo.division.name,
            'assigned_to_name': wo.assigned_to.get_full_name() if wo.assigned_to else None,
            'window_end': wo.window_end.isoformat(),
            'is_overdue': now > wo.window_end,
        }
        for wo in critical_wos
    ]

    # Low stock count
    low_stock_count = StockLevel.objects.filter(
        spare_part__company=company,
        quantity_on_hand__lt=F('min_stock'),
    ).count()

    # PM compliance last 12 months (monthly)
    monthly_compliance = []
    for i in range(11, -1, -1):
        month_start = (now - timedelta(days=30 * i)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if i > 0:
            month_end = (now - timedelta(days=30 * (i - 1))).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            month_end = now

        pm_wos = WorkOrder.objects.filter(
            company=company,
            maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'],
            window_ideal__gte=month_start,
            window_ideal__lt=month_end,
        )
        pm_total = pm_wos.count()
        pm_on_time = pm_wos.filter(
            Q(status__in=['COMPLETED', 'VERIFIED', 'CLOSED']),
            completed_at__lte=F('window_end'),
        ).count()
        compliance = (pm_on_time / pm_total * 100) if pm_total > 0 else None
        monthly_compliance.append({
            'month': month_start.strftime('%Y-%m'),
            'compliance_pct': round(compliance, 1) if compliance is not None else None,
            'total': pm_total,
            'on_time': pm_on_time,
        })

    # Lubrication compliance (if module exists AND el profile lo usa).
    # Para WATER_UTILITY la lubricación se trata como paso de checklist en
    # OTs preventivas, no como módulo formal — el sidebar la oculta y este
    # KPI también queda en None para no mostrar info de un módulo no usado.
    # Espejo del mapping de frontend/src/config/industryProfiles.ts.
    PROFILES_WITHOUT_LUBRICATION = {'WATER_UTILITY'}
    lubrication_compliance = None
    if company.industry_profile not in PROFILES_WITHOUT_LUBRICATION:
        try:
            from lubrication.services import calculate_lubrication_compliance
            lubrication_compliance = calculate_lubrication_compliance(company=company)
        except ImportError:
            pass

    # Predictive health summary (if module exists)
    predictive_summary = None
    try:
        from predictive.services import get_equipment_health_summary
        from predictive.models import PredictiveReading
        health = get_equipment_health_summary(company)
        critical_readings = PredictiveReading.objects.filter(
            point__equipment__area__division__company=company,
            condition__in=['WARNING', 'CRITICAL'],
            reading_date__gte=now - timedelta(days=90),
        ).count()
        predictive_summary = {
            'monitored_equipment': len(health.get('equipment', [])),
            'alert_count': critical_readings,
        }
    except ImportError:
        pass

    # Upcoming shutdowns (if module exists)
    upcoming_shutdowns = []
    try:
        from shutdowns.models import PlannedShutdown
        upcoming = PlannedShutdown.objects.filter(
            company=company,
            status__in=['DRAFT', 'PLANNING', 'APPROVED', 'IN_PREPARATION', 'IN_EXECUTION'],
        ).order_by('planned_start')[:5]
        upcoming_shutdowns = [
            {
                'id': str(s.id), 'code': s.code, 'name': s.name,
                'status': s.status, 'shutdown_type': s.shutdown_type,
                'planned_start': s.planned_start.isoformat(),
                'days_until': (s.planned_start.date() - now.date()).days,
            }
            for s in upcoming
        ]
    except ImportError:
        pass

    # Active alerts count
    from core.models import Alert
    active_alerts = Alert.objects.filter(
        company=company, is_resolved=False,
    ).values('severity').annotate(count=Count('id'))
    alert_summary = {r['severity']: r['count'] for r in active_alerts}

    return Response({
        'company': {
            'id': str(company.id),
            'name': company.name,
            'industry': company.industry,
            'industry_profile': company.industry_profile,
        },
        'kpis': kpis,
        'critical_work_orders': critical_wo_data,
        'low_stock_count': low_stock_count,
        'monthly_compliance': monthly_compliance,
        'lubrication_compliance': lubrication_compliance,
        'predictive_summary': predictive_summary,
        'upcoming_shutdowns': upcoming_shutdowns,
        'alert_summary': alert_summary,
    })


@extend_schema(
    responses={200: dict},
    description='Operational dashboard for supervisors with their division data.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def supervisor_dashboard(request):
    """Division-level operational dashboard for supervisors."""
    user = request.user
    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = today_start + timedelta(days=7)

    # Determine division
    division = user.division
    if not division:
        divisions = Division.objects.filter(company=user.company_id)
        division = divisions.first()

    if not division:
        return Response({'detail': 'No division assigned.'}, status=400)

    # Division KPIs
    kpis = calculate_division_kpis(division)

    # My team today
    from accounts.models import User
    team = User.objects.filter(
        company=user.company_id,
        division=division,
        role='TECHNICIAN',
        is_active=True,
    ).prefetch_related('assigned_work_orders')

    team_data = []
    for tech in team:
        active_wos = WorkOrder.objects.filter(
            assigned_to=tech,
            status__in=['SCHEDULED', 'IN_PROGRESS'],
            window_start__lte=week_end,
        ).count()
        current_wo = WorkOrder.objects.filter(
            assigned_to=tech, status='IN_PROGRESS',
        ).first()
        team_data.append({
            'id': str(tech.id),
            'name': tech.get_full_name(),
            'employee_code': tech.employee_code,
            'assigned_count': active_wos,
            'status': 'working' if current_wo else 'available',
            'current_task': current_wo.number if current_wo else None,
        })

    # This shift's WOs
    shift_wos = WorkOrder.objects.filter(
        division=division,
        window_start__lte=week_end,
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'RESCHEDULED'],
    ).select_related('equipment', 'assigned_to').order_by('window_ideal')

    shift_wo_data = [
        {
            'id': str(wo.id),
            'number': wo.number,
            'title': wo.title,
            'status': wo.status,
            'priority': wo.priority,
            'maintenance_type': wo.maintenance_type,
            'equipment_code': wo.equipment.code,
            'equipment_name': wo.equipment.name,
            'assigned_to_name': wo.assigned_to.get_full_name() if wo.assigned_to else None,
            'window_start': wo.window_start.isoformat(),
            'window_ideal': wo.window_ideal.isoformat(),
            'window_end': wo.window_end.isoformat(),
            'is_overdue': now > wo.window_end,
        }
        for wo in shift_wos[:50]
    ]

    # Pending approval (completed, needs closing)
    pending_approval = WorkOrder.objects.filter(
        division=division,
        status='COMPLETED',
    ).select_related('equipment', 'assigned_to').count()

    # Alerts
    unassigned = WorkOrder.objects.filter(
        division=division,
        assigned_to__isnull=True,
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED'],
    ).count()

    overdue = WorkOrder.objects.filter(
        division=division,
        window_end__lt=now,
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).count()

    return Response({
        'division': {'id': str(division.id), 'name': division.name, 'code': division.code},
        'kpis': kpis,
        'team': team_data,
        'work_orders': shift_wo_data,
        'pending_approval_count': pending_approval,
        'alerts': {
            'unassigned_count': unassigned,
            'overdue_count': overdue,
        },
    })


@extend_schema(
    responses={200: dict},
    description='Field dashboard for technicians with their assigned tasks.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def technician_dashboard(request):
    """Personal task list dashboard for technicians."""
    user = request.user
    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)
    week_end = today_start + timedelta(days=7)

    # Today's tasks
    today_wos = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
        window_start__lte=today_end,
    ).select_related('equipment', 'procedure', 'division').order_by('window_ideal')

    # This week's tasks (excluding today)
    week_wos = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['SCHEDULED', 'PLANNED'],
        window_start__gt=today_end,
        window_start__lte=week_end,
    ).select_related('equipment', 'procedure', 'division').order_by('window_ideal')

    from .services import get_snapshot_payload

    def serialize_tech_wo(wo):
        payload = get_snapshot_payload(wo)
        progress = None
        if payload is not None:
            progress = {
                'total': len(payload.get('steps', [])),
                'completed': wo.checklist_responses.count(),
            }
            safety_permits = payload.get('safety_permits') or []
            required_ppe = payload.get('required_ppe') or []
        elif wo.procedure:
            progress = {
                'total': wo.procedure.checklist_items.count(),
                'completed': wo.checklist_responses.count(),
            }
            safety_permits = wo.procedure.safety_permits or []
            required_ppe = wo.procedure.required_ppe or []
        else:
            safety_permits = []
            required_ppe = []
        return {
            'id': str(wo.id),
            'number': wo.number,
            'title': wo.title,
            'status': wo.status,
            'priority': wo.priority,
            'maintenance_type': wo.maintenance_type,
            'equipment_code': wo.equipment.code,
            'equipment_name': wo.equipment.name,
            'equipment_id': str(wo.equipment.id),
            'window_start': wo.window_start.isoformat(),
            'window_ideal': wo.window_ideal.isoformat(),
            'window_end': wo.window_end.isoformat(),
            'is_overdue': now > wo.window_end,
            'estimated_hours': float(wo.estimated_hours) if wo.estimated_hours else None,
            'has_procedure': wo.procedure_id is not None,
            'checklist_progress': progress,
            'safety_permits': safety_permits,
            'required_ppe': required_ppe,
        }

    # Stats
    completed_today = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['COMPLETED', 'CLOSED'],
        completed_at__gte=today_start,
        completed_at__lt=today_end,
    ).count()

    total_assigned = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).count()

    return Response({
        'today': [serialize_tech_wo(wo) for wo in today_wos],
        'this_week': [serialize_tech_wo(wo) for wo in week_wos],
        'stats': {
            'completed_today': completed_today,
            'total_pending': total_assigned,
        },
    })


@extend_schema(
    responses={200: dict},
    description='KPIs for a specific equipment.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def equipment_kpis_view(request, equipment_id):
    """KPIs for a single equipment."""
    from assets.models import Equipment
    try:
        equipment = Equipment.objects.get(
            id=equipment_id,
            area__division__company=request.user.company_id,
        )
    except Equipment.DoesNotExist:
        return Response({'detail': 'Equipment not found.'}, status=404)

    days = int(request.query_params.get('days', 365))
    kpis = calculate_equipment_kpis(equipment, days)
    kpis['equipment_id'] = str(equipment.id)
    kpis['equipment_code'] = equipment.code
    kpis['equipment_name'] = equipment.name
    return Response(kpis)


@extend_schema(
    responses={200: dict},
    description='KPIs for a specific division.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def division_kpis_view(request, division_id):
    """KPIs for a single division."""
    try:
        division = Division.objects.get(
            id=division_id,
            company=request.user.company_id,
        )
    except Division.DoesNotExist:
        return Response({'detail': 'Division not found.'}, status=404)

    days = int(request.query_params.get('days', 365))
    kpis = calculate_division_kpis(division, days)
    kpis['division_id'] = str(division.id)
    kpis['division_name'] = division.name
    return Response(kpis)


@extend_schema(
    responses={200: dict},
    description='PM compliance report.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def compliance_report(request):
    """PM compliance report with breakdown by plan and equipment."""
    company = request.user.company
    now = timezone.now()
    days = int(request.query_params.get('days', 90))
    since = now - timedelta(days=days)

    from .models import MaintenancePlan

    plans = MaintenancePlan.objects.filter(
        company=company, is_active=True,
        maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'],
    )

    plan_data = []
    for plan in plans:
        wos = WorkOrder.objects.filter(plan=plan, window_ideal__gte=since)
        total = wos.count()
        on_time = wos.filter(
            Q(status__in=['COMPLETED', 'VERIFIED', 'CLOSED']),
            completed_at__lte=F('window_end'),
        ).count()
        late = wos.filter(
            Q(status__in=['COMPLETED', 'VERIFIED', 'CLOSED']),
            completed_at__gt=F('window_end'),
        ).count()
        pending = wos.filter(
            status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'RESCHEDULED'],
        ).count()

        plan_data.append({
            'plan_code': plan.code,
            'plan_name': plan.name,
            'maintenance_type': plan.maintenance_type,
            'total': total,
            'on_time': on_time,
            'late': late,
            'pending': pending,
            'compliance_pct': round(on_time / total * 100, 1) if total > 0 else None,
        })

    return Response({
        'period_days': days,
        'plans': plan_data,
    })


@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def compliance_report_export(request):
    """Return the compliance report as an Excel workbook."""
    from django.http import HttpResponse

    from .export import render_compliance_xlsx

    company = request.user.company
    now = timezone.now()
    days = int(request.query_params.get('days', 90))
    since = now - timedelta(days=days)

    from .models import MaintenancePlan

    plans = MaintenancePlan.objects.filter(
        company=company, is_active=True,
        maintenance_type__in=['PM_TIME', 'PM_USAGE', 'PM_CONDITION'],
    )
    plan_data = []
    total_all = on_time_all = 0
    for plan in plans:
        wos = WorkOrder.objects.filter(plan=plan, window_ideal__gte=since)
        total = wos.count()
        on_time = wos.filter(
            Q(status__in=['COMPLETED', 'VERIFIED', 'CLOSED']),
            completed_at__lte=F('window_end'),
        ).count()
        total_all += total
        on_time_all += on_time
        plan_data.append({
            'plan_code': plan.code,
            'plan_name': plan.name,
            'total': total,
            'on_time': on_time,
            'compliance_pct': round(on_time / total * 100, 1) if total else None,
        })

    payload = {
        'date_from': since.date().isoformat(),
        'date_to': now.date().isoformat(),
        'summary': {
            'total': total_all,
            'on_time': on_time_all,
            'compliance_pct': round(on_time_all / total_all * 100, 1) if total_all else None,
        },
        'breakdown': plan_data,
    }
    content = render_compliance_xlsx(payload)
    response = HttpResponse(
        content,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = (
        f'attachment; filename="compliance_{now.strftime("%Y%m%d")}.xlsx"'
    )
    return response


@extend_schema(
    responses={200: dict},
    description='Failure mode Pareto + equipment/category breakdown for corrective WOs.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def failure_modes_report(request):
    """Aggregate corrective work orders by failure mode, equipment and ISO category.

    Query params:
      - period (int, default 30): window in days, capped at [1, 365].
      - division (uuid, optional): restrict to a specific division.
      - equipment (uuid, optional): restrict to a specific equipment.

    All filters are validated against the caller's company. Returns structured
    lists; an empty company (no corrective WOs in window) gets `total_corrective_wos=0`
    and empty lists instead of a 500.
    """
    company = request.user.company
    now = timezone.now()

    # --- period validation ------------------------------------------------
    raw_period = request.query_params.get('period', '30')
    try:
        period = int(raw_period)
    except (TypeError, ValueError):
        return Response({'period': 'Invalid integer.'}, status=400)
    if period < 1 or period > 365:
        return Response({'period': 'Must be between 1 and 365.'}, status=400)

    since = now - timedelta(days=period)

    # --- optional division / equipment filters ----------------------------
    division_id = request.query_params.get('division')
    division = None
    if division_id:
        try:
            division = Division.objects.get(id=division_id, company=company)
        except (Division.DoesNotExist, ValueError):
            return Response({'division': 'Not found in this company.'}, status=400)

    equipment_id = request.query_params.get('equipment')
    equipment = None
    if equipment_id:
        try:
            equipment = Equipment.objects.get(
                id=equipment_id,
                area__division__company=company,
            )
        except (Equipment.DoesNotExist, ValueError):
            return Response({'equipment': 'Not found in this company.'}, status=400)

    # --- base queryset: closed corrective WOs in window -------------------
    qs = WorkOrder.objects.filter(
        company=company,
        maintenance_type__startswith='CM_',
        status__in=['COMPLETED', 'VERIFIED', 'CLOSED'],
        completed_at__gte=since,
    )
    if division is not None:
        qs = qs.filter(division=division)
    if equipment is not None:
        qs = qs.filter(equipment=equipment)

    total_corrective = qs.count()

    # --- top failure modes (Pareto) ---------------------------------------
    classified = qs.filter(failure_code__isnull=False)
    top_modes_raw = list(
        classified.values(
            'failure_code_id',
            'failure_code__code',
            'failure_code__description',
            'failure_code__category',
        )
        .annotate(
            count=Count('id'),
            mttr_hours=Avg('actual_hours'),
        )
        .order_by('-count')[:10]
    )
    classified_total = sum(row['count'] for row in top_modes_raw)
    top_failure_modes = [
        {
            'failure_code_id': str(row['failure_code_id']),
            'code': row['failure_code__code'],
            'description': row['failure_code__description'],
            'category': row['failure_code__category'],
            'count': row['count'],
            'share_pct': (
                round(row['count'] / classified_total * 100, 1)
                if classified_total
                else 0.0
            ),
            'mttr_hours': (
                round(float(row['mttr_hours']), 1)
                if row['mttr_hours'] is not None
                else None
            ),
        }
        for row in top_modes_raw
    ]

    # --- by equipment (wo_count, mtbf, top mode) --------------------------
    period_hours = period * 24
    equipment_rows = list(
        qs.values('equipment_id', 'equipment__code', 'equipment__name')
        .annotate(wo_count=Count('id'))
        .order_by('-wo_count')[:20]
    )

    top_mode_per_equipment = {}
    if equipment_rows:
        equipment_ids = [row['equipment_id'] for row in equipment_rows]
        equip_mode_rows = (
            classified.filter(equipment_id__in=equipment_ids)
            .values('equipment_id', 'failure_code__code', 'failure_code__description')
            .annotate(c=Count('id'))
            .order_by('equipment_id', '-c')
        )
        for row in equip_mode_rows:
            eq_id = row['equipment_id']
            if eq_id in top_mode_per_equipment:
                continue  # already picked highest for this equipment
            top_mode_per_equipment[eq_id] = {
                'code': row['failure_code__code'],
                'description': row['failure_code__description'],
            }

    by_equipment = [
        {
            'equipment_id': str(row['equipment_id']),
            'code': row['equipment__code'],
            'name': row['equipment__name'],
            'wo_count': row['wo_count'],
            'mtbf_hours': (
                round(period_hours / row['wo_count'], 1) if row['wo_count'] else None
            ),
            'top_mode_code': top_mode_per_equipment.get(row['equipment_id'], {}).get('code'),
            'top_mode_description': top_mode_per_equipment.get(row['equipment_id'], {}).get('description'),
        }
        for row in equipment_rows
    ]

    # --- by ISO category --------------------------------------------------
    category_rows = list(
        classified.values('failure_code__category')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    by_category = {row['failure_code__category']: row['count'] for row in category_rows}

    return Response({
        'period_days': period,
        'since': since.isoformat(),
        'total_corrective_wos': total_corrective,
        'classified_count': classified_total,
        'unclassified_count': total_corrective - classified_total,
        'top_failure_modes': top_failure_modes,
        'by_equipment': by_equipment,
        'by_category': by_category,
        'filters': {
            'division_id': str(division.id) if division else None,
            'equipment_id': str(equipment.id) if equipment else None,
        },
    })


@extend_schema(
    responses={200: dict},
    description='Maintenance cost report.',
)
@api_view(['GET'])
@permission_classes([HasCompanyAccess])
def cost_report(request):
    """Maintenance cost report by division and equipment."""
    company = request.user.company
    now = timezone.now()
    days = int(request.query_params.get('days', 365))
    since = now - timedelta(days=days)

    from inventory.models import SparePartUsage

    # Cost by division
    division_costs = (
        SparePartUsage.objects.filter(
            work_order__company=company,
            work_order__created_at__gte=since,
        )
        .values('work_order__division__id', 'work_order__division__name')
        .annotate(total_cost=Sum(F('quantity_used') * F('unit_cost_at_usage')))
        .order_by('-total_cost')
    )

    # Cost by equipment (top 10)
    equipment_costs = (
        SparePartUsage.objects.filter(
            work_order__company=company,
            work_order__created_at__gte=since,
        )
        .values('work_order__equipment__id', 'work_order__equipment__code', 'work_order__equipment__name')
        .annotate(total_cost=Sum(F('quantity_used') * F('unit_cost_at_usage')))
        .order_by('-total_cost')[:10]
    )

    # Labor hours by type
    labor_by_type = (
        WorkOrder.objects.filter(
            company=company, created_at__gte=since,
            status__in=['COMPLETED', 'CLOSED'],
        )
        .values('maintenance_type')
        .annotate(
            total_hours=Sum('actual_hours'),
            count=Count('id'),
        )
        .order_by('-total_hours')
    )

    return Response({
        'period_days': days,
        'by_division': [
            {
                'division_id': str(d['work_order__division__id']),
                'division_name': d['work_order__division__name'],
                'total_cost': float(d['total_cost'] or 0),
            }
            for d in division_costs
        ],
        'by_equipment': [
            {
                'equipment_id': str(e['work_order__equipment__id']),
                'equipment_code': e['work_order__equipment__code'],
                'equipment_name': e['work_order__equipment__name'],
                'total_cost': float(e['total_cost'] or 0),
            }
            for e in equipment_costs
        ],
        'labor_by_type': [
            {
                'maintenance_type': l['maintenance_type'],
                'total_hours': float(l['total_hours'] or 0),
                'count': l['count'],
            }
            for l in labor_by_type
        ],
    })
