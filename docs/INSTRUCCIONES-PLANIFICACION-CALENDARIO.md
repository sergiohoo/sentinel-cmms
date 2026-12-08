# Etapa PLAN — Vista de planificación operacional (transversal a todos los industry profiles)

> **Para Claude Code.** Este documento contiene la spec completa de una feature transversal — disponible para **cualquier tenant** independientemente de su `industry_profile`. Sigue la convención de cierre de `docs/claude-web-project/05-convenciones-dev.md` al terminar (tests verdes + typecheck + memoria persistente actualizada + commit con `Co-Authored-By` + reporte al usuario). El feature toca backend + frontend pesadamente, ~25-35 archivos.
>
> **La etapa se entrega en 3 sub-etapas (A, B, C)**. Cada una es un commit independiente y validable. **Antes de codear cada sub-etapa**, lee la sección correspondiente entera y propón al usuario el plan de archivos a tocar; espera su OK.
>
> **Reemplazo del documento V1** (`INSTRUCCIONES-PLANIFICACION-CALENDARIO.md`). El V1 partía del problema bien pero no consideraba mobile, no dejaba arquitectura preparada para automation (n8n + asistente IA interno), y no separaba sugerencia de aplicación. Esta V2 reorganiza esos puntos.

---

## 0. Estado de la implementación (al 2026-04-30)

> **Si retomas la conversación con "lee las instrucciones de este documento y continua desde donde quedamos en la sesión anterior", arranca por esta sección.**

### ✅ Sub-A — Read + manual assignment + proposals base (mergeada en `main`)

Backend completo: 4 modelos nuevos (`PlanningProposal`, `AutomationToken`, `AutomationWebhook`, `Notification`), 11 endpoints REST, audit, Celery beat para expiración, routing de notificaciones.
Frontend completo: API typed + Pinia store + 9 componentes desktop (`PlanningPage`, `PlanningCalendarGrid`, `WeekNavigator`, `AvailabilityFinder`, `AssignTaskDialog`, `QuickCreateWorkOrderDialog`, etc.) + flow mobile (`MyDayPage`).

Smoke realizado por el usuario en pasos 1-12 (validados todos). Bugs descubiertos en smoke y arreglados en commit `ab79f4b`:

- Router: TECHNICIAN entrando a `/planning` ahora redirige a `/planning/m` (antes lo bloqueaba el filtro de roles antes del redirect).
- Defense-in-depth cross-division SUPERVISOR en `WorkOrderCreate`/`Update`/`Assign` serializers (antes solo estaba en `schedule_work_order`).
- I18n del repo entero pasado a español neutro (no voseo argentino) — guardado como feedback memory `feedback_spanish_neutral.md`.

### ✅ Sub-A.5 — `additional_divisions` con through model (mergeada en `main`)

Sub-etapa intermedia descubierta en el smoke de Sub-A: el caso APA (técnicos volantes que cubren múltiples plantas) requería que un usuario opere en más de una división. Commit `7073784`.

- Modelo `accounts.UserDivisionMembership` (through): `user ↔ division` con `granted_by`, `granted_at`, `valid_from`, `valid_until`, `notes`. Permite vínculos permanentes o con vigencia.
- `User.authorized_division_ids` property: `{primary} ∪ {additional vigentes hoy}`.
- 18 puntos del backend pasaron a usar el helper en lugar de comparar contra `user.division_id` directo.
- Endpoint `POST/GET /auth/users/<id>/divisions/` y `DELETE .../divisions/<membership_id>/`. Permisos: `IsSuperintendentOrAbove` para mutación, `HasCompanyAccess` para lectura.
- UI en `TeamManagementPage`: columna "Otras divisiones" + sección "Divisiones adicionales" en el dialog con toggle "Siempre vigente" y default fechas hoy → hoy+1 año.
- 21 tests nuevos. Backend total: 201 verde. Frontend: 115 verde + typecheck OK.

### ✅ Bug fixes laterales (commits `b65ceee` y `3c9ed58`)

Bug pre-existente descubierto durante el smoke de Sub-A.5: `openEdit(row)` en `TeamManagementPage` y `admin/UsersAdmin` leía del list payload, que no expone todos los campos editables (`first_name`, `last_name`, `email`, `phone`, `preferred_language`). Al guardar, esos campos se sobrescribían a vacío. **Más severo en admin** porque usa `PUT` (reemplazo total) en lugar de `PATCH`.

Fix: ambos endpoints ahora hacen `await api.get(row.id)` antes de poblar el form. Auditados los 17 archivos restantes con patrón `openEdit(row)` (delegado a Explore agent) — solo estos 2 eran vulnerables, el resto está OK.

3 usuarios afectados (`tecnico1.pmt.aus`, `tecnico2.fru.aus`, `tecnico1.pvr.aus`) restaurados manualmente vía Django shell preservando sus memberships.

### Pendientes para la próxima sesión

1. **Decidir el orden** entre estas dos sub-etapas (presentar opciones al usuario):
   - **Sub-B** (sección 6 de este doc): drag-drop entre celdas, bulk-reschedule, push notifications PWA, acciones mobile (start/pause/complete desde MyDay). Esfuerzo estimado: ~10-14h.
   - **Sub-A.6** (NUEVA, sin sección dedicada todavía): cuadrillas opcionales — el SUPERINTENDENT decide si trabaja con `Shift`/`CrewAssignment` (cuadrillas formales por turno) o asigna individualmente sin cuadrilla. Motivación del usuario: "Algunos clientes tienen cuadrillas fijas, otros no — depende de cada operación. Tal vez sea bueno dar a los superintendentes y supervisores estas flexibilidades de trabajar en forma de cuadrilla o en individual." Esfuerzo estimado: ~6-8h (sospechoso, puede crecer al diseñar; **antes de codear hay que escribir la spec de Sub-A.6** dentro de este mismo doc).

2. **Reseed cuando convenga**: la rama `main` está actualmente 25 commits adelante de `origin/main`. El usuario puede correr `docker compose build frontend` para sincronizar el deploy de `sentinel.example.com` con todos los fixes acumulados de Sub-A + Sub-A.5.

3. **`MEMORY.md` (memoria persistente)** ya está actualizada con:
   - `feedback_spanish_neutral.md` — todos los textos del producto en español neutro.
   - El resto del contexto del proyecto se mantiene igual.

### Cómo retomar

1. Leer la **sección 0** (esta) para entender qué hay terminado.
2. Leer la sección **6 (Sub-B)** si vas con drag-drop + push PWA.
3. Para **Sub-A.6** (cuadrillas opcionales) escribir la spec primero en este mismo documento (sección 7 nueva) y proponérsela al usuario antes de codear, igual que se hizo con A.5 dentro de la conversación.
4. Convención de cada sub-etapa: leer la sección entera, proponer plan de archivos al usuario, esperar OK, codear, smoke, commit.

---

## 1. Contexto y objetivos

### 1.1 Problema operacional

Cualquier organización con técnicos distribuidos — mineras multi-faena, sanitarias multi-localidad (caso APA con 4 bases en Aysén), manufacturas multi-planta — necesita responder en segundos:

- "¿Quién está haciendo qué esta semana?"
- "¿Quién está libre **AHORA** o en las próximas 4 horas?"
- "Surge una emergencia, ¿a quién mando?"
- "Juan se reportó enfermo, ¿cómo muevo sus 7 OTs de la semana?"
- "Adelanté/postergué/cancelé esta tarea, ¿se enteró Pedro?"

Hoy esto requiere navegar entre `/work-orders`, `/team`, `/crew`, salir a WhatsApp y a llamadas. La fricción es alta y la coordinación queda fuera del sistema (sin trazabilidad, sin auditoría, sin visibilidad para el resto del equipo).

### 1.2 Objetivos de la feature

1. **Reemplazar WhatsApp y llamadas** como medio de coordinación de tareas día-a-día. Cada acción (asignar / mover / reasignar / cancelar) queda en el sistema con audit, y el técnico se entera por notificación push de la PWA.
2. **Funcionar bien en celular** para que el superintendente o supervisor pueda reaccionar a una emergencia desde la cancha en <30 segundos.
3. **Dejar la arquitectura preparada para automation** (n8n) y para que el **asistente IA interno** sugiera reasignaciones que el planner aprueba con un tap. La separación clave es **propuesta** (sugerencia no aplicada) ↔ **aplicación** (cambio efectivo). El asistente solo genera propuestas; nunca modifica OTs sin aprobación humana.
4. **Hacer fácil asignar planes, procedimientos y tareas individuales** — los tres caminos convergen en la misma vista.

### 1.3 Decisión arquitectural clave: dos UIs, dos propósitos, mismo backend

**Esta es la decisión más importante del diseño y debe respetarse durante toda la implementación.** Desktop y mobile **no son** la misma vista adaptada con media queries — son dos productos distintos sobre el mismo backend, optimizados para situaciones de uso opuestas:

| | **Desktop** | **Mobile (PWA)** |
|---|---|---|
| **Para qué sirve** | Planificar tranquilo | Reaccionar a emergencia |
| **Cuándo se usa** | Lunes en la oficina, planificación semanal, ajustes calmados | En la cancha / en faena, mitad de turno, decisiones rápidas |
| **Tiempo del usuario** | 5-15 minutos por sesión | <30 segundos por interacción |
| **Estado mental** | "Veamos toda la semana y optimicemos" | "Necesito a alguien YA" |
| **Vista principal** | Grid horario semanal completo (17h × 7d) | Lista vertical "mi día" o "quién está libre" |
| **Acción primaria** | Drag-drop de bloques, resize, bulk reassign | Tap → bottom sheet con 2-3 opciones |
| **Densidad de información** | Alta (heat map de carga, sparklines, semana entera de cada persona) | Baja (1 cosa a la vez, decisión binaria) |
| **Profundidad funcional** | Granular (mover de hora en hora, planificación recurrente) | Velocidad y reactividad |
| **Capacidad de bulk** | Sí (ej. mover toda la semana de Juan a Pedro) | Limitada (1 OT a la vez en general) |
| **Quién la usa** | PLANNER (principal), SUPERINTENDENT, SUPERVISOR (planeando su división) | TODOS los anteriores + TECHNICIAN (modo "mi día") |

**Implicancias técnicas:**
- El backend es **exactamente el mismo** para ambas. Mismos endpoints, mismos serializers, mismos permisos.
- El frontend tiene **carpetas separadas** para desktop y mobile (ver §6 y §7), no un solo componente con `v-if="isMobile"`.
- En mobile **NO se usa drag-and-drop nunca**. La acción equivalente es tap → bottom sheet → date/time picker → confirmar. Mismo PATCH, distinto gesto de entrada.
- Una sola fuente de verdad para `api/planning.ts` y `stores/planning.ts` (compartidos).
- El supervisor de cuadrilla (rol SUPERVISOR) usa **ambas UIs**: mobile cuando está en faena reaccionando a algo, desktop cuando se sienta a planificar su localidad. Por lo tanto las acciones de planificación dentro de su scope (su división) deben estar disponibles en ambos modos para él, no solo lectura.

### 1.4 Visibilidad del módulo

El módulo aparece en sidebar para **todos los tenants**, sin filtro por `industry_profile`. Es módulo "core" igual que Equipos, OTs, Equipo, Cuadrillas. Por lo tanto **NO** se debe agregar a `frontend/src/config/industryProfiles.ts` ni declarar `ModuleKey='planning_calendar'`. El item del sidebar lleva permisos por **rol** (SUPERINTENDENT/PLANNER/SUPERVISOR/TECHNICIAN) pero no por profile.

