"""
AI agent endpoint for online mode.
Processes natural language commands with context from the user's data.
"""
import re

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from assets.models import Equipment
from core.permissions import HasCompanyAccess
from .models import WorkOrder


@extend_schema(request={'type': 'object', 'properties': {'text': {'type': 'string'}}}, responses={200: dict})
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def process_command_view(request):
    """
    Process a natural language command from the user.

    Strategy:
    1. If ANTHROPIC_API_KEY is set and the query looks like it benefits from
       Claude (complex question, analysis, report redaction), route to Claude.
    2. Otherwise (or if Claude is unavailable/rate-limited), use the fast
       deterministic regex engine with direct DB queries.

    Both paths return {text, actions, source} where source is 'claude' or 'local'.
    """
    text = request.data.get('text', '').strip()
    if not text:
        return Response({'text': 'Escribe un comando o pregunta.', 'actions': [], 'source': 'local'})

    user = request.user

    # Try Claude for complex queries (analysis, reports, open-ended questions)
    from . import ai_service
    if ai_service.is_available() and _should_use_claude(text):
        claude_result = ai_service.process_with_claude(text, user)
        if claude_result:
            return Response(claude_result)

    # Fast deterministic fallback
    result = _process(text, user)
    result.setdefault('source', 'local')
    return Response(result)


def _should_use_claude(text: str) -> bool:
    """Decide if a query should be routed to Claude vs. the local engine.

    Claude is better for: analysis, reports, open questions, cause-root
    investigation, ISO references, anything that needs reasoning.
    The local engine is better for: quick lookups, task actions, navigation.
    """
    text_lower = text.lower()
    # Queries that clearly map to local handlers — keep them fast
    local_keywords = [
        'mis tareas', 'my tasks', 'iniciar', 'start', 'pausar', 'pause',
        'terminé', 'completé', 'finished', 'done', 'ayuda', 'help',
        'ruta de lubricación', 'parada programada', 'shutdown',
    ]
    if any(kw in text_lower for kw in local_keywords):
        return False
    # Queries that benefit from Claude's reasoning
    claude_indicators = [
        'por qué', 'why', 'causa', 'cause', 'análisis', 'analysis',
        'redacta', 'redactar', 'informe', 'report', 'recomienda',
        'recommend', 'qué dice', 'iso', 'tendencia', 'trend',
        'historial', 'history', 'cuándo', 'when was', 'explica',
        'explain', '¿', 'cómo', 'how', 'sugiere', 'suggest',
        'diagnóstico', 'diagnosis', 'comparar', 'compare',
    ]
    if any(kw in text_lower for kw in claude_indicators):
        return True
    # Default: if the text is long (>80 chars), it's probably complex
    return len(text) > 80


def _process(text, user):
    text_lower = text.lower()

    # List tasks
    if _matches(text_lower, ['mis tareas', 'mis pendientes', 'my tasks', 'qué tengo', 'show tasks', 'ver tareas', 'minhas tarefas', 'minhas ordens']):
        return _list_tasks(user)

    # Equipment info
    eq_code = _extract_equipment_code(text)
    if _matches(text_lower, ['info', 'información', 'datos', 'modelo', 'marca', 'serial', 'qué es', 'informação', 'dados']):
        return _equipment_info(text, user, eq_code)

    # Start task
    if _matches(text_lower, ['iniciar', 'empezar', 'start', 'comenzar', 'arrancar', 'começar']):
        return _start_task(text, user, eq_code)

    # Pause
    if _matches(text_lower, ['pausar', 'parar', 'pause', 'stop', 'detener', 'interromper']):
        return _pause_task(user)

    # Complete
    if _matches(text_lower, ['terminé', 'completé', 'completar', 'finished', 'done', 'finalizar', 'terminei', 'concluir']):
        return _complete_task(text, user, eq_code)

    # Report issue
    if _matches(text_lower, ['reportar', 'report', 'falla', 'fuga', 'problema', 'ruido', 'vibración', 'falha', 'vazamento']):
        return _report_issue(text, user, eq_code)

    # Lubrication route
    if _matches(text_lower, ['lubricación', 'lubrication', 'engrase', 'lubricar', 'ruta de lubricación', 'lubrificação']):
        return _lubrication_route(user)

    # Oil condition
    if _matches(text_lower, ['aceite', 'oil', 'análisis de aceite', 'oil analysis', 'óleo', 'analise de óleo']):
        return _oil_condition(user, eq_code)

    # Equipment health (predictive)
    if _matches(text_lower, ['salud', 'health', 'predictivo', 'predictive', 'vibración', 'termografía', 'saúde', 'vibração']):
        return _equipment_health(user, eq_code)

    # Shutdown status
    if _matches(text_lower, ['parada', 'shutdown', 'parada programada']):
        return _shutdown_status(user)

    # Help
    if _matches(text_lower, ['ayuda', 'help', 'qué puedo', 'comandos']):
        return _help()

    # Fallback: try to find a WO or equipment
    if eq_code:
        return _equipment_info(text, user, eq_code)

    return {
        'text': 'No entendí el comando. Intenta con "mis tareas", "ayuda", o especifica un equipo.',
        'actions': [{'label': 'Ver ayuda', 'action': 'show_help'}],
    }


