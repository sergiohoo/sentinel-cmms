"""
Business logic for planned shutdowns.
- Critical path calculation
- Readiness check (resources, spare parts, permits)
- Gantt data generation
"""
from collections import defaultdict

from django.utils import timezone

from .models import PlannedShutdown, ShutdownWorkOrder


def calculate_critical_path(shutdown):
    """
    Calculate the critical path: the longest chain of dependent tasks.
    Returns list of ShutdownWorkOrder IDs on the critical path and total duration.
    Uses a simple forward/backward pass algorithm.
    """
    swo_list = list(
        ShutdownWorkOrder.objects.filter(shutdown=shutdown)
        .select_related('work_order', 'phase')
        .prefetch_related('depends_on')
    )

    if not swo_list:
        return {'critical_path': [], 'total_hours': 0}

    # Build adjacency and duration maps
    durations = {}
    deps = defaultdict(list)  # swo_id -> list of dependency swo_ids
    all_ids = set()

    for swo in swo_list:
        sid = str(swo.id)
        all_ids.add(sid)
        durations[sid] = float(swo.work_order.estimated_hours or 2)
        for dep in swo.depends_on.all():
            deps[sid].append(str(dep.id))

    # Forward pass: earliest start/finish
    earliest_start = {}
    earliest_finish = {}

    def calc_es(sid):
        if sid in earliest_start:
            return earliest_start[sid]
        if not deps[sid]:
            earliest_start[sid] = 0
        else:
            earliest_start[sid] = max(calc_es(d) + durations[d] for d in deps[sid])
        earliest_finish[sid] = earliest_start[sid] + durations[sid]
        return earliest_start[sid]

    for sid in all_ids:
        calc_es(sid)

    if not earliest_finish:
        return {'critical_path': [], 'total_hours': 0}

    project_duration = max(earliest_finish.values())

    # Backward pass: latest start/finish
    latest_finish = {}
    latest_start = {}
    reverse_deps = defaultdict(list)
    for sid in all_ids:
        for d in deps[sid]:
            reverse_deps[d].append(sid)

    def calc_lf(sid):
        if sid in latest_finish:
            return latest_finish[sid]
        if not reverse_deps[sid]:
            latest_finish[sid] = project_duration
        else:
            latest_finish[sid] = min(calc_ls(s) for s in reverse_deps[sid])
        latest_start[sid] = latest_finish[sid] - durations[sid]
        return latest_finish[sid]

    def calc_ls(sid):
        if sid not in latest_start:
            calc_lf(sid)
        return latest_start[sid]

    for sid in all_ids:
        calc_lf(sid)

    # Critical path: tasks where float = 0
    critical = []
    for sid in all_ids:
        slack = latest_start.get(sid, 0) - earliest_start.get(sid, 0)
        if abs(slack) < 0.01:
            critical.append(sid)

    # Mark in DB
    ShutdownWorkOrder.objects.filter(shutdown=shutdown).update(is_critical_path=False)
    ShutdownWorkOrder.objects.filter(id__in=critical).update(is_critical_path=True)

    return {
        'critical_path': critical,
        'total_hours': round(project_duration, 1),
    }