El TECHNICIAN solo accede a la vista mobile "Mi día" (read-only de sus propias OTs + posibilidad de iniciar/pausar/completar las suyas). NO accede a la planificación de otros ni puede reasignar.

---

## 2. Flujos críticos del usuario (la vara de éxito)

La feature se mide contra estos 6 flujos. Si alguno excede su tiempo objetivo, el diseño falla.

| # | Flujo | Disparador | Tiempo objetivo | Plataforma primaria | Endpoints |
|---|---|---|---|---|---|
| **F1** | Asignar OT recién creada a alguien libre | Emergencia en planta, OT con prioridad HIGH/EMERGENCY | <30s desde celular | mobile | `availability/`, `schedule/` |
| **F2** | Reasignar todas las tareas de X a Y | Persona enferma / ausente / cambio de turno | <60s | mobile + desktop | `bulk-reschedule/` |
| **F3** | Planificar la semana completa | Lunes en oficina, calmado | 5-10 min | desktop | `calendar/`, `schedule/` |
| **F4** | Mover una OT a otro horario o día | Ajuste menor por solapamiento o disponibilidad de repuesto | <15s | mobile + desktop | `schedule/` |
| **F5** | Aceptar/rechazar propuesta del asistente IA o de n8n | Notificación push tras evento (alerta SCADA, OT EMERGENCY, ausencia) | <10s, 1-2 taps | mobile | `proposals/<id>/apply\|reject/` |
| **F6** | Cancelar/postergar una OT y avisar a quien la tenía | Cambio de prioridades, falla del repuesto | <20s | ambas | `schedule/` con `assigned_to=null` o cancelación |

**Nota sobre F1**: el camino más rápido es: técnico crea OT desde mobile → ve banner "OT sin asignar" → tap → sistema sugiere top 3 candidatos (libres + cercanos + carga baja) → tap en uno → confirmado. **3 taps, sin teclear**.

**Nota sobre F2**: el flujo bulk debe mostrar **preview** antes de aplicar (lista de las N OTs que se moverán y a quién) y **un solo botón Confirmar**. No N confirmaciones individuales.

**Nota sobre F5**: las propuestas llegan como notificación push y, abiertas, son una tarjeta con: contexto ("alerta crítica en BMB-COY-101"), recomendación ("asignar a Juan Caro mañana 08:00, libre, con experiencia en bombas"), botones grandes ✓ Aprobar / ✗ Rechazar / ✎ Editar.

---

## 3. Convenciones del repo a respetar

Las de siempre (`docs/claude-web-project/05-convenciones-dev.md`):

- Multi-tenancy: `get_queryset` filtra por `company_id`, `validate_<fk>()` rechaza cross-company en serializers, `company` no escribible.
- Audit: `register_audit_model` en `<App>Config.ready()` para modelos nuevos. Cambios semánticos vía `core.audit.log_change`.
- Tests backend: 5 escenarios mínimos por endpoint nuevo (Happy / Permiso / Aislamiento → 404 / Validación / Audit).
- Comando: `python manage.py test maintenance accounts core notifications --keepdb`.
- Frontend: `npm run typecheck` (NO `lint`). Patrón store Pinia + página Vue + ruta + entrada en sidebar.
- i18n: claves nuevas en los 3 locales (`es.json` / `en.json` / `pt.json`).
- Charts: **ECharts** (ya en `package.json`).
- Drag-and-drop: `vuedraggable` (vue-draggable-next), wrapper de SortableJS para Vue 3. Solo en desktop. En mobile NO drag — tap + bottom sheet.
- Cierre: marcar `[x]` en `TODO.md` (sección "Etapa PLAN" nueva), commit único por sub-etapa con `Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>`.

---

## 4. Modelo de datos

### 4.1 Reuso de modelos existentes (sin cambios)

| Modelo | Fields relevantes para planning |
|---|---|
| `WorkOrder` | `assigned_to` FK→User · `assigned_crew` M2M→Shift · `window_start` DT · `window_end` DT · `window_ideal` DT · `estimated_hours` Decimal · `status` choice · `equipment` FK · `priority` choice · `division` FK |
| `User` | `role`, `division` FK→Division, `is_field_worker`, `is_active` |
| `Shift` (= cuadrilla) | `division` FK · `name` · `start_time` · `end_time` · `days_on`/`days_off` |
| `CrewAssignment` | `user` FK · `shift` FK · `supervisor` FK · `is_active` |
| `Division`, `Company` | jerarquía multi-tenant |

Verificar el shape exacto en el repo antes de implementar — los nombres y tipos arriba son los documentados, pero la fuente de verdad son `accounts/models.py` y `maintenance/models.py`.

### 4.2 Modelos nuevos

#### 4.2.1 `PlanningProposal` (CLAVE para los flujos F5 y para n8n/IA)

**App propuesta:** `maintenance/models.py` (o nueva app `planning/` si crece — empezar en `maintenance` y mover si supera ~5 modelos en el futuro).

```python
class PlanningProposal(models.Model):
    """
    Propuesta de cambio de planificación de una WorkOrder.
    Generada por: usuario (manual con preview), asistente IA interno (Claude Sonnet),
    o sistema externo (n8n via API key). NO modifica la WO hasta ser aprobada.
    """
    class Source(models.TextChoices):
        USER = 'USER', 'User (manual preview)'
        AI_ASSISTANT = 'AI_ASSISTANT', 'Internal AI assistant'
        AUTOMATION = 'AUTOMATION', 'External automation (n8n, SCADA, etc.)'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending approval'
        APPROVED = 'APPROVED', 'Approved and applied'
        REJECTED = 'REJECTED', 'Rejected'
        EXPIRED = 'EXPIRED', 'Expired (auto-rejected after 24h)'
        SUPERSEDED = 'SUPERSEDED', 'Replaced by newer proposal'

    id              = UUIDField(primary_key=True, default=uuid.uuid4)
    company         = ForeignKey(Company, on_delete=CASCADE)
    work_order      = ForeignKey(WorkOrder, on_delete=CASCADE, related_name='planning_proposals')
    source          = CharField(choices=Source.choices, max_length=20)
    status          = CharField(choices=Status.choices, default='PENDING', max_length=20)

    # Cambios propuestos (solo los que vengan se aplicarán al aprobar)
    proposed_window_start  = DateTimeField(null=True, blank=True)
    proposed_window_end    = DateTimeField(null=True, blank=True)
    proposed_assigned_to   = ForeignKey(User, null=True, blank=True, on_delete=SET_NULL,
                                        related_name='proposals_as_assignee')
    proposed_assigned_crew = ManyToManyField(Shift, blank=True, related_name='proposals_as_crew')
    proposed_cancellation  = BooleanField(default=False)  # propuesta de cancelar la WO

    # Justificación / contexto
    rationale       = TextField(blank=True)  # "Juan está libre, BMB-COY-101 es de su área"
    confidence      = FloatField(null=True, blank=True)  # 0..1, solo para AI/AUTOMATION
    metadata        = JSONField(default=dict, blank=True)  # source-specific extras

    # Lifecycle
    created_by      = ForeignKey(User, null=True, blank=True, on_delete=SET_NULL,
                                 related_name='proposals_created')  # null si AUTOMATION
    created_at      = DateTimeField(auto_now_add=True)
    expires_at      = DateTimeField()  # default created_at + 24h, configurable por source
    decided_by      = ForeignKey(User, null=True, blank=True, on_delete=SET_NULL,
                                 related_name='proposals_decided')
    decided_at      = DateTimeField(null=True, blank=True)
    decision_notes  = TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [Index(fields=['company', 'status', '-created_at'])]
```

Auditar: sí, `register_audit_model(PlanningProposal)`.

Lifecycle:
- Al crearse: `status=PENDING`, `expires_at = created_at + 24h` (override-able).
- Al aprobarse: aplicar cambios a la `WorkOrder` en una transacción → `status=APPROVED`, `decided_by`, `decided_at` set.
- Al rechazarse: `status=REJECTED`.
- Cron (`celery-beat` ya existe): cada hora, expira las que pasaron `expires_at` con `status=PENDING`.
- Si llega una nueva propuesta para la misma WO con una pendiente: la pendiente pasa a `SUPERSEDED`.

#### 4.2.2 `Notification` (in-app + push)

Mínimo viable. Si el repo ya tiene algo similar (verificar `core/models.py` antes de crear), extender en lugar de duplicar.

```python
class Notification(models.Model):
    class Kind(models.TextChoices):
        WO_ASSIGNED = 'WO_ASSIGNED', 'Work order assigned to you'
        WO_RESCHEDULED = 'WO_RESCHEDULED', 'Work order rescheduled'
        WO_CANCELLED = 'WO_CANCELLED', 'Work order cancelled'
        PROPOSAL_PENDING = 'PROPOSAL_PENDING', 'Planning proposal awaiting approval'
        PROPOSAL_APPROVED = 'PROPOSAL_APPROVED', 'Your proposal was approved'
        PROPOSAL_REJECTED = 'PROPOSAL_REJECTED', 'Your proposal was rejected'

    id          = UUIDField(primary_key=True, default=uuid.uuid4)
    company     = ForeignKey(Company, on_delete=CASCADE)
    recipient   = ForeignKey(User, on_delete=CASCADE, related_name='notifications')
    kind        = CharField(choices=Kind.choices, max_length=30)
    title       = CharField(max_length=200)
    body        = TextField()
    link        = CharField(max_length=500, blank=True)  # ej: '/planning?proposal=<id>'
    related_work_order = ForeignKey(WorkOrder, null=True, blank=True, on_delete=SET_NULL)
    related_proposal   = ForeignKey(PlanningProposal, null=True, blank=True, on_delete=SET_NULL)
    is_read     = BooleanField(default=False)
    created_at  = DateTimeField(auto_now_add=True)
    read_at     = DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [Index(fields=['recipient', 'is_read', '-created_at'])]
```

NO auditar (alta frecuencia, igual que `ScadaReading`).

Push delivery: Web Push API + service worker (la PWA ya existe). Cada `User` debería poder registrar 1+ `push_subscription` (modelo `UserPushSubscription` mínimo, opcional para Sub-A; obligatorio para Sub-B). Si el repo no tiene `pywebpush` instalado, agregarlo.

### 4.3 Migraciones

Una migración por modelo, aditivas. Patrón: `python manage.py makemigrations maintenance --name planning_proposal` y `notifications --name initial` (si se crea app aparte).

---

## 5. Backend

Vivir bajo `maintenance/` (consistente con el resto). Si crece más allá de 8 endpoints, considerar app `planning/` aparte — pero por ahora no.

### 5.1 Estructura de archivos

```
maintenance/planning_views.py            6 endpoints @api_view
maintenance/planning_serializers.py      Serializers de respuesta + validación
maintenance/planning_services.py         Lógica de availability + bulk reassign + apply proposal
maintenance/urls.py                      registrar las rutas
notifications/                           app nueva (si se decide separar)
```

### 5.2 Endpoints

#### 5.2.1 `GET /api/v1/planning/calendar/`

Sin cambios respecto al doc V1 sección 4.1, pero **eliminar el dimension `division`** — redundante con `dimension=people` + `?division=<id>`. El cliente envía `dimension=people|crews` + filtro opcional `?division=<id>`.

Respuesta enriquecida con `daily_load`:

