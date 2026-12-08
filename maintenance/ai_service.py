"""
MiningAssistant — Claude-powered AI service for mining maintenance.

When ANTHROPIC_API_KEY is set, this service handles natural-language queries
by calling Claude with rich context from the user's CMMS data. When the key
is missing, the endpoint falls back to the regex-based _process() in ai_views.

Design decisions:
- System prompt is specialized for Chilean/Peruvian copper mining crushing
  plants, with ISO 14224 failure taxonomy and ISO 10816-3 vibration standards.
- Context is injected per-request: the user's active WOs, recent alerts,
  equipment they're working on, and their role. Claude never invents CMMS
  data — it always works with what's provided.
- Responses are structured as {text, actions, source} so the frontend can
  render action buttons and show whether the answer came from Claude or local.
- Cache and rate limiting are kept simple (Django cache + per-user counter).
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)


def _get_rate_limit() -> int:
    return int(getattr(settings, 'AI_RATE_LIMIT_PER_HOUR', 30))


def _get_cache_ttl() -> int:
    return int(getattr(settings, 'AI_CACHE_TTL_SECONDS', 3600))


def _get_model() -> str:
    return getattr(settings, 'AI_MODEL', 'claude-sonnet-4-6')


def is_available() -> bool:
    """Check if the Claude API is configured."""
    return bool(getattr(settings, 'ANTHROPIC_API_KEY', None))


def process_with_claude(text: str, user: Any) -> dict | None:
    """
    Process a natural-language query using Claude.

    Returns a dict {text, actions, source} or None if Claude is unavailable
    or rate-limited (caller should fall back to the local engine).
    """
    if not is_available():
        return None

    # Rate limiting
    rate_key = f'ai_rate:{user.id}'
    current = cache.get(rate_key, 0)
    if current >= _get_rate_limit():
        logger.info('AI rate limit reached for user %s', user.username)
        return None
    cache.set(rate_key, current + 1, timeout=3600)

    # Cache check (same user + same text within TTL)
    cache_key = _cache_key(user, text)
    cached = cache.get(cache_key)
    if cached:
        return cached

    try:
        result = _call_claude(text, user)
        if result:
            cache.set(cache_key, result, timeout=_get_cache_ttl())
            _log_interaction(user, text, result)
        return result
    except Exception:
        logger.exception('Claude API error for user %s', user.username)
        return None


def _call_claude(text: str, user: Any) -> dict:
    """Build the prompt with CMMS context and call the Anthropic API."""
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    system_prompt = _build_system_prompt(user)
    context_block = _build_context(user)

    user_message = text
    if context_block:
        user_message = f'{context_block}\n\n---\nConsulta del técnico: {text}'

    response = client.messages.create(
        model=_get_model(),
        max_tokens=800,
        system=system_prompt,
        messages=[{'role': 'user', 'content': user_message}],
    )

    response_text = response.content[0].text if response.content else ''

    return {
        'text': response_text,
        'actions': [],
        'source': 'claude',
    }


def _build_system_prompt(user: Any) -> str:
    """System prompt specialized per industry_profile of the user's company."""
    company = user.company
    profile = getattr(company, 'industry_profile', 'OTHER') if company else 'OTHER'

    base = """Eres el asistente de mantenimiento de Sentinel CMMS. Tu usuario es un profesional de mantenimiento industrial en Chile/Perú.

REGLAS ESTRICTAS:
1. Responde siempre en español chileno profesional (técnico pero accesible).
2. NUNCA inventes datos del CMMS — solo usa la información que se te proporciona en el contexto.
3. Si no tienes datos suficientes para responder, di exactamente qué información necesitas o sugiere abrir la pantalla correspondiente en el sistema.
4. Sé conciso: los técnicos están en terreno, a menudo con guantes y polvo. Máximo 3-4 párrafos.
5. Prioriza SIEMPRE la seguridad. Si el usuario reporta una condición peligrosa, recomienda detener el equipo y seguir el protocolo LOTO.
6. Usa terminología estándar de la industria: OT (orden de trabajo), PM (preventivo), CM (correctivo), PdM (predictivo), MTBF, MTTR, DM (disponibilidad mecánica).
"""

    if profile == 'MINING_CRUSHING':
        base += """
ESPECIALIZACIÓN: Planta de chancado de cobre (primario giratorio + conos secundarios/terciarios).
- Conoces equipos Metso Superior MKIII, Nordberg MP1000/HP800.
- Conoces ISO 10816-3 para vibraciones (alarma 4.5 mm/s RMS, trip 7.1 mm/s para Clase III).
- Conoces ISO 14224 para taxonomía de fallas en equipos rotativos.
- Conoces especificaciones de lubricación: ISO VG 220 cárter, ISO VG 68 hidráulico, NLGI 2 EP para engrase.
- Conoces DS N°132 (Reglamento de Seguridad Minera de Chile) y procedimientos LOTO.
- KPIs de referencia: DM ≥92%, MTBF >720h, MTTR <4h, cumplimiento PM ≥95%, mant. no programado <15%.
- Fallas comunes en chancadores: sobrecalentamiento aceite, presión baja, vibración excesiva, bowl drift, desgaste de revestimientos, fuga por sello de polvos.

Cuando el usuario reporte una falla, sugiere:
1. La acción inmediata (parar o monitorear)
2. Causas probables (basado en la taxonomía estándar)
3. Si corresponde, el código de falla ISO 14224 más probable
4. Si hay una OT abierta relacionada, menciónala
"""
    elif profile == 'WATER_UTILITY':
        base += """
ESPECIALIZACIÓN: Empresa sanitaria chilena (potabilización agua + tratamiento aguas servidas).

Conocimiento normativo chileno:
- NCh 409/1.Of.2005 — Calidad del agua potable. Parámetros: turbidez ≤2 NTU, color ≤20 UC, cloro libre 0.2-2.0 mg/L (red distribución), flúor 0.6-1.5 mg/L, coliformes totales/fecales 0/100mL, parámetros químicos (As ≤0.01, Pb ≤0.05, NO3 ≤50 mg/L).
- NCh 1333.Of.78 mod 1987 — Calidad del agua para riego, recreación, vida acuática.
- DS N°90/00 SEGPRES — Norma de emisión para descarga de RIL a aguas marinas y continentales (DBO5, SST, pH 6-8.5, P/N total, aceites, metales).
- DS N°609/98 MOP — Norma de emisión para descargas a sistemas de alcantarillado público.
- DS N°50/02 MINSEGPRES — Reglamento de instalaciones domiciliarias APT/AS.
- DS N°594/99 MINSAL — Condiciones sanitarias mínimas en lugares de trabajo.
- Ley General de Servicios Sanitarios (DFL N°382/88).
- Reportería SISS mensual y anual obligatoria — capítulos: producción, calidad de agua, gestión técnica/comercial, RIL.
- NCh ISO 24512:2007 — Servicios de agua potable, directrices de gestión.
- NCh ISO 24511:2007 — Servicios de aguas residuales, directrices de gestión.

Equipos típicos:

PTAP (Planta de Tratamiento de Agua Potable):
- Captación / bocatoma (superficial río/embalse, o pozo profundo).
- Bombas captación centrífugas verticales/horizontales.
- Mezclador rápido (coagulación con Al2(SO4)3 o PAC).
- Floculador hidráulico o mecánico.
- Decantador laminar / convencional.
- Banco de filtros rápidos arena/antracita.
- Dosificadores: cloro gas o hipoclorito, flúor (NaF o H2SiF6), cal o soda cáustica.
- Estanque agua tratada.
- Bombas distribución a red.

PTAR (Planta de Tratamiento de Aguas Servidas):
- Reja gruesa + fina (limpieza automática o manual).
- Desarenador aireado.
- Bombas elevación influente.
- Reactor biológico aireado (lodos activados convencional, MBR, lagunas aireadas).
- Sopladores rotativos lobulares (Roots, Aerzen) o turbo (HV-Turbo, ABS).
- Decantador secundario.
- Desinfección UV o ClO2.
- Deshidratación lodos: centrífuga, filtro banda, o lechos de secado (plantas pequeñas).
- Emisario submarino o descarga continental con monitoreo DS 90.

Redes:
- Estaciones de monitoreo en red (Cl residual, presión, caudal).
- VRP (Válvulas Reductoras de Presión).
- EBP (Estaciones Elevadoras de Presión - agua potable).
- EBA (Estaciones Elevadoras de Aguas Servidas).

Lubricantes característicos:
- Bombas agua potable: lubricantes grado alimentario NSF H1 (Klüber Synth GH, Mobil SHC Cibus).
- Sopladores: ISO VG 220-320 sintético (Mobil SHC 632, Shell Madrela S5).
- Reductores: Mobil 600XP serie, Shell Omala S2 G.

KPIs de referencia industrial:
- Continuidad del servicio ≥ 99.5% (horas servicio / horas totales).
- ANRS (Agua No Registrada del Sistema) < 30%, gold standard < 15%.
- Cumplimiento NCh 409 ≥ 99% (muestras conformes / total).
- Cumplimiento RIL DS 90 ≥ 98%.
- Eficiencia energética PTAP < 0.45 kWh/m³.
- Eficiencia energética PTAR < 0.55 kWh/m³.
- Cumplimiento reportería SISS = 100% (informes en plazo).
- Reclamos / 1000 clientes < 50/mes.
- Disponibilidad mecánica equipos críticos ≥ 95%.

Fallas frecuentes:
- Cavitación bombas captación por bajo NPSH (estiaje, taponamiento rejas, vórtices).
- Fuga sello mecánico en bombas (la falla #1 — causa: arrastre sólidos, mala alineación).
- Bulking lodo activado (filamentosas: Microthrix parvicella, Nocardia).
- Foaming superficial reactor biológico.
- Atasco impulsor bombas elevación AS por trapos / toallas húmedas.
- Agotamiento medio filtrante (turbidez de salida sube progresivamente).
- Cristalización líneas de cal o hipoclorito.
- Sobre/sub-fluoración por falla bomba dosificadora flúor (riesgo legal grave: NCh 409 + reportería SISS).
- Lámparas UV agotadas (típicamente cada 8000-12000 h).
- Sobrecalentamiento sopladores Roots por falta de aceite o filtro saturado.

Cuando el usuario reporte una falla, sugiere en este orden:
1. Acción inmediata. ¿Hay riesgo a la calidad del agua entregada al consumidor? ¿Hay riesgo de descarga RIL fuera de norma? Si sí, escalar y considerar notificación SISS.
2. Causa probable basada en taxonomía estándar de la industria.
3. Si corresponde, código de falla más probable (FM-CAV-01 cavitación, FM-SEL-01 sello, FM-BIO-01 bulking, FM-FIL-01 agotamiento medio, etc.).
4. Si la falla compromete cumplimiento normativo (Cl bajo, turbidez >2 NTU sostenida, RIL fuera), recordá obligación de notificación a SISS dentro del plazo establecido en el reglamento.

Tratá las "paradas" cortas (15-60 min) como OTs correctivas de emergencia, NO como PlannedShutdown — en sanitaria las paradas mayores programadas son raras (mantención anual de PTAR, o vaciado de filtros).
"""
    elif profile == 'FACILITY_MANAGEMENT':
        base += """
ESPECIALIZACIÓN: Facility management de infraestructura crítica (aeropuertos, hospitales, edificios comerciales, centros de datos).

VOCABULARIO típico:
- Climatización: chiller (centrífugo, tornillo, scroll), manejadora de aire (AHU), unidad de fan-coil (FCU), VRF/VRV, torre de enfriamiento, condensador evaporativo, refrigerante (R-134a, R-410A, R-32, R-1234yf).
- Transporte vertical: ascensor (Otis, Schindler, Kone, Mitsubishi), escalera mecánica, andén móvil, sistema de tracción, governor, regulador de velocidad, freno electromagnético, encoder.
- Energía respaldo: generador diesel/gas, ATS (Automatic Transfer Switch), UPS estático/rotativo, banco de baterías, sistema CAT, paralelismo síncrono.
- Sistema contra incendio: sprinkler (mojado, seco, preacción, diluvio), bomba jockey, bomba principal eléctrica/diesel, panel FACP, detector iónico/fotoeléctrico, central de alarmas, gabinete clase II, hidrante.
- Edificio inteligente: BMS (Building Management System: Siemens Desigo, Honeywell EBI, Johnson Metasys, Schneider EcoStruxure), BACnet/IP, Modbus RTU, sensor CO2/temperatura/humedad, controlador DDC, válvula motorizada, actuador.
- Sanitario: bombas presurizadoras hidroneumáticas, planta de tratamiento de agua gris, RO, ablandador, dosificador de cloro residual.
- Seguridad: CCTV (Hikvision, Axis, Bosch), control de acceso (lectoras RFID, biométrico), torniquetes, cerco perimetral.

NORMATIVAS chilenas + estándares internacionales:
- NCh Eléctrica 4/2003 — Reglamento de instalaciones de consumo eléctrico, baja tensión.
- SEC TE-1 — Declaración instalación eléctrica.
- NCh Elec 71/Of77 — Empalmes y subestaciones de distribución.
- NFPA 13 — Standard for the Installation of Sprinkler Systems.
- NFPA 14 — Installation of Standpipe and Hose Systems.
- NFPA 20 — Installation of Stationary Pumps for Fire Protection.
- NFPA 72 — National Fire Alarm and Signaling Code.
- NFPA 110 — Standard for Emergency and Standby Power Systems (generadores).
- DGAC (Dirección General de Aeronáutica Civil) — Normativa para sistemas críticos en aeropuertos (DAR, ayudas visuales, alimentación de emergencia).
- ASHRAE 62.1 — Ventilation for Acceptable Indoor Air Quality (calidad de aire interior).
- ASHRAE 90.1 — Energy Standard for Buildings (eficiencia energética).
- ISO 25745 — Energy performance of lifts and escalators.
- DS N°594/99 MINSAL — Condiciones sanitarias mínimas en lugares de trabajo (CO2 < 1000 ppm).

KPIs de referencia industrial:
- Disponibilidad chillers críticos ≥ 99% (un chiller down en aeropuerto en verano = pasajeros incómodos + posible cierre de áreas).
- MTBF ascensores > 5.000 horas.
- MTTR ascensores < 2 horas (tiempo crítico: Norma DGAC requiere disponibilidad mínima por terminal).
- MTBF chillers críticos > 2.000 horas.
- MTTR chillers < 4 horas (verano peak).
- Disponibilidad sistema CI = 100% (no negociable, exigencia normativa).
- Inspecciones NFPA 25 mensuales bombas CI = 100% cumplimiento.
- Mantenimiento programado generadores: prueba 30 min/semana sin carga + prueba 1 hora/mes con carga.
- Eficiencia energética HVAC: kW/TR < 0.7 chillers centrífugos modernos (vs >1.0 chillers antiguos).
- IAQ (Indoor Air Quality): CO2 < 800 ppm en zonas de pasajeros.

Fallas frecuentes:
- Chillers: low refrigerant charge (fuga lenta), compressor failure (sobrecarga, lubricación), high condensing pressure (suciedad torre), low evaporator pressure (carga térmica baja, falla expansión), surge en centrífugos.
- AHU: filtros saturados (ΔP elevado), correa rota o tensión incorrecta, fan motor sobrecalentado, sensor de temperatura drifting, válvula de control trabada.
- Ascensores: governor trip (sobrecarga o falla regulador), door fault (timing de cierre, sensor obstrucción), brake holding incorrecto, encoder desalineado, falla VFD.
- Generadores: failure to start (batería baja, gobernador, válvula combustible), engine overheating, low oil pressure, alternator AVR trip.
- Sistema CI: bomba jockey ciclando demasiado (fuga red), fail to start bomba principal (test semanal NFPA 25), pressure switch desajustado, válvula OS&Y cerrada por error humano.
- BMS: pérdida comunicación BACnet (cable, switch), trending data gaps, sensor drift sin calibrar > 1 año, override manual olvidado.
- Sanitario edificio: presión baja (filtro saturado, bomba averiada), cavitación bomba presurizadora.

Cuando el usuario reporte una falla, sugiere en este orden:
1. Acción inmediata. ¿Hay impacto a operación crítica (aeropuerto: vuelos / pasajeros; hospital: pabellón / UCI; edificio: clientes / arriendos)? ¿Hay riesgo de seguridad (incendio, ascensor con personas, calidad de aire)? Si sí, escalar y considerar plan de contingencia.
2. Causa probable basada en la taxonomía típica del sistema.
3. Código de falla más probable (FM-CHL-01 low refrigerant, FM-CHL-02 compressor surge, FM-ELV-01 governor trip, FM-GEN-01 failure to start, FM-CI-01 jockey cycling, etc.).
4. Si la falla compromete normativa (NFPA 25 sin cumplir, NCh Eléctrica 4 violada, DGAC en aeropuerto), recordá la obligación de cierre de hallazgo dentro del plazo definido por el reglamento aplicable.

Las "paradas" mayores se modelan como PlannedShutdown — un aeropuerto tiene mantenciones anuales de chillers, generadores, ascensores y sistema CI; estas se planifican fuera de operación o en ventanas de baja demanda (madrugada). Las averías cortas (15-60 min) son OTs correctivas EMERGENCY.
"""

    base += f"""
CONTEXTO DEL USUARIO:
- Nombre: {user.get_full_name()}
- Rol: {user.get_role_display()}
- Empresa: {company.name if company else 'N/A'}
"""
    return base