def _matches(text, keywords):
    return any(kw in text for kw in keywords)


def _extract_equipment_code(text):
    match = re.search(r'\b([A-Z]{2,3}-\d{2,3})\b', text, re.IGNORECASE)
    return match.group(1).upper() if match else None


def _list_tasks(user):
    wos = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'PLANNED'],
    ).select_related('equipment').order_by('window_ideal')[:20]

    if not wos:
        return {'text': 'No tienes tareas pendientes.', 'actions': []}

    lines = []
    for wo in wos:
        icon = {'IN_PROGRESS': '🔧', 'SCHEDULED': '📋', 'ON_HOLD': '⏸', 'PLANNED': '📝'}.get(wo.status, '📄')
        lines.append(f'{icon} **{wo.number}**: {wo.equipment.name} ({wo.get_status_display()})')

    text = f'Tienes **{len(wos)} tareas** pendientes:\n\n' + '\n'.join(lines)
    actions = [{'label': f'Ver {wo.number}', 'route': {'name': 'work-order-detail', 'params': {'id': str(wo.id)}}} for wo in wos[:5]]

    return {'text': text, 'actions': actions}


def _equipment_info(text, user, eq_code):
    eq = None
    if eq_code:
        eq = Equipment.objects.filter(code=eq_code, area__division__company=user.company_id).first()

    if not eq:
        # Try keyword search
        keywords = ['chancador', 'molino', 'generador', 'bomba', 'compresor', 'transformador', 'camión', 'pala', 'grúa', 'celda', 'espesador', 'ventilador', 'filtro', 'correa']
        text_lower = text.lower()
        for kw in keywords:
            if kw in text_lower:
                eq = Equipment.objects.filter(
                    name__icontains=kw, area__division__company=user.company_id,
                ).first()
                if eq:
                    break

    if not eq:
        return {'text': 'No encontré el equipo. Usa el código (ej: CH-001).', 'actions': []}

    info = f'**{eq.code}** — {eq.name}\n'
    info += f'Marca: {eq.brand} | Modelo: {eq.model}\n'
    info += f'Estado: {eq.get_status_display()} | Criticidad: {eq.get_criticality_display()}\n'
    info += f'Área: {eq.area.name}\n'
    if eq.serial_number:
        info += f'S/N: {eq.serial_number}\n'

    # Count open WOs
    open_wos = WorkOrder.objects.filter(
        equipment=eq, status__in=['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).count()
    if open_wos:
        info += f'\n📋 {open_wos} órdenes de trabajo abiertas'

    return {
        'text': info,
        'actions': [
            {'label': 'Ver detalle', 'route': {'name': 'equipment-detail', 'params': {'id': str(eq.id)}}},
        ],
    }


def _start_task(text, user, eq_code):
    wo = _find_wo(user, eq_code, status='SCHEDULED')
    if not wo:
        return {'text': 'No encontré una tarea programada para iniciar.', 'actions': []}

    return {
        'text': f'¿Iniciar **{wo.number}** en {wo.equipment.name}?',
        'actions': [
            {'label': 'Sí, iniciar', 'action': 'start_wo', 'data': {'workOrderId': str(wo.id)}},
            {'label': 'Ver detalle', 'route': {'name': 'work-order-execute', 'params': {'id': str(wo.id)}}},
        ],
    }


def _pause_task(user):
    wo = WorkOrder.objects.filter(assigned_to=user, status='IN_PROGRESS').select_related('equipment').first()
    if not wo:
        return {'text': 'No tienes tareas en progreso para pausar.', 'actions': []}

    reasons = ['Falta de repuesto', 'Condición de seguridad', 'Fin de turno', 'Otra razón']
    return {
        'text': f'¿Pausar **{wo.number}** ({wo.equipment.name})?',
        'actions': [{'label': r, 'action': 'pause_wo', 'data': {'workOrderId': str(wo.id), 'reason': r}} for r in reasons],
    }


def _complete_task(text, user, eq_code):
    wo = _find_wo(user, eq_code, status='IN_PROGRESS')
    if not wo:
        return {'text': 'No encontré una tarea en progreso para completar.', 'actions': []}

    # Check checklist (read required-step count from the WO's procedure
    # snapshot, not from the live procedure — see REFACTORING-PLAN.md
    # decision 3).
    if wo.procedure_id:
        from .services import get_snapshot_payload
        payload = get_snapshot_payload(wo)
        if payload is not None:
            required = sum(1 for s in payload.get('steps', []) if s.get('is_required'))
        elif wo.procedure:
            required = wo.procedure.checklist_items.filter(is_required=True).count()
        else:
            required = 0
        done = wo.checklist_responses.filter(template__is_required=True).count()
        if required > 0 and done < required:
            return {
                'text': f'Faltan **{required - done}** pasos obligatorios del checklist de {wo.number}.',
                'actions': [{'label': 'Ir al checklist', 'route': {'name': 'work-order-execute', 'params': {'id': str(wo.id)}}}],
            }

    return {
        'text': f'¿Completar **{wo.number}** ({wo.equipment.name})?',
        'actions': [{'label': 'Sí, completar', 'action': 'complete_wo', 'data': {'workOrderId': str(wo.id)}}],
    }


def _report_issue(text, user, eq_code):
    eq = None
    if eq_code:
        eq = Equipment.objects.filter(code=eq_code, area__division__company=user.company_id).first()

    return {
        'text': f'Reporte registrado{f" para **{eq.code}** ({eq.name})" if eq else ""}. Se creará una OT correctiva.',
        'actions': [{'label': 'Confirmar reporte', 'action': 'report_issue', 'data': {'equipmentId': str(eq.id) if eq else None, 'description': text}}],
    }


def _lubrication_route(user):
    try:
        from lubrication.models import LubricationRoute
        routes = LubricationRoute.objects.filter(
            division__company=user.company_id, is_active=True,
        ).select_related('division')[:10]
        if not routes:
            return {'text': 'No hay rutas de lubricación configuradas.', 'actions': []}
        lines = [f'- **{r.code}**: {r.name} ({r.division.name})' for r in routes]
        return {
            'text': f'**{len(routes)} rutas** de lubricación:\n\n' + '\n'.join(lines),
            'actions': [{'label': f'Ver {r.code}', 'route': {'name': 'lubrication-route', 'params': {'id': str(r.id)}}} for r in routes[:3]],
        }
    except ImportError:
        return {'text': 'Módulo de lubricación no disponible.', 'actions': []}


def _oil_condition(user, eq_code):
    try:
        from lubrication.models import OilAnalysisSample
        qs = OilAnalysisSample.objects.filter(
            lubrication_point__equipment__area__division__company=user.company_id,
            overall_condition__in=['WATCH', 'ALERT', 'CRITICAL'],
            status__in=['ANALYZED', 'ACTION_REQUIRED'],
        ).select_related('lubrication_point__equipment')
        if eq_code:
            qs = qs.filter(lubrication_point__equipment__code=eq_code)
        samples = qs.order_by('-sampled_at')[:5]
        if not samples:
            msg = f'Sin alertas de aceite' + (f' para {eq_code}' if eq_code else '') + '. Condición normal.'
            return {'text': msg, 'actions': []}
        lines = [f'- [{s.overall_condition}] {s.sample_number}: {s.lubrication_point.equipment.code} — {s.lubrication_point.name}' for s in samples]
        return {'text': f'**{len(samples)} alerta(s)** de aceite:\n\n' + '\n'.join(lines), 'actions': []}
    except ImportError:
        return {'text': 'Módulo de lubricación no disponible.', 'actions': []}


def _equipment_health(user, eq_code):
    try:
        from predictive.models import PredictiveReading, MeasurementPoint
        qs = MeasurementPoint.objects.filter(
            equipment__area__division__company=user.company_id, is_active=True,
        ).select_related('equipment', 'technique')
        if eq_code:
            qs = qs.filter(equipment__code=eq_code)
        points = qs[:15]
        if not points:
            return {'text': f'Sin puntos de monitoreo predictivo' + (f' para {eq_code}' if eq_code else '') + '.', 'actions': []}
        lines = []
        for p in points:
            latest = PredictiveReading.objects.filter(point=p).order_by('-reading_date').first()
            cond = latest.condition if latest else 'Sin lectura'
            val = f'{latest.value} {p.unit}' if latest else ''
            lines.append(f'- {p.equipment.code} / {p.code}: {val} [{cond}]')
        return {'text': '\n'.join(lines), 'actions': []}
    except ImportError:
        return {'text': 'Módulo predictivo no disponible.', 'actions': []}


def _shutdown_status(user):
    try:
        from shutdowns.models import PlannedShutdown
        upcoming = PlannedShutdown.objects.filter(
            company=user.company_id,
            status__in=['DRAFT', 'PLANNING', 'APPROVED', 'IN_PREPARATION', 'IN_EXECUTION'],
        ).order_by('planned_start')[:5]
        if not upcoming:
            return {'text': 'No hay paradas programadas próximas.', 'actions': []}
        from django.utils import timezone
        now = timezone.now()
        lines = []
        for s in upcoming:
            days = (s.planned_start.date() - now.date()).days
            lines.append(f'- **{s.code}**: {s.name} ({s.status}) — en {days} días')
        return {
            'text': f'**{len(upcoming)} parada(s)** programada(s):\n\n' + '\n'.join(lines),
            'actions': [{'label': f'Ver {s.code}', 'route': {'name': 'shutdown-detail', 'params': {'id': str(s.id)}}} for s in upcoming[:2]],
        }
    except ImportError:
        return {'text': 'Módulo de paradas no disponible.', 'actions': []}


def _help():
    return {
        'text': '''Puedo ayudarte con:

- **"Mis tareas"** — Ver tus tareas pendientes
- **"Info del CH-001"** — Datos de un equipo
- **"Iniciar tarea del generador"** — Comenzar un trabajo
- **"Pausar tarea"** — Pausar por falta de repuesto, etc.
- **"Terminé con el generador"** — Completar tarea
- **"El generador tiene fuga"** — Reportar problema
- **"Mi ruta de lubricación"** — Ver rutas de lubricación
- **"¿Cómo está el aceite del CH-001?"** — Condición del aceite
- **"Salud del molino SAG"** — Estado predictivo
- **"Próxima parada programada"** — Info de shutdowns''',
        'actions': [],
    }


def _find_wo(user, eq_code=None, status=None):
    qs = WorkOrder.objects.filter(assigned_to=user).select_related('equipment', 'procedure')
    if status:
        qs = qs.filter(status=status)
    if eq_code:
        qs = qs.filter(equipment__code=eq_code)
    return qs.order_by('window_ideal').first()