```json
{
  "week_start": "2026-04-27",
  "week_end": "2026-05-03",
  "dimension": "people",
  "rows": [
    {
      "id": "<user-uuid>",
      "kind": "user",
      "label": "Juan Caro",
      "sublabel": "TECHNICIAN · Coyhaique",
      "daily_load": [
        {"date": "2026-04-27", "assigned_hours": 6.0, "capacity_hours": 8.0, "load_pct": 75},
        {"date": "2026-04-28", "assigned_hours": 8.0, "capacity_hours": 8.0, "load_pct": 100},
        ...
      ],
      "tasks": [...]
    }
  ],
  "unassigned_tasks": [...],
  "truncated": false
}
```

`capacity_hours` viene del `Shift` del user (o 8h fijas si no hay shift). `load_pct` lo calcula el frontend para colorear; el backend lo devuelve para evitar lógica duplicada.

#### 5.2.2 `GET /api/v1/planning/availability/` (NUEVO)

**El endpoint más importante para los flujos F1, F2 y para n8n.**

```
GET /api/v1/planning/availability/
   ?at=2026-04-29T14:00:00
   &duration_hours=2
   &division=<id>          (opcional)
   &priority=HIGH          (opcional, ranking factor)
   &exclude_users=<id>,<id> (opcional)
   &limit=10               (default 10)
```

Respuesta:
```json
{
  "candidates": [
    {
      "user_id": "<uuid>",
      "name": "Juan Caro",
      "role": "TECHNICIAN",
      "division": {"id": "<id>", "name": "Coyhaique", "code": "COY"},
      "next_available": "2026-04-29T14:00:00-03:00",
      "free_until": "2026-04-29T18:00:00-03:00",
      "free_window_hours": 4.0,
      "load_today_pct": 25,
      "load_week_pct": 60,
      "score": 0.92,
      "reasons": [
        "Disponible inmediatamente",
        "Carga del día baja (25%)",
        "Misma división que el equipo afectado"
      ]
    }
  ],
  "total_evaluated": 8
}
```

Lógica de `score` (transparente, simple, mejorable después):

```
score = 0.4 * (free_window_hours >= duration_hours ? 1 : free_window_hours / duration_hours)
      + 0.3 * (1 - load_today_pct / 100)
      + 0.2 * (same_division_as_filter ? 1 : 0)
      + 0.1 * (role_match: TECHNICIAN > SUPERVISOR for execution tasks)
```

Documentar la fórmula en docstring + en este doc. Cuando se agregue n8n con LLM, ese score se reemplaza/complementa.

Permisos: `IsSupervisorOrAbove` (un técnico no necesita ver disponibilidad de otros).

#### 5.2.3 `PATCH /api/v1/planning/work-orders/<id>/schedule/`

Body igual al V1 sección 4.2 (`window_start`, `window_end`, `assigned_to`, `assigned_crew`, `reason`). Diferencias respecto al V1:

- Si la mutación cambia `assigned_to` de A a B, dispara `Notification.WO_ASSIGNED` para B y opcionalmente `WO_RESCHEDULED` para A (configurable: por defecto sí).
- Concurrencia: aceptar header `If-Match: <updated_at_iso>`. Si no coincide → 412 Precondition Failed con el `updated_at` actual. El frontend re-fetcha y reintenta.

**Permisos (cambian respecto a V1):** `IsSupervisorOrAbove`. El SUPERVISOR puede mover OTs **solo dentro de su scope** (su división), defense in depth en el serializer:

- Si `request.user.role == 'SUPERVISOR'`: validar que `work_order.division == request.user.division`. Además validar que `assigned_to.division == request.user.division` (no puede prestar técnicos a otra división) y que cada `assigned_crew[i].division == request.user.division`.
- PLANNER, SUPERINTENDENT, PLATFORM_ADMIN: sin restricción de división (dentro de su company).
- TECHNICIAN, VIEWER: 403.

Esto refleja la decisión arquitectural §1.3: el supervisor planifica activamente desde escritorio dentro de su localidad. No es solo lectura.

#### 5.2.4 `GET /api/v1/planning/assignable-tasks/`

Igual al V1 sección 4.3. Agregar opcional `?for_user=<id>` para que la respuesta también incluya un sub-ranking de qué tareas son más afines a ese usuario (ej. tareas en su división aparecen primero).

#### 5.2.5 `POST /api/v1/planning/bulk-reschedule/` (NUEVO — flujo F2)

```json
POST /api/v1/planning/bulk-reschedule/
{
  "from_user": "<uuid>",
  "to_user": "<uuid>",            // null si se quiere desasignar
  "date_range": ["2026-04-29", "2026-05-03"],
  "include_status": ["PLANNED", "SCHEDULED", "IN_PROGRESS"],   // opcional
  "preview": true,                // si true, devuelve preview sin aplicar
  "reason": "Reportado con licencia médica"
}
```

Si `preview=true` (default cuando llamado desde UI antes de confirmar):

```json
{
  "preview": true,
  "affected_count": 7,
  "affected_work_orders": [
    {"id": "...", "number": "WO-...", "title": "...", "window_start": "...", "current_status": "..."}
  ],
  "warnings": [
    "1 OT está IN_PROGRESS y se moverá; verificar avance"
  ]
}
```

Si `preview=false`: ejecuta en una transacción + dispara N notificaciones. Devuelve `{"applied": 7, "notifications_sent": 8}`.

**Permisos:** `IsSupervisorOrAbove`. Para SUPERVISOR, defense in depth: tanto `from_user` como `to_user` deben pertenecer a su misma división. Esto cubre el caso real "el supervisor de Cochrane se entera que Pedro está enfermo y reasigna sus tareas a María (de la misma localidad) sin esperar al planner regional". Para PLANNER+, sin restricción de división dentro de su company.

#### 5.2.6 `POST /api/v1/planning/proposals/` + acciones (NUEVO — flujos F5 + hooks IA/n8n)

```
POST   /api/v1/planning/proposals/                  Crear propuesta
GET    /api/v1/planning/proposals/                  Listar (filtros: ?status, ?source, ?work_order)
GET    /api/v1/planning/proposals/<id>/             Detalle
POST   /api/v1/planning/proposals/<id>/apply/       Aprobar y aplicar
POST   /api/v1/planning/proposals/<id>/reject/      Rechazar (body: { "decision_notes": "..." })
```

Sobre `POST /apply/`:
- Verifica `status=PENDING`.
- Aplica cambios a la WO en una transacción (`window_start`, `window_end`, `assigned_to`, `assigned_crew`, o cancelación).
- Setea `decided_by=request.user`, `decided_at=now()`, `status=APPROVED`.
- Dispara notificaciones igual que `schedule/`.
- Si la propuesta es de `source=AI_ASSISTANT` o `AUTOMATION`, también notifica a `created_by` (si existe) que su propuesta fue aprobada.

**Routing de la notificación `PROPOSAL_PENDING` cuando se crea una propuesta** (importante con la nueva regla de permisos):
- Si todos los recursos de la propuesta pertenecen a una única división D: notificar al SUPERVISOR(es) activo(s) de D **+** a todos los PLANNER+ de la company. Cualquiera puede aprobar; el primero que lo hace gana (la propuesta queda APPROVED para los demás y la notificación se marca leída en cascada).
- Si la propuesta cruza divisiones: notificar **solo** a PLANNER+, no al supervisor (no puede aprobarla, evita ruido inútil en su mobile).
- Source `USER` cuando el creador es el mismo supervisor: NO notificar al creador (sería self-loop), sí al planner por trazabilidad.
- Implementar la lógica de routing en `planning_services.py:notify_proposal_pending(proposal)` para tenerla testeable y reusable desde los 3 caminos (USER manual, AI_ASSISTANT, AUTOMATION).

Permisos:
- Crear: `IsSupervisorOrAbove` para `source=USER`. Para `source=AI_ASSISTANT` el endpoint es interno (llamado desde `ai_service.py`). Para `source=AUTOMATION` ver §5.2.7.
- **Aplicar/Rechazar: `IsSupervisorOrAbove`**, con defense in depth en el serializer:
  - Para SUPERVISOR: la propuesta es aplicable solo si **todos** los recursos involucrados pertenecen a su división. Concretamente: `proposal.work_order.division == request.user.division` AND (si vienen) `proposed_assigned_to.division == request.user.division` AND `proposed_assigned_crew[i].division == request.user.division`. Si cualquiera falla → 403 con mensaje claro ("Esta propuesta involucra recursos fuera de tu división, debe aplicarla un PLANNER").
  - Para PLANNER+: sin restricción de división (dentro de su company).
  - Razón: la cadena de reacción operacional debe poder cerrarse localmente cuando todo el alcance está dentro de la localidad. Caso APA: alerta crítica en BMB-COY-101 → propuesta IA "asignar a Juan Caro mañana 14:00" → push al supervisor de Coyhaique → tap Aprobar → aplicada. Sin esperar al planner regional que puede estar en otra hora.
  - El RECHAZO sigue la misma regla: el supervisor puede rechazar propuestas de su división. Si la propuesta cruza divisiones, solo PLANNER+ la puede rechazar (lo cual es coherente: si el supervisor no puede aplicarla, tampoco debería poder bloquearla unilateralmente).

#### 5.2.7 Hooks para automation externa (n8n) — preparación

**No es parte del MVP de Sub-A ni Sub-B, sí de Sub-C.** Pero el shape de los endpoints debe estar definido desde el inicio.

```
POST /api/v1/automation/proposals/
Header: X-Automation-Token: <api_key>
```

Mismo body que `POST /planning/proposals/` pero con `source=AUTOMATION` forzado y `created_by=null`. Token autenticado vía un nuevo modelo `AutomationToken` (similar a `ScadaIngestionToken` que ya existe — copiar el patrón). El token va asociado a una `Company`, la propuesta se crea con esa company.

```
GET /api/v1/automation/availability/
Header: X-Automation-Token: <api_key>
```

Mismo shape que `/planning/availability/`. Permite que n8n consulte sin un user humano.

**Webhook outbound configurable por tenant:** modelo `AutomationWebhook`:

```python
class AutomationWebhook(models.Model):
    company    = ForeignKey(Company, on_delete=CASCADE)
    name       = CharField(max_length=200)
    url        = URLField()
    secret     = CharField(max_length=200)  # Fernet
    events     = JSONField(default=list)
    # ej: ["work_order.created.emergency", "alert.created.critical",
    #      "user.absence.reported"]
    is_active  = BooleanField(default=True)
```

Cuando ocurra un evento listado en `events` para esa company, Celery task envía POST a `url` con el payload + HMAC del `secret`. n8n recibe → procesa → llama a `/automation/proposals/` con su sugerencia. **Sub-C lo implementa entero**; Sub-A y Sub-B dejan el modelo + un solo evento (`work_order.created.emergency`) cableado.

### 5.3 Tests backend

Por endpoint los 5 escenarios mínimos. Adicionales críticos:

- **Propagación crew → user**: WO con `assigned_crew=[shift_a]` y user con `CrewAssignment(shift=shift_a, is_active=True)` → ese user ve la WO con `assigned_via='crew'` en `calendar/`.
- **Availability ranking**: con 3 técnicos donde uno está saturado, otro disponible pero en otra división, otro disponible y misma división → el de misma división rankea primero.
- **Bulk reschedule preview vs apply**: `preview=true` no escribe nada en DB; `preview=false` escribe N rows y dispara N+1 notificaciones.
- **Proposal lifecycle**: creada → aprobada → la WO refleja los cambios + entry en AuditLog del WO con la `decided_by`.
- **Proposal expiration**: factory crea una con `expires_at=now()-1h, status=PENDING` → corre el cron task → status pasa a `EXPIRED`.
- **Concurrencia con If-Match**: PATCH con `If-Match` viejo → 412.
- **Notificaciones**: PATCH `schedule/` que cambia `assigned_to` → row creada en `Notification` con `recipient=new_user, kind=WO_ASSIGNED`.
- **SUPERVISOR same-division — happy**: SUPERVISOR de Coyhaique mueve OT de su división a un técnico de su división → 200, mutación aplicada, notificación generada.
- **SUPERVISOR cross-division — bloqueado**: SUPERVISOR de Coyhaique intenta PATCH una OT de Puerto Aysén → 403 con mensaje claro.
- **SUPERVISOR cross-division en assignment**: SUPERVISOR de Coyhaique intenta PATCH OT de su división pero seteando `assigned_to` = técnico de otra división → 400 (validation error en el serializer, no 403 — el recurso es accesible, el payload es inválido).
- **SUPERVISOR bulk same-division — happy**: SUPERVISOR de Coyhaique hace `bulk-reschedule` de Pedro a María (ambos COY) → 200.
- **SUPERVISOR bulk cross-division — bloqueado**: SUPERVISOR de Coyhaique intenta `bulk-reschedule` con `to_user` de Cochrane → 403.
- **SUPERVISOR aplica propuesta same-division — happy**: propuesta IA con `work_order.division=COY` y `proposed_assigned_to` técnico de COY → SUPERVISOR de Coyhaique POSTea `apply/` → 200, propuesta queda APPROVED, WO actualizada, notificación al técnico.
- **SUPERVISOR aplica propuesta cross-division — bloqueado**: propuesta donde `work_order.division=COY` pero `proposed_assigned_to` es técnico de Cochrane → SUPERVISOR de Coyhaique POSTea `apply/` → 403 con mensaje "Esta propuesta involucra recursos fuera de tu división".
- **SUPERVISOR rechaza propuesta same-division — happy**: SUPERVISOR de Coyhaique POSTea `reject/` sobre propuesta de su división → 200, status REJECTED.
- **SUPERVISOR rechaza propuesta cross-division — bloqueado**: SUPERVISOR de Coyhaique POSTea `reject/` sobre propuesta cross-división → 403.
- **Routing notificación propuesta same-division**: crear propuesta cuyo alcance está 100% dentro de Coyhaique → se generan rows en `Notification` para SUPERVISOR(es) de COY + todos los PLANNER+ de la company. NO se genera para SUPERVISORES de otras divisiones.
- **Routing notificación propuesta cross-division**: crear propuesta donde `work_order.division=COY` pero `proposed_assigned_to.division=CCH` → se genera notificación SOLO para PLANNER+. Ningún SUPERVISOR recibe la notificación.
- **Race condition apply**: dos usuarios (supervisor de COY + planner) abren la misma propuesta y POSTean `apply/` casi simultáneo. El primero gana (status APPROVED). El segundo recibe 409 Conflict con mensaje "Esta propuesta ya fue resuelta por <decided_by> hace <Xs>".

---

## 6. Frontend desktop

### 6.1 Estructura

```
frontend/src/api/planning.ts                              CRUD typed (calendar, availability, schedule, assignable, bulk, proposals)
frontend/src/api/notifications.ts                         CRUD typed (list, mark_read, mark_all_read, register_push)
frontend/src/stores/planning.ts                           Pinia store
frontend/src/stores/notifications.ts                      Pinia store + websocket/polling
frontend/src/pages/planning/PlanningPage.vue              Página raíz desktop
frontend/src/pages/planning/PlanningCalendarGrid.vue      Grid 17h × 7d
frontend/src/pages/planning/PlanningTaskBlock.vue         Bloque visual de OT
frontend/src/pages/planning/PlanningPersonRow.vue         Row con header (avatar + carga semanal sparkline)
frontend/src/pages/planning/UnassignedTasksDrawer.vue     Drawer lateral con OTs sin schedule
frontend/src/pages/planning/AssignTaskDialog.vue          Modal selección de OT para slot
frontend/src/pages/planning/AvailabilityFinder.vue        Modal "¿quién está libre?" (F1 desktop)
frontend/src/pages/planning/BulkReassignDialog.vue        Modal preview + confirm de bulk reschedule (F2)
frontend/src/pages/planning/PlanningProposalCard.vue      Tarjeta accionable de propuesta pendiente (F5)
frontend/src/pages/planning/PlanningQuickCommand.vue      Command palette (Ctrl+K)
frontend/src/pages/planning/__tests__/planning.spec.ts    vitest del store
```

### 6.2 PlanningPage — composición desktop

Estructura simplificada respecto a V1 (2 tabs, no 3):

```vue
<q-page>
  <header>
    <WeekNavigator />                         <!-- ◀ semana XX | DatePicker | hoy ▶ -->
    <q-select v-model="filterDivision" :options="divisions" />  <!-- filtro persistente -->
    <q-btn icon="bolt" label="Disponibilidad ahora" @click="openAvailability" />  <!-- F1 -->
    <q-btn icon="search" label="⌘K" @click="openQuickCommand" />
  </header>

  <q-tabs v-model="tab">
    <q-tab name="people" label="Personas" />
    <q-tab name="crews" label="Cuadrillas" />
  </q-tabs>

  <q-tab-panels v-model="tab">
    <q-tab-panel name="people">
      <PlanningCalendarGrid :rows="rows" :week="weekStart"
        @move="handleMove" @click-empty="openAssignDialog"
        @bulk-action="openBulkReassignDialog" />
    </q-tab-panel>
    <q-tab-panel name="crews">
      <PlanningCalendarGrid :rows="crewRows" ... />
    </q-tab-panel>
  </q-tab-panels>

  <UnassignedTasksDrawer :tasks="unassignedTasks" />
  <PlanningProposalsTray :proposals="pendingProposals" />  <!-- F5 -->
  <AssignTaskDialog v-model="assignDialogOpen" :slot-info="selectedSlot" />
  <AvailabilityFinder v-model="availabilityOpen" />
  <BulkReassignDialog v-model="bulkOpen" :from-user="selectedFromUser" />
  <PlanningQuickCommand v-model="quickOpen" />
</q-page>
```

### 6.3 PlanningCalendarGrid

Grid CSS estilo horario (1 persona/cuadrilla a la vez, selector arriba):

- Header: `grid-template-columns: 80px repeat(7, 1fr)` (col 1 = horas, col 2-8 = días).
- Body: 17 filas de 60px = 06:00 a 22:00.
- Cada celda hora-día es droppable.
- `PlanningTaskBlock` posicionado con `grid-column: <day_index + 2> / span 1`, `grid-row: <hour_index + 2> / span <duration_hours>`.

**Heat map de carga (NUEVO vs V1):** sobre el row header de cada persona/cuadrilla, mini-sparkline ECharts mostrando % de carga por día de la semana. Color: verde <60% / amarillo 60-90% / rojo >90%.

**Drag-and-drop con `vuedraggable`:**
- Bloque draggable dentro del grid → cambia `window_start`/`window_end`.
- Bloque draggable desde `UnassignedTasksDrawer` al grid → asigna + setea ventana.
- En desktop solamente. En mobile se desactiva (ver §7).

**Resize horizontal (extender duración):** handle visual en borde derecho con cursor `ew-resize`. `mousedown` + `mousemove` calcula delta en horas → `window_end += delta`. `mouseup` → PATCH `schedule/`.

**Feedback visual durante drag:**
- Slots compatibles: borde verde tenue.
- Slots con conflicto (la persona ya tiene OT solapada): borde amarillo + tooltip "se solapará con WO-XXX".
- Slots inválidos (pasado más de 24h, día fuera de rango): rojo + cursor `not-allowed`.

**Optimistic update + concurrencia:**
- Al drop, store hace update local + PATCH con `If-Match: <updated_at>`.
- 412 → re-fetch de la WO + toast "Otro usuario modificó esta OT, recargando".
- 4xx/5xx → rollback + toast de error.

### 6.4 AvailabilityFinder (F1 desktop)

Modal grande:

```
┌─────────────────────────────────────────────────────────┐
│ ¿Quién está disponible?                                 │
│                                                         │
│ Cuándo: [DatePicker] [TimePicker] Duración: [2h ▼]      │
│ División: [Todas ▼]    Solo libres ahora: [✓]           │
│                                                         │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ Juan Caro                              ★★★★★  92%  │ │
│ │ TECHNICIAN · Coyhaique                              │ │
│ │ Libre desde 14:00 hasta 18:00 (4h)                  │ │
│ │ Carga hoy: ████░░░░░░ 25%                           │ │
│ │ Razones: Disponible · Misma división · Carga baja   │ │
│ │ [Asignar OT pendiente] [Ver calendario]             │ │
│ └─────────────────────────────────────────────────────┘ │
│ ... 9 candidatos más ...                                │
└─────────────────────────────────────────────────────────┘
```

Click "Asignar OT pendiente" → abre `AssignTaskDialog` con `for_user` precargado.

### 6.5 PlanningQuickCommand (Ctrl+K)

Command palette estilo VS Code / Linear. Acepta:

- `asignar WO-2026-0042 a juan` → identifica OT por número, user por fuzzy match → muestra preview → Enter aplica.
- `mover WO-2026-0042 a mañana 10:00` → reschedule.
- `quien libre hoy 14:00` → abre AvailabilityFinder con filtros precargados.
- `tareas de juan` → filtra grid a Juan.

Implementación: input + lista de sugerencias. Parser regex muy simple para Sub-A/B; en Sub-C se conecta al asistente IA (`ai_service.py`) que entiende lenguaje natural.

### 6.6 PlanningProposalsTray (F5 desktop)

Drawer derecho colapsable. Lista de `PlanningProposal` con `status=PENDING` para la company del user. Cada tarjeta:

```
┌───────────────────────────────────────────┐
│ 🤖 Asistente IA · hace 5 min               │
│                                           │
│ Reasignar WO-2026-0089 a Juan Caro        │
│ Inspección urgente cavitación BMB-COY-101 │
│                                           │
│ De:  Pedro González (vacaciones desde mañana) │
│ A:   Juan Caro (libre 14:00-18:00, misma div)│
│ Cuándo: mañana 14:00 (4h)                 │
│                                           │
│ Razón: "Pedro inicia vacaciones el        │
│ 30/04 según Recursos Humanos. Juan tiene  │
│ historial con esta bomba."                │
│                                           │
│ [✗ Rechazar]  [✎ Editar]  [✓ Aprobar]     │
└───────────────────────────────────────────┘
```

Aprobar: confirma con un toast + close. Editar: abre el modal de schedule con los valores propuestos pre-cargados, el usuario los ajusta y `apply/` con esos override.

### 6.7 i18n

Claves nuevas en `es.json` / `en.json` / `pt.json` bajo `nav.planning`, `planning.title`, `planning.tabs.{people,crews}`, `planning.weekNavigation.{prev,next,today}`, `planning.unassigned.{title,empty}`, `planning.availability.{title,when,duration,division,reasons.*}`, `planning.assignDialog.*`, `planning.bulk.{title,preview,confirm,affected}`, `planning.proposals.{title,empty,approve,reject,edit,source.*}`, `planning.quickCommand.*`, `notifications.*`. Lista completa la deriva el implementador.

---

## 7. Frontend mobile (NUEVO — antes faltaba)

**No es la misma página adaptada con media queries — es un set de vistas distintas.** El usuario en celular tiene casos de uso distintos del desktop.

### 7.1 Detección de mobile

Quasar expone `$q.platform.is.mobile` y `$q.screen.lt.sm`. Combinar:

```typescript
const isMobile = computed(() => $q.platform.is.mobile || $q.screen.lt.sm)
```

`PlanningPage.vue` decide qué template renderizar. Alternativa: dos rutas separadas `/planning` y `/planning/m` con redirect — más simple, recomendada.