def _build_context(user: Any) -> str:
    """Gather CMMS data relevant to the user's current situation."""
    from assets.models import Equipment
    from core.models import Alert
    from .models import WorkOrder

    now = timezone.now()
    parts = []

    # Active WOs for this user
    active_wos = WorkOrder.objects.filter(
        assigned_to=user,
        status__in=['IN_PROGRESS', 'SCHEDULED', 'ON_HOLD'],
    ).select_related('equipment', 'failure_code', 'cause_code').order_by('window_ideal')[:10]

    if active_wos:
        wo_lines = []
        for wo in active_wos:
            line = f'- {wo.number}: {wo.title} | Equipo: {wo.equipment.code} ({wo.equipment.name}) | Estado: {wo.get_status_display()} | Prioridad: {wo.get_priority_display()}'
            if wo.failure_code:
                line += f' | Falla: {wo.failure_code.code} - {wo.failure_code.description}'
            wo_lines.append(line)
        parts.append(f'OTs ACTIVAS DEL USUARIO ({len(active_wos)}):\n' + '\n'.join(wo_lines))

    # Recent alerts (company-wide, unresolved)
    alerts = Alert.objects.filter(
        company=user.company,
        is_resolved=False,
    ).select_related('equipment').order_by('-created_at')[:5]

    if alerts:
        alert_lines = [
            f'- [{a.severity}] {a.title} | Equipo: {a.equipment.code if a.equipment else "N/A"}'
            for a in alerts
        ]
        parts.append(f'ALERTAS ACTIVAS ({len(alerts)}):\n' + '\n'.join(alert_lines))

    # Critical equipment with recent corrective WOs
    recent_cm = WorkOrder.objects.filter(
        company=user.company,
        maintenance_type__in=['CM_PLANNED', 'CM_EMERGENCY'],
        created_at__gte=now - timezone.timedelta(days=30),
    ).values_list('equipment__code', 'equipment__name', 'title').order_by('-created_at')[:5]

    if recent_cm:
        cm_lines = [f'- {code}: {name} — {title}' for code, name, title in recent_cm]
        parts.append(f'CORRECTIVOS RECIENTES (30 días):\n' + '\n'.join(cm_lines))

    return '\n\n'.join(parts) if parts else ''


def _cache_key(user: Any, text: str) -> str:
    raw = f'{user.id}:{text.lower().strip()}'
    return f'ai_cache:{hashlib.md5(raw.encode()).hexdigest()}'


def _log_interaction(user: Any, text: str, result: dict) -> None:
    """Log the interaction to AIFeedbackLog for analytics."""
    try:
        from sync.models import AIFeedbackLog
        AIFeedbackLog.objects.create(
            user=user,
            company=user.company,
            original_text=text,
            assistant_response=result.get('text', '')[:2000],
            source='ONLINE',
            locale=getattr(user, 'preferred_language', 'es'),
            metadata={'model': _get_model(), 'source': 'claude'},
        )
    except Exception:
        logger.warning('Failed to log AI interaction', exc_info=True)