def check_readiness(shutdown):
    """
    Check if a shutdown is ready to start execution.
    Returns a readiness report with categories.
    """
    results = {
        'overall_ready': True,
        'categories': [],
    }

    # 1. Resources confirmed
    resources = shutdown.resources.all()
    total_resources = resources.count()
    confirmed_resources = resources.filter(confirmed=True).count()
    resources_ready = total_resources == 0 or confirmed_resources == total_resources
    results['categories'].append({
        'name': 'resources',
        'label': 'Recursos Externos',
        'ready': resources_ready,
        'detail': f'{confirmed_resources}/{total_resources} confirmados',
    })
    if not resources_ready:
        results['overall_ready'] = False

    # 2. Work orders created
    shutdown_wos = shutdown.shutdown_work_orders.select_related('work_order').all()
    total_wos = shutdown_wos.count()
    assigned_wos = sum(1 for swo in shutdown_wos if swo.work_order.assigned_to_id)
    wos_ready = total_wos > 0 and assigned_wos == total_wos
    results['categories'].append({
        'name': 'work_orders',
        'label': 'Órdenes de Trabajo',
        'ready': wos_ready,
        'detail': f'{assigned_wos}/{total_wos} asignadas',
    })
    if not wos_ready:
        results['overall_ready'] = False

    # 3. Spare parts in stock (check WOs that have spare part usages planned)
    # Simplified: check that there are no low-stock items for equipment in the shutdown
    from inventory.models import StockLevel
    from django.db.models import F
    equipment_ids = list(shutdown.equipment.values_list('id', flat=True))
    low_stock = StockLevel.objects.filter(
        spare_part__compatible_equipment__id__in=equipment_ids,
        quantity_on_hand__lt=F('min_stock'),
    ).count()
    parts_ready = low_stock == 0
    results['categories'].append({
        'name': 'spare_parts',
        'label': 'Repuestos',
        'ready': parts_ready,
        'detail': f'{low_stock} items bajo stock mínimo' if low_stock else 'Stock OK',
    })
    if not parts_ready:
        results['overall_ready'] = False

    # 4. Special permits
    permits = shutdown.special_permits or []
    permits_ready = len(permits) == 0  # Simplified: assume approved if no permits needed
    results['categories'].append({
        'name': 'permits',
        'label': 'Permisos Especiales',
        'ready': permits_ready,
        'detail': f'{len(permits)} permisos requeridos' if permits else 'Sin permisos requeridos',
    })

    # 5. Planning deadline met
    now = timezone.now().date()
    planning_ready = now <= shutdown.planning_deadline
    results['categories'].append({
        'name': 'planning',
        'label': 'Plazo de Planificación',
        'ready': planning_ready,
        'detail': f'Deadline: {shutdown.planning_deadline}',
    })
    if not planning_ready:
        results['overall_ready'] = False

    return results


def build_gantt_data(shutdown):
    """Build data structure for Gantt chart rendering."""
    phases = shutdown.phases.all().order_by('order')
    gantt_items = []

    for phase in phases:
        # Phase bar
        gantt_items.append({
            'id': f'phase-{phase.id}',
            'type': 'phase',
            'name': phase.name,
            'order': phase.order,
            'planned_start': phase.planned_start.isoformat(),
            'planned_end': phase.planned_end.isoformat(),
            'actual_start': phase.actual_start.isoformat() if phase.actual_start else None,
            'actual_end': phase.actual_end.isoformat() if phase.actual_end else None,
            'status': phase.status,
            'children': [],
        })

        # WOs within this phase
        swos = ShutdownWorkOrder.objects.filter(
            phase=phase,
        ).select_related('work_order', 'work_order__assigned_to', 'work_order__equipment').prefetch_related('depends_on')

        for swo in swos:
            wo = swo.work_order
            gantt_items[-1]['children'].append({
                'id': f'swo-{swo.id}',
                'type': 'task',
                'sequence': swo.sequence,
                'wo_number': wo.number,
                'wo_id': str(wo.id),
                'title': wo.title,
                'equipment_code': wo.equipment.code,
                'assigned_to': wo.assigned_to.get_full_name() if wo.assigned_to else None,
                'status': wo.status,
                'estimated_hours': float(wo.estimated_hours or 0),
                'planned_start': wo.window_start.isoformat(),
                'planned_end': wo.window_end.isoformat(),
                'actual_start': wo.started_at.isoformat() if wo.started_at else None,
                'actual_end': wo.completed_at.isoformat() if wo.completed_at else None,
                'is_critical_path': swo.is_critical_path,
                'depends_on': [str(d.id) for d in swo.depends_on.all()],
            })

    return gantt_items