### 7.2 Mobile — pantalla principal: "Mi día"

Ruta default tras tap en sidebar para usuario en mobile. Lista vertical estilo agenda del día actual:

```
┌─────────────────────────────┐
│ Hoy, mié 29 abr   [⌄ otro día]│
├─────────────────────────────┤
│ 🟢 LIBRE  06:00 - 08:00     │
├─────────────────────────────┤
│ 🟠 WO-2026-0042             │
│ Inspección BMB-COY-101      │
│ HIGH · 4h                   │
│ 08:00 - 12:00               │
├─────────────────────────────┤
│ 🟢 LIBRE  12:00 - 14:00     │
├─────────────────────────────┤
│ 🟣 WO-2026-0050 (cuadrilla) │
│ Mantención semanal sopladores│
│ MED · 2h                    │
│ 14:00 - 16:00               │
├─────────────────────────────┤
│ 🟢 LIBRE  16:00 - 22:00     │
└─────────────────────────────┘
[≡] Mi semana  [👥] Equipo  [⚡ FAB voz]
```

- Tap en bloque OT → bottom sheet con detalle + acciones (Iniciar, Pausar, Mover, Reasignar, Cancelar).
- Tap en bloque LIBRE → bottom sheet "Asignar OT" con buscador + sugerencias del endpoint `assignable-tasks/`.
- Cambio de día por swipe izq/der o tap en el header.
- Switch a "Mi semana" → vista compacta scrollable con todos los días en columna.

### 7.3 Mobile — vista "Equipo"

Lista de personas (filtrable por división) con sparkline de carga del día y siguiente hueco libre:

```
┌─────────────────────────────┐
│ Juan Caro · COY · Técnico   │
│ ████░░░░░░ 40%              │
│ Próximo libre: hoy 14:00    │
│ [Ver día] [Asignar tarea]   │
├─────────────────────────────┤
│ Pedro González · COY · Técnico│
│ ██████████ 100%  ⚠ saturado │
│ Próximo libre: mañana 08:00 │
│ [Ver día]                   │
└─────────────────────────────┘
```

### 7.4 Mobile — vista "Disponibles" (F1 mobile)

La vista crítica para emergencias. Acceso directo desde un FAB rojo "Buscar disponible" (o botón en el banner de OTs sin asignar):

```
┌─────────────────────────────┐
│ ¿Quién puede tomar esto?    │
│                             │
│ Tarea: WO-2026-0089         │
│ Inspección BMB-COY-101      │
│ Duración est: 4h            │
│ Para: ahora ▼               │
│ División: Coyhaique ▼       │
│                             │
│ Top 3:                      │
│ ┌─────────────────────────┐ │
│ │ Juan Caro       92% ★   │ │
│ │ Libre 4h · misma división│ │
│ │ [Asignar a Juan]        │ │
│ └─────────────────────────┘ │
│ ┌─────────────────────────┐ │
│ │ María López     78% ★   │ │
│ │ Libre 2h · misma división│ │
│ │ [Asignar a María]       │ │
│ └─────────────────────────┘ │
└─────────────────────────────┘
```

Tap en "Asignar a Juan" → confirma con un toast + push a Juan + cierre. **3 taps desde la notificación de OT creada**: F1 cumple objetivo de <30s.

### 7.5 Mobile — bottom sheet "Mover OT"

En lugar de drag-drop, tap en una OT abre bottom sheet:

```
┌─────────────────────────────┐
│  Mover WO-2026-0042         │
│                             │
│ Cuándo:                     │
│  [Hoy ▼]  [10:00 ▼]         │
│  Duración: [4h ▼]           │
│                             │
│ Asignar a:                  │
│  [Juan Caro ▼]              │
│   o [Cuadrilla COY-A ▼]     │
│                             │
│ Razón (opcional):           │
│  [______________________]   │
│                             │
│ [Cancelar]  [Mover]         │
└─────────────────────────────┘
```

Mismo PATCH endpoint que desktop.

### 7.6 Mobile — propuestas como notificaciones nativas

Cuando llega una `PlanningProposal` para un planner/super en mobile:

1. Push notification de la PWA: "🤖 Sugerencia: reasignar WO-XXX a Juan Caro".
2. Tap → abre la app en `/planning?proposal=<id>` con la tarjeta abierta a pantalla completa.
3. Botones grandes Aprobar / Rechazar / Editar.
4. Confirma con haptic feedback (Quasar `$q.notify` con `vibrate: true`).

### 7.7 FAB de voz

Botón flotante (ya existe en la app — el del asistente IA). En mobile, tap inicia reconocimiento de voz (Web Speech API). Frases reconocidas (intents en `frontend/src/offline/aiEngine.ts`, extender con planning):

- "asignar tarea X a Juan" → identifica WO + user → confirm con preview.
- "quién está libre ahora" → abre vista Disponibles.
- "mover mi tarea de las 10 a las 14" → reschedule de la OT del usuario en ese horario.
- "reasignar las tareas de Juan a Pedro hasta el viernes" → bulk reassign con preview.
- "cancelar tarea X" → cancela con confirm.

Cada intent reconocido offline arma la petición REST y muestra preview antes de aplicar. Si el intent no matchea offline y hay conexión, fallback a Claude Sonnet (online).

---

## 8. Integración con asistente IA interno (Sub-C principalmente)

El asistente IA del sistema (`maintenance/ai_service.py` con Claude Sonnet) ya conoce el contexto operacional via system prompt. Para Sub-C, extender:

### 8.1 System prompt extension

En `_build_system_prompt`, agregar bloque común a todos los profiles:

```
HERRAMIENTA DE PLANIFICACIÓN:
Tienes capacidad de generar PROPUESTAS de planificación que el planner o supervisor aprueba o rechaza.
Nunca modificas órdenes de trabajo directamente.

Cuando el usuario pida cosas como:
- "reasigna las tareas de X a Y"
- "quién puede atender esto"
- "mueve la OT XX a otro horario"

Tu respuesta debe incluir UN BLOQUE JSON con la propuesta:
```json
{
  "type": "planning_proposal",
  "work_order_id": "<uuid>",
  "proposed_assigned_to": "<uuid>",
  "proposed_window_start": "<iso>",
  "proposed_window_end": "<iso>",
  "rationale": "...",
  "confidence": 0.85
}
```

El sistema lo convertirá en una PlanningProposal pendiente para que el planner apruebe.
```

### 8.2 Flujo end-to-end con IA

1. Planner (mobile) habla al FAB de voz: *"Pedro se enfermó hasta el viernes, ¿qué hacemos con sus tareas?"*
2. El audio va a Web Speech → texto → asistente.
3. El asistente offline detecta "se enfermó" + "qué hacemos" → no es un intent simple, escala a Claude Sonnet.
4. Sonnet recibe el contexto inyectado (tareas de Pedro esta semana, OTs de la company, técnicos disponibles via `availability/` interno).
5. Sonnet responde: *"Pedro tiene 7 OTs entre hoy y el viernes. Sugiero reasignar 4 a Juan Caro (misma división, carga 40%) y 3 a María López. ¿Apruebas?"* + 7 bloques JSON de propuestas.
6. El frontend parsea los bloques → llama a `POST /planning/proposals/` por cada uno con `source=AI_ASSISTANT, created_by=request.user`.
7. Las 7 propuestas aparecen en `PlanningProposalsTray` (desktop) o como notificaciones (mobile).
8. Planner o supervisor (de la división afectada) aprueba con tap — puede aprobar todas, una por una, o rechazar y editar.

### 8.3 Handler offline para casos simples

En `aiEngine.ts`, agregar 4-5 intents de planning que NO requieren Sonnet:

- `who_is_free_now` → llama a `availability/?at=now`.
- `assign_to_user` → identifica WO + user por fuzzy → preview en bottom sheet.
- `move_my_task` → reschedule de OT del usuario.
- `bulk_reassign` → preview de bulk-reschedule.

Esto cubre el 70% de casos sin gastar tokens de Sonnet.

---

## 9. Hooks para n8n / automation externa (Sub-C)

### 9.1 Caso de uso disparador

Ejemplo concreto que motiva la integración: en APA, una alerta SCADA crítica de cavitación en BMB-COY-101 dispara un webhook a n8n. n8n:
1. Consulta `GET /automation/availability/?division=<COY_id>&duration_hours=2&priority=HIGH`.
2. Recibe top-3 candidatos.
3. Pasa el contexto a Claude (vía API directa de Anthropic, fuera del sistema) con prompt: *"Alerta crítica X, candidatos Y, ¿cuál es el mejor?"*.
4. Claude devuelve "Juan Caro porque...".
5. n8n llama a `POST /automation/proposals/` con `proposed_assigned_to=Juan, source=AUTOMATION, rationale=...`.
6. El push se enruta al SUPERVISOR de la división afectada (o al PLANNER si la propuesta cruza divisiones); aprueba con tap.

**Beneficio:** la lógica de negocio queda en n8n (modificable sin tocar Sentinel), Sentinel solo expone APIs y maneja la aprobación humana.

### 9.2 Implementación

- Modelo `AutomationToken` (clonar `ScadaIngestionToken`).
- Modelo `AutomationWebhook` (ver §5.2.7).
- Endpoint `POST /api/v1/automation/proposals/` con auth por token.
- Endpoint `GET /api/v1/automation/availability/` con auth por token.
- Celery task `dispatch_automation_webhook(event_type, payload, company_id)` que itera webhooks activos y POSTea con HMAC signature.
- Triggers iniciales (signal handlers):
  - `WorkOrder.post_save` con `priority=EMERGENCY` y `created`: emite `work_order.created.emergency`.
  - `Alert.post_save` con `severity=CRITICAL`: emite `alert.created.critical`.

### 9.3 Documentación pública

Al cerrar Sub-C, generar `docs/AUTOMATION-API.md` con:

- Cómo crear un AutomationToken (admin Django).
- Shape de payloads outbound y inbound.
- Ejemplo n8n workflow exportable (`.json` en `docs/n8n-examples/`).
- HMAC verification snippet.

---

## 10. Sub-etapas y mini-commits

### 10.1 Filosofía de implementación

La feature se entrega en 3 sub-etapas (A, B, C). **Cada sub-etapa se descompone en mini-commits ordenados de lo más general a lo más particular**, donde "general" significa lo que otras piezas necesitan como dependencia. El orden canónico:

1. **Modelos + migraciones** antes que **endpoints** (los endpoints leen/escriben modelos).
2. **Endpoints de lectura** antes que **endpoints de mutación** (las mutaciones suelen depender del shape de lectura para responder).
3. **Backend completo** antes que **frontend** (el frontend consume el contrato del backend).
4. **Frontend infra (api + stores)** antes que **frontend UI** (las páginas consumen los stores).
5. **Frontend read-only** antes que **frontend interactivo** (drag-drop, dialogs, etc. dependen del scaffolding).
6. **Desktop** antes que **mobile** (el mobile reusa stores y patrones del desktop, no al revés).
7. **Lógica core** antes que **side-effects** (notificaciones, push, hooks externos).

**Cada mini-commit es atómico**: deja la rama compilable, con todos los tests previos verdes y los nuevos tests del propio commit verdes. Si algo se rompe en el mini-commit N, NO se avanza al N+1 hasta arreglarlo. No hay commits "intermedios rotos".

**Cada mini-commit cierra con esta secuencia obligatoria**:

```bash
# Backend (si tocó backend)
python manage.py test maintenance accounts core notifications --keepdb

# Frontend (si tocó frontend)
cd frontend && npm run test && npm run typecheck

# Si cualquiera falla → arreglar antes de commit. NO commit con tests rojos.
```

Mensaje de commit sugerido: `feat(planning): A1 — modelos PlanningProposal + Notification + audit`. Co-Authored-By al final como siempre.

---

### 10.2 Sub-etapa A — Lectura, asignación manual y proposals básico

**Estimación total: 8-10h** (8 mini-commits)

**Objetivo:** un usuario puede ver el calendario completo de su tenant, consultar quién está libre, asignar OTs sin asignar vía dialog (sin drag-drop), ver propuestas pendientes y aprobar/rechazar. Mobile muestra "Mi día" read-only.

#### A1 — Modelos + migraciones + audit
**~45 min · backend solo**

Lo más general: las tablas y la migración aditiva. Sin endpoints todavía.

- Crear modelos `PlanningProposal`, `Notification`, `AutomationToken`, `AutomationWebhook`. Los dos últimos solo modelo + admin Django, sus endpoints vienen en Sub-C.
- Migración aditiva única.
- `register_audit_model(PlanningProposal)` en `MaintenanceConfig.ready()`. `Notification`, `AutomationToken` y `AutomationWebhook` NO se auditan (alta frecuencia las dos primeras, escasas las dos últimas).
- Admin Django con `list_display`, `list_filter`, `readonly_fields` apropiados.

**Tests verdes:**
- `PlanningProposal` creada con defaults correctos (`status=PENDING`, `expires_at=now()+24h`).
- Choices de `Source` y `Status` validados.
- `Notification` con `is_read=False` por default.
- Audit: crear una `PlanningProposal` deja entry en `AuditLog`.
- Audit silencio: crear una `Notification` NO deja entry en `AuditLog`.

**Archivos principales:** `maintenance/models.py`, `notifications/models.py` (si app aparte; si no, `core/models.py`), migraciones, `maintenance/apps.py`, `maintenance/admin.py`, `maintenance/tests.py`.

#### A2 — Endpoints de lectura (calendar + availability + assignable-tasks)
**~90 min · backend solo**

Las 3 lecturas que el frontend va a consumir. Agrupadas porque comparten serializers de tareas y servicios de scoring.

- `GET /planning/calendar/` con `dimension=people|crews`, filtros `division`, `user`, `week`. Propagación crew→user. Cap 200 con `truncated:true`.
- `GET /planning/availability/` con scoring transparente documentado (fórmula de §5.2.2).
- `GET /planning/assignable-tasks/` con sort por priority/window_ideal y opcional `for_user`.
- Lógica reusable en `maintenance/planning_services.py` (calcular carga, propagar crew, score de candidato).

**Tests verdes (5 escenarios × 3 endpoints + adicionales):**
- 5 escenarios mínimos por endpoint.
- Propagación crew→user en `calendar/`.
- Availability ranking: same-division > cross-division con misma carga.
- Availability ranking: carga baja > carga alta con misma división.
- `assignable-tasks?for_user=...` prioriza tareas de la división del user.

**Archivos:** `maintenance/planning_views.py`, `maintenance/planning_serializers.py`, `maintenance/planning_services.py`, `maintenance/urls.py`, `maintenance/tests.py`.

#### A3 — Endpoint schedule/ PATCH con permisos supervisor + concurrencia
**~75 min · backend solo**

Primera mutación. Foco en permisos y concurrencia porque el resto de Sub-A va a depender de este endpoint.

- `PATCH /planning/work-orders/<id>/schedule/`.
- Permisos `IsSupervisorOrAbove` con defense in depth same-division (§5.2.3).
- Header `If-Match` → 412 si hay mismatch.
- Notification `WO_ASSIGNED` para nuevo asignado, `WO_RESCHEDULED` para anterior si cambió.

**Tests verdes:**
- 5 escenarios mínimos.
- SUPERVISOR same-division happy.
- SUPERVISOR cross-division → 403.
- SUPERVISOR cross-division en assignment → 400.
- If-Match viejo → 412.
- Cambio de `assigned_to` crea row en `Notification`.
- Audit log entry.

**Archivos:** mismos que A2 + dispatch de notificaciones.

#### A4 — Endpoints proposals/ + notifications/
**~90 min · backend solo**

Cierra el backend de Sub-A. Es el más complejo porque introduce el lifecycle de propuestas y el routing.

- `POST/GET/RETRIEVE /planning/proposals/`, `POST .../apply/`, `POST .../reject/` con permisos same-division para SUPERVISOR (§5.2.6).
- `notify_proposal_pending(proposal)` en `planning_services.py` con routing inteligente (§5.2.6).
- Cron task de expiración registrado en Celery beat.
- `GET /notifications/`, `POST /notifications/<id>/mark_read/`, `POST /notifications/mark_all_read/`.

**Tests verdes:**
- 5 escenarios × 2 endpoints (proposals + notifications).
- Lifecycle PENDING → APPROVED aplica cambios a la WO + AuditLog.
- Lifecycle PENDING → REJECTED.
- Expiración: factory con `expires_at=now()-1h` + cron → status EXPIRED.
- SUPERVISOR apply same-division ✓, cross-division 403, reject same/cross.
- Race condition: dos applies concurrentes → segundo recibe 409.
- Routing same-division: notifica supervisor + planner, NO a otras divisiones.
- Routing cross-division: notifica solo planner.
- `mark_read` setea `read_at` y `is_read=True`.

**Archivos:** mismos + `maintenance/tasks.py` (Celery task de expiración) + `sentinel_cmms/celery.py` o donde estén las beat schedules.

**Checkpoint:** al cerrar A4, todo el backend de Sub-A está listo. Validar manualmente con `curl` o Postman antes de empezar el frontend.

#### A5 — Frontend infra (api + stores)
**~60 min · frontend solo**

Capa de comunicación con el backend, sin UI todavía.

- `frontend/src/api/planning.ts` typed (calendar, availability, schedule, assignable, proposals create/apply/reject).
- `frontend/src/api/notifications.ts` typed (list, mark_read, mark_all_read).
- `frontend/src/stores/planning.ts` Pinia con state: weekStart, selectedTab, selectedUser, selectedCrew, filterDivision, rows, unassignedTasks, pendingProposals + methods: loadCalendar, scheduleWO, createProposal, applyProposal, rejectProposal.
- `frontend/src/stores/notifications.ts` con polling cada 30s para Sub-A (push viene en Sub-B).

**Tests verdes:**
- Vitest del store mockeando `@/api/planning`: loadCalendar parsea bien, error rollback, applyProposal actualiza el state.
- `npm run typecheck` verde.

**Archivos:** los 4 nuevos.

#### A6 — Frontend desktop página read-only + dialogs
**~120 min · frontend solo**

Toda la UI desktop en un solo commit porque las piezas son interdependientes (la página monta los componentes hijos).

- `PlanningPage.vue` con header, 2 tabs (Personas/Cuadrillas), filtro división, week navigator.
- `PlanningCalendarGrid.vue` (sin drag-drop, solo render).
- `PlanningTaskBlock.vue` (click → modal info-only).
- `PlanningPersonRow.vue` con sparkline ECharts de heat map carga semanal.
- `UnassignedTasksDrawer.vue`.
- `AssignTaskDialog.vue` (asignación desde slot vacío via select).
- `AvailabilityFinder.vue` (modal "¿quién está libre?").
- `PlanningProposalsTray.vue` (drawer derecho colapsable con tarjetas + Aprobar/Rechazar).

**Tests verdes:**
- `npm run typecheck` verde.
- `npm run test` (los del store ya pasan; no se montan páginas en vitest).
- **Smoke manual desktop**: login `superintendente.apa`, abrir `/planning`, navegar tabs, cambiar week, click en bloque OT (modal info), click en slot vacío (dialog asignar), abrir AvailabilityFinder, abrir tray de propuestas.

**Archivos:** los 8 componentes nuevos + `PlanningPage.vue`.

#### A7 — Frontend mobile "Mi día" read-only
**~60 min · frontend solo**

- Detección de mobile en `PlanningPage.vue` con redirect a `/planning/m`.
- `PlanningMobilePage.vue` o estructura `pages/planning/mobile/MyDayPage.vue` con lista vertical agenda del día actual.
- Tap bloque OT → bottom sheet info-only (sin acciones de mutación todavía).
- Tap bloque LIBRE → placeholder "Disponible para asignación" (acciones reales en B5).
- Swipe izq/der para cambiar día.

**Tests verdes:**
- typecheck + vitest del store siguen verdes (no debería romper nada).
- Smoke manual mobile: Chrome DevTools emular iPhone 12, login `tecnico.apa`, abrir `/planning`, ver agenda, swipe entre días.

**Archivos:** `pages/planning/mobile/MyDayPage.vue` + redirect en router o en `PlanningPage.vue`.

#### A8 — i18n + sidebar + router + cierre Sub-A
**~45 min · cross-cutting**

- Claves nuevas en `es.json`, `en.json`, `pt.json` (lista del §6.7 + mobile).
- `MainLayout.vue`: agregar item `nav.planning` con icon `calendar_view_week`, roles `SUPERINTENDENT/PLANNER/SUPERVISOR/TECHNICIAN`. Sin propiedad `module:` (transversal).
- `router/index.ts`: rutas `/planning` (desktop) y `/planning/m` (mobile) con redirect según `$q.platform.is.mobile`.
- `ADMIN_BLOCKED_ROUTES` para PLATFORM_ADMIN.
- TECHNICIAN solo accede a `/planning/m` (validar en `meta.roles` + redirect si entra por desktop).

**Tests verdes:**
- typecheck verde.
- **Smoke cross-tenant cross-rol obligatorio**:
  - `superintendente.apa` (APA, sanitaria) → ve "Planificación" en sidebar, abre desktop, todo funciona.
  - `superintendente.mdn` (MDN, minería) → **también** ve "Planificación", confirma transversalidad.
  - `planner.apa` → ve, accede.
  - `supervisor.coyhaique@apa` → ve, accede.
  - `tecnico.apa` en desktop → NO ve sidebar item; en mobile → ve "Mi día".
  - `viewer.apa` → NO ve.
  - `platform.admin` → no aplica (blocked route).
- TODO.md: agregar sección "Etapa PLAN" con Sub-A `[x]` y commit hash.

**Commit final de Sub-A**.

**Criterio de cierre Sub-A:** un superintendente puede ver el calendario completo, ejecutar Availability Finder, asignar OTs sin asignar vía dialog, ver propuestas pendientes (creadas por seed), aprobar/rechazar. Cross-tenant verificado. Mobile read-only en "Mi día".

---

### 10.3 Sub-etapa B — Interactividad: drag-drop, bulk, mobile actions, push

**Estimación total: 6-8h** (6 mini-commits)

**Objetivo:** F1 (asignar emergencia desde mobile) <30s, F2 (bulk reassign) <60s, drag-drop fluido en desktop, push PWA funcionando.

#### B1 — Endpoint bulk-reschedule/ + UserPushSubscription model
**~75 min · backend**

- `POST /planning/bulk-reschedule/` con `preview=true|false` (§5.2.5).
- Permisos `IsSupervisorOrAbove` con defense in depth same-division.
- Modelo `UserPushSubscription` (id, user, endpoint, p256dh_key, auth_key, user_agent, created_at, last_used_at).
- Migración aditiva.

**Tests verdes:**
- 5 escenarios mínimos.
- Preview no escribe DB.
- Apply en transacción + N notificaciones generadas.
- SUPERVISOR same-division happy, cross-division 403.
- Warning visible cuando una OT está IN_PROGRESS y se mueve.

**Archivos:** `maintenance/planning_views.py`, `accounts/models.py` (o donde vivan los push subs), migración.

#### B2 — Backend push delivery
**~60 min · backend**

- `POST /api/v1/push/subscribe/` (registrar subscription del browser/PWA del user).
- `POST /api/v1/push/unsubscribe/`.
- Celery task `deliver_push_notification(notification_id)` con `pywebpush` (agregar a `requirements.txt`).
- VAPID keys configurables vía env vars.
- Trigger: signal `post_save` de `Notification` encola la task si el recipient tiene subscriptions activas.

**Tests verdes:**
- 5 escenarios mínimos del endpoint subscribe.
- Crear `Notification` con recipient que tiene subscription → la task se encola (mock pywebpush).
- Subscription expirada (410 Gone de pywebpush) → marca subscription `is_active=False`.

**Archivos:** `accounts/views.py` o new app `push/`, `notifications/tasks.py`, settings.

#### B3 — Frontend desktop drag-drop + resize
**~120 min · frontend**

El más visualmente intenso. Aquí se introduce `vuedraggable`.

- Agregar `vuedraggable@4.x` a `package.json`.
- `PlanningCalendarGrid.vue` envuelve cada slot droppable.
- Drag de bloque entre slots → PATCH `schedule/` con optimistic update + rollback en error.
- Drag desde `UnassignedTasksDrawer` al grid → asigna + setea ventana.
- Resize horizontal del borde derecho → cambia `window_end`.
- Feedback visual: slots compatibles verde tenue, conflictivos amarillo, inválidos rojo.

**Tests verdes:**
- typecheck verde.
- Vitest del store cubre `moveTask` (optimistic + rollback).
- Smoke manual desktop: arrastrar OT entre días, resize, drag desde drawer al calendario, validar que el PATCH se hace y la UI refleja.

**Archivos:** `PlanningCalendarGrid.vue`, `PlanningTaskBlock.vue`, `stores/planning.ts` (extension de `moveTask`), `package.json`.

#### B4 — Frontend desktop BulkReassignDialog + QuickCommand (Ctrl+K)
**~75 min · frontend**

- Botón "Reasignar todas las tareas" en header de cada `PlanningPersonRow`.
- `BulkReassignDialog.vue` con preview obligatorio + botón Confirmar.
- `PlanningQuickCommand.vue` con input + parser regex de comandos (§6.5).
- Atajo Ctrl+K (o ⌘K en Mac) global desde `PlanningPage.vue`.

**Tests verdes:**
- typecheck.
- Vitest del store cubre `bulkReschedule` (preview vs apply).
- Smoke manual: F2 cronometrado en desktop (objetivo <60s).

#### B5 — Frontend mobile bottom sheets de acciones + vista Equipo
**~75 min · frontend**

- Tap bloque OT en mobile abre bottom sheet con: Iniciar / Pausar / Mover / Reasignar / Cancelar.
- Bottom sheet "Mover OT" con DatePicker + TimePicker + Duration select + assignTo + reason. Submit → PATCH.
- Vista "Equipo" (`pages/planning/mobile/TeamPage.vue`) con lista de personas + sparkline + próximo libre.
- Navegación bottom: Mi día / Equipo / Disponibles (esta última en B6).

**Tests verdes:**
- typecheck.
- Smoke mobile: tap OT, mover OT con bottom sheet, ver vista Equipo.

#### B6 — Frontend mobile vista Disponibles (F1) + push PWA
**~90 min · frontend**

El commit más visible para el caso operacional crítico (F1).

- `pages/planning/mobile/AvailablePage.vue` con la UI de §7.4.
- Integración con `availability/` con filtros default `at=now`, `division=user.division`.
- Tap "Asignar a Juan" → confirm con haptic + cierre.
- **Push PWA**:
  - Service worker registra `pushManager.subscribe` al login.
  - Recepción de push → click → router push a `/planning?proposal=<id>` o `/planning/m`.
  - Permisos del browser: prompt al user en primer login post-Sub-B.

**Tests verdes:**
- typecheck.
- **Smoke F1 cronometrado** (criterio de cierre Sub-B): emular iPhone 12, simular OT crítica creada, abrir notificación push → tap "Buscar disponible" → tap candidato → confirmar. Total <30s.
- Smoke F2 desktop <60s (debe seguir verde de B4).

**Commit final de Sub-B**.

**Criterio de cierre Sub-B:** F1 <30s mobile, F2 <60s desktop, drag-drop fluido, push PWA funcionando en al menos Chrome y Safari iOS.

---

### 10.4 Sub-etapa C — Automation: AI assistant + n8n hooks

**Estimación total: 5-7h** (5 mini-commits)

**Objetivo:** un planner/supervisor puede decir al FAB "Pedro se enfermó hasta el viernes" y recibir N propuestas accionables. Un POST de n8n a `/automation/proposals/` con token válido genera una propuesta consumible por la UI.

#### C1 — Endpoints /automation/* con AutomationToken auth
**~75 min · backend**

- `POST /api/v1/automation/proposals/` y `GET /api/v1/automation/availability/` con auth por header `X-Automation-Token`.
- Patrón clonado de `ScadaIngestionToken` (modelo ya existente — verificar y reusar admin/views si aplica).
- Token asociado a Company; propuesta creada con `source=AUTOMATION`, `created_by=null`.

**Tests verdes:**
- 5 escenarios mínimos × 2 endpoints.
- Token inválido → 401.
- Token de otra company intentando crear propuesta → 403/404.
- Propuesta creada vía automation aparece en `/planning/proposals/?source=AUTOMATION` para PLANNER+ de esa company.

#### C2 — Webhook outbound + signal handlers
**~75 min · backend**

- Endpoint admin para CRUD de `AutomationWebhook`.
- Celery task `dispatch_automation_webhook(event_type, payload, company_id, webhook_id)` con HMAC signature.
- Signal handlers:
  - `WorkOrder.post_save` con `priority=EMERGENCY` y `created` → emite `work_order.created.emergency`.
  - `Alert.post_save` con `severity=CRITICAL` y `created` → emite `alert.created.critical`.
- Retry con backoff (Celery default).

**Tests verdes:**
- Crear WO con priority=EMERGENCY → la task se encola (mock requests.post).
- Webhook inactive → no se encola.
- HMAC signature verificable con el secret.
- Multi-tenant: webhook de company A no recibe eventos de company B.

#### C3 — Backend ai_service.py extension
**~60 min · backend**

- Extender `_build_system_prompt` con bloque común a todos los profiles (§8.1).
- Agregar contexto inyectado por request: tareas asignadas a personas mencionadas, OTs activas, alerts recientes, técnicos disponibles via `availability/` interno.
- Parser de bloques JSON de propuestas en la respuesta de Claude → automáticamente crea `PlanningProposal(source=AI_ASSISTANT, created_by=request.user)`.

**Tests verdes:**
- Mock de Claude que devuelve respuesta con N bloques JSON → crea N PlanningProposals.
- Bloque JSON malformado → no se crea propuesta, se loggea error, el resto de la respuesta sigue mostrándose al user.
- system prompt incluye el bloque de planning para WATER_UTILITY (test del prompt rendered).
- system prompt incluye el bloque para MINING_CRUSHING.

#### C4 — Frontend aiEngine.ts intents offline de planning
**~75 min · frontend**

- 4-5 intents nuevos en `frontend/src/offline/aiEngine.ts` (§7.7):
  - `who_is_free_now` → llama a `availability/?at=now` y muestra modal.
  - `assign_to_user` → identifica WO + user por fuzzy → preview en bottom sheet.
  - `move_my_task` → reschedule de OT del usuario en horario indicado.
  - `bulk_reassign` → preview de bulk-reschedule.
  - `cancel_task` → cancela con confirm.
- Diccionario de sinónimos extendido con vocabulario de planificación.
- Fallback a Claude Sonnet si no matchea offline y hay conexión.

**Tests verdes:**
- typecheck.
- Vitest: cada intent con frase típica matchea correctamente.
- Vitest: frase ambigua (no matchea ningún intent) cae al fallback online.

#### C5 — Documentación + ejemplo n8n + smoke final
**~45 min · docs + smoke**

- `docs/AUTOMATION-API.md` con: cómo crear AutomationToken (admin Django), shape de payloads inbound y outbound, HMAC verification snippet en Python y JS, rate limits.
- `docs/n8n-examples/emergency-routing.json` exportable de un workflow n8n que: recibe webhook `work_order.created.emergency`, consulta `/automation/availability/`, llama a Claude Anthropic API directa, postea a `/automation/proposals/`.
- **Smoke end-to-end final**:
  - Disparar manualmente: `curl -X POST .../work-orders/` con priority=EMERGENCY → confirmar webhook outbound se enció (logs Celery).
  - Disparar manualmente: `curl -X POST /automation/proposals/` con token válido → confirmar propuesta aparece en UI del supervisor de la división.
  - Probar FAB de voz mobile: decir "Pedro se enfermó" → confirmar que aparecen propuestas en el tray (puede requerir Sonnet real, no mock).

**Commit final de Sub-C**.

**Criterio de cierre Sub-C:** la cadena completa SCADA → n8n → Claude → /automation/proposals/ → push a supervisor → tap Aprobar funciona end-to-end. AI assistant interno genera propuestas desde voz/texto.

---

### 10.5 Resumen visual de mini-commits

| Mini-commit | Tipo | Estimación | Bloquea |
|---|---|---|---|
| **A1** Modelos + migración + audit | Backend | 45m | A2..A8 |
| **A2** Endpoints lectura (calendar+availability+assignable) | Backend | 90m | A3, A5..A8 |
| **A3** Endpoint schedule/ PATCH + permisos supervisor | Backend | 75m | A4, A6..A8 |
| **A4** Endpoints proposals/ + notifications/ | Backend | 90m | A5..A8 |
| **A5** Frontend api/ + stores/ | Frontend | 60m | A6..A8 |
| **A6** Frontend desktop página + dialogs | Frontend | 120m | A7..A8 |
| **A7** Frontend mobile "Mi día" read-only | Frontend | 60m | A8 |
| **A8** i18n + sidebar + router + smoke | Cross | 45m | Sub-B |
| **B1** bulk-reschedule + UserPushSubscription | Backend | 75m | B2..B6 |
| **B2** Push delivery (pywebpush) | Backend | 60m | B6 |
| **B3** Drag-drop + resize desktop | Frontend | 120m | B4 |
| **B4** BulkReassignDialog + QuickCommand | Frontend | 75m | B5 |
| **B5** Mobile bottom sheets + vista Equipo | Frontend | 75m | B6 |
| **B6** Mobile vista Disponibles + push PWA | Frontend | 90m | Sub-C |
| **C1** Endpoints /automation/* | Backend | 75m | C2..C5 |
| **C2** Webhook outbound + signal handlers | Backend | 75m | C3..C5 |
| **C3** ai_service.py extension | Backend | 60m | C4..C5 |
| **C4** aiEngine.ts intents planning | Frontend | 75m | C5 |
| **C5** Docs + n8n example + smoke final | Docs | 45m | — |

**Total: 19 mini-commits, ~19-25h reales** (estimación conservadora; algunas piezas pueden salir más rápido si Code conoce bien el repo).

### 10.6 Cuándo abrir nueva sesión con Code

- **Cada sub-etapa (A, B, C) en sesión aparte** como mínimo. Llevarse 8 mini-commits + cierre + smoke a una sola sesión es factible pero ajustado.
- Si dentro de una sub-etapa Code se da cuenta a mitad de A4 que no entra, hacer **checkpoint commit** (parcial) y abrir nueva sesión con resumen del estado: "Vengo de cerrar A1-A3, A4 está a medias en `<archivo>`, falta `<X>`".
- Validar visualmente con el usuario después de cada sub-etapa (no después de cada mini-commit — sería ruido). Después de Sub-A, login y navegar; después de Sub-B, cronometrar F1 y F2; después de Sub-C, smoke end-to-end.

---

## 11. Cierre de mini-commit y de sub-etapa

Hay **dos niveles de cierre** distintos. El primero es rápido y se ejecuta tras cada mini-commit; el segundo es más exhaustivo y se hace al cerrar la sub-etapa completa.

### 11.1 Cierre de cada mini-commit (rápido)

Tras cada mini-commit (A1, A2, ..., C5), antes de hacer `git commit`:

1. Tests del scope tocado en verde:
   - Si tocó backend: `python manage.py test <app1> <app2> --keepdb` (apps relevantes al commit, no necesariamente todas).
   - Si tocó frontend: `cd frontend && npm run test && npm run typecheck`.
2. NO hacer `git commit` con tests rojos. Si hay rojo, arreglarlo o revertir el cambio antes de continuar.
3. Mensaje de commit: `feat(planning): <ID> — <descripción corta>`. Ejemplo: `feat(planning): A2 — endpoints lectura calendar+availability+assignable`.
4. Co-Authored-By al final del cuerpo del commit.

### 11.2 Cierre de cada sub-etapa (exhaustivo)

Tras el último mini-commit de la sub-etapa (A8 / B6 / C5):

1. **Suite completa backend en verde:**
   ```bash
   python manage.py test maintenance accounts core notifications --keepdb
   ```
2. **Suite completa frontend en verde:**
   ```bash
   cd frontend && npm run test && npm run typecheck
   ```
3. **Smoke test manual cross-profile** (validar transversalidad — obligatorio en cada sub-etapa):
   - Login `superintendente.apa / DemoLocal2026!` (sanitaria APA): sidebar muestra "Planificación". Probar el flujo principal de la sub-etapa.
   - Login `superintendente.mdn` (o equivalente minero): sidebar **también** muestra el item, confirmando transversalidad.
   - Login `supervisor.coyhaique@apa`: ve y puede operar dentro de su división. Intentar mover OT de otra división → 403 con mensaje claro.
   - Login `tecnico.apa` (TECHNICIAN): solo ve "Mi día" en mobile, NO ve sidebar item en desktop.
   - **Smoke mobile** (Sub-B en adelante): Chrome DevTools → emular iPhone 12 → cronometrar F1 (objetivo <30s) y F2 (<60s desktop).
   - **Smoke automation** (Sub-C): `curl` manual a `/automation/proposals/` con token válido + verificar que aparece en UI del supervisor.

4. Actualizar `TODO.md` en la raíz del repo con la entrada correspondiente:

```markdown
## Etapa PLAN — Vista de planificación operacional
Feature transversal — disponible para todos los industry_profile.

### Sub-A: Lectura, asignación manual y proposals básico ✅ <YYYY-MM-DD>
- [x] A1 Modelos PlanningProposal, Notification (+ AutomationToken/Webhook estructurales) — commit `<hash>`
- [x] A2 Endpoints lectura: calendar, availability, assignable-tasks — commit `<hash>`
- [x] A3 Endpoint schedule/ PATCH con permisos supervisor + If-Match — commit `<hash>`
- [x] A4 Endpoints proposals/ + notifications/ con routing — commit `<hash>`
- [x] A5 Frontend api/ + stores/ — commit `<hash>`
- [x] A6 Frontend desktop página + dialogs (read-only) — commit `<hash>`
- [x] A7 Frontend mobile "Mi día" read-only — commit `<hash>`
- [x] A8 i18n + sidebar + router + smoke cross-tenant — commit `<hash>`

Tests: ✅ N backend, ✅ N frontend store, ✅ smoke desktop+mobile.

### Sub-B: Interactividad, mobile actions, push ✅ <YYYY-MM-DD>
- [x] B1 bulk-reschedule + UserPushSubscription — commit `<hash>`
- [x] B2 Push delivery (pywebpush) — commit `<hash>`
- [x] B3 Drag-drop + resize desktop (vuedraggable) — commit `<hash>`
- [x] B4 BulkReassignDialog + QuickCommand Ctrl+K — commit `<hash>`
- [x] B5 Mobile bottom sheets + vista Equipo — commit `<hash>`
- [x] B6 Mobile vista Disponibles + push PWA — commit `<hash>`

Tests: ✅ smoke F1 cronometrado en <Ns>, F2 en <Ns>.

### Sub-C: Automation (AI + n8n) ✅ <YYYY-MM-DD>
- [x] C1 Endpoints /automation/* — commit `<hash>`
- [x] C2 Webhook outbound + signal handlers — commit `<hash>`
- [x] C3 ai_service.py extension — commit `<hash>`
- [x] C4 aiEngine.ts intents planning — commit `<hash>`
- [x] C5 docs/AUTOMATION-API.md + n8n example — commit `<hash>`

Tests: ✅ smoke end-to-end SCADA→n8n→proposal→aprobación.
```

5. Actualizar memoria persistente del proyecto (`feedback_sentinel_cmms_conventions.md` o equivalente) con las convenciones nuevas:
   - "El sistema usa modelo `PlanningProposal` para separar sugerencia de aplicación. Toda mutación propuesta por IA o automation pasa por aprobación humana (PLANNER+ siempre, SUPERVISOR si la propuesta es 100% intra-división)."
   - "Notificaciones in-app + push PWA via modelos `Notification` y `UserPushSubscription`. Routing inteligente: same-division → supervisor + planner; cross-division → solo planner."
   - "Endpoints `/automation/*` autenticados por `AutomationToken` (mismo patrón que `ScadaIngestionToken`). Webhook outbound configurable por tenant via `AutomationWebhook`."
   - "Drag-drop con `vuedraggable` solo en desktop. En mobile reemplazado por tap + bottom sheet."
   - "Concurrencia de PATCH /schedule/ con header `If-Match: <updated_at>` → 412 Precondition Failed si hay mismatch."

6. Reportar al usuario con el formato de §12.

---

## 12. Reporte al usuario

### 12.1 Tras cada mini-commit (breve, 1 línea)

Para no inundar de mensajes, tras cada mini-commit reportar de forma compacta:

```
✅ Mini-commit A2: endpoints lectura calendar+availability+assignable.
   Tests: 18/18 backend ✅. Commit: abc1234. Sigo con A3.
```

Si algo se rompió o tomó más tiempo del esperado, ahí sí ampliar:

```
⚠️ Mini-commit A2 con fricción: el modelo `WorkOrder.assigned_crew` es M2M, 
   no FK como asumí. Adapté la propagación crew→user en planning_services.py.
   Tests: 18/18 ✅. Commit: abc1234. Sigo con A3.
```

### 12.2 Tras cada sub-etapa (extenso)

```
✅ Etapa PLAN Sub-<X> cerrada (<N> mini-commits)

Mini-commits:
- <X>1: <descripción> · commit <hash>
- <X>2: <descripción> · commit <hash>
- ...

Archivos nuevos: <count>
Archivos modificados: <count>
Tests backend: ✅ N tests passed (<lista de apps>)
Tests frontend: ✅ N tests passed (vitest store)
Typecheck: ✅
Smoke desktop (APA + MDN + supervisor.coyhaique): ✅
Smoke mobile (iPhone 12 emulado): ✅ F1 medido en <Ns> · F2 en <Ns>
Smoke automation (Sub-C solamente): ✅ end-to-end SCADA→n8n→proposal

Aprendizajes / fricciones encontradas:
- <si las hubo, listar>

Próximos pasos sugeridos:
- Validar visualmente con login superintendente.apa / DemoLocal2026!
- Cronometrar F1/F2 con un usuario real (objetivos <30s/<60s)
- Decidir si avanzar a Sub-<X+1> o ajustar feedback antes
```

---

## 13. Notas finales y futuras

Cosas que **deliberadamente NO van en esta etapa** (extensiones futuras):

- Respeto de turnos (`Shift.start_time`/`end_time`/`days_on/off`). Hoy asume 06:00-22:00 todos los días.
- Validación dura de capacidad (no permitir 2 OTs solapadas). Hoy se permite con warning visual.
- Skills/certificaciones por técnico (un técnico de soldadura no debería recibir una OT eléctrica de alta tensión). Modelo `UserSkill` + filtro en availability.
- Distancia geográfica real entre divisions con ETA. Hoy "misma división" es señal binaria.
- Vista mensual o vista Gantt multi-persona.
- Templates de planificación recurrente que generen N OTs de un golpe.
- Integración con calendarios externos (Google Calendar, Outlook).
- Adaptaciones por industry_profile: vocabulario específico ("ronda" sanitaria vs "turno chancado"). Modelar como vocabulary overrides después.
- Aprendizaje del modelo: cuando el planner rechaza propuestas IA, capturar el patrón para mejorar el system prompt en futuras versiones.
- Notificaciones a SISS / autoridad regulatoria si una OT crítica de compliance se reasigna sin completarse en plazo.

---

## 14. Diferencias respecto al V1

Para tu memoria operacional, lo que cambió respecto al `INSTRUCCIONES-PLANIFICACION-CALENDARIO.md` original:

| Tema | V1 | V2 |
|---|---|---|
| **Separación desktop/mobile** | Implícito, una UI con conditional render | **Decisión arquitectural explícita §1.3**: dos UIs distintas (carpetas separadas) sobre mismo backend, optimizadas para situaciones opuestas (planificar vs reaccionar) |
| Tabs | 3 (Personas / Cuadrillas / Divisiones) | 2 (Personas / Cuadrillas) + filtro división persistente |
| Mobile | Solo nota lateral | Sección entera + flujo F1 cronometrado |
| Modelos nuevos | Cero | `PlanningProposal`, `Notification`, `AutomationToken`, `AutomationWebhook` |
| Endpoints | 3 (calendar, schedule, assignable) | 6 + 2 automation hooks |
| F1 "quién está libre AHORA" | Implícito en calendar | Endpoint dedicado `availability/` con scoring transparente |
| F2 "Juan enfermo, mover todo" | No contemplado | `bulk-reschedule/` con preview |
| F5 "propuesta IA/n8n" | No contemplado | Modelo + workflow + UI tarjetas |
| **Permisos SUPERVISOR** | Solo lectura, no podía mover OTs | Puede mover/reasignar/bulk **y aprobar/rechazar propuestas IA** dentro de su división (refleja el rol del glosario y el caso APA: supervisor de localidad reacciona y cierra la cadena sin esperar al planner regional cuando todo el alcance es local) |
| Notificaciones | "futuro" | Parte del MVP Sub-A |
| Push PWA | No mencionado | Sub-B obligatorio |
| Asistente IA interno | No integrado | Sub-C: system prompt extendido + parser de proposals |
| **Granularidad de commits** | 1 commit por sub-etapa (3 commits totales, cada uno enorme) | **19 mini-commits** ordenados general→particular dentro de 3 sub-etapas. Cada mini-commit cierra con su batería de tests verde antes de avanzar. Permite recuperarse de errores sin perder horas de trabajo. |
| Sub-etapas | 2 (A read-only / B drag-drop) | 3 (A read-only+proposals / B interactividad+mobile / C automation) |
| Drag-drop mobile | Implícito mismo que desktop | Reemplazado por tap + bottom sheet |
| Estimación | 12-15h | 19-25h totales en 19 mini-commits (más realista, con tests de cada paso) |