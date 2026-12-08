# PROMPT-DEFERRED-Shutdown-UI — Sentinel CMMS

> **Para Claude Code.** Bloque DIFERIDO. NO ejecutar como parte
> del plan principal.
>
> **Disparador comercial:** Cliente firma contrato con shutdown
> management como entregable explícito (típicamente cliente minero
> o petroquímico con paradas de planta programadas).
>
> **Esfuerzo estimado:** 80-120 horas.
>
> **Pre-requisito:** Plan principal completo. Acceso a un cliente
> real con planificación de shutdown documentada.

---

## Contexto

En el plan principal, Shutdown UI quedó marcado con label "beta"
(decisión 5). Existe la infraestructura básica de modelos pero
la UI completa, el critical path, los gates entre fases, y la
visibilidad ejecutiva no están implementados.

Una shutdown (parada de planta) es un evento de mantenimiento
mayor que ocurre cada 6-24 meses, dura varios días, involucra
contratistas externos, y requiere coordinación de cientos de OTs
en secuencia. Es un dominio operacional complejo que merece su
propio módulo.

**Antes de hacer cualquier cosa:**
1. Revisar modelos existentes en `shutdowns/`.
2. Leer `docs/REFACTORING-PLAN.md` §10 (este bloque diferido — por
   qué quedó fuera del plan activo y cuál es el disparador).
3. Validar con cliente real qué funcionalidades son críticas.

Crear rama: `refactor/deferred-shutdown-ui`.

## Bloques

### Bloque SHUT.1 — Modelo refinado de shutdown
**Esfuerzo: 18-25h**

#### Tareas

1. **Refinar `Shutdown` model:**
   ```python
   class Shutdown(models.Model):
       company = ForeignKey(...)
       name = CharField(max_length=200)
       description = TextField()
       planned_start = DateTimeField()
       planned_end = DateTimeField()
       actual_start = DateTimeField(null=True)
       actual_end = DateTimeField(null=True)
       status = CharField(choices=Status.choices)
       coordinator = ForeignKey(User, ...)
       criticality = CharField(choices=Criticality.choices)
       budget_amount = DecimalField(...)
       actual_cost = DecimalField(null=True)
   ```

2. **Modelo `ShutdownPhase`:**
   - phase_number (1, 2, 3, ...).
   - name (Pre-shutdown / Shutdown / Startup / Post-shutdown).
   - planned_start / planned_end.
   - exit_criteria (JSON con condiciones para avanzar a fase
     siguiente).
   - status.

3. **Modelo `ShutdownTask`:**
   - shutdown, phase.
   - work_order FK (link al WO real cuando se materializa).
   - planned_duration_hours.
   - dependencies M2M a sí misma (precedencias).
   - assigned_to (User o ContractorTeam).
   - status.

4. **Modelo `ShutdownContractorTeam`** y `ContractorMember`.

#### Tests

- Models, constraints, audit.

### Bloque SHUT.2 — Critical Path computation
**Esfuerzo: 18-25h**

#### Tareas

1. **Algoritmo CPM (Critical Path Method)**:
   - Forward pass para early start/finish.
   - Backward pass para late start/finish.
   - Identificación de tareas críticas (slack=0).
   - Recompute en cada cambio de duración o dependencia.

2. **Endpoint `GET /api/v1/shutdowns/<id>/critical-path/`**
   devuelve:
   - Lista ordenada de tareas críticas.
   - Total duration.
   - Bottlenecks identificados.

3. **Visualización Gantt** en frontend con tareas críticas
   resaltadas.

### Bloque SHUT.3 — Phase gates con exit criteria
**Esfuerzo: 12-18h**

#### Tareas

1. **Exit criteria evaluables**: cada ShutdownPhase tiene un JSON
   con criterios. Ejemplos:
   - "Todas las ShutdownTasks de esta fase en estado COMPLETED".
   - "Todas las inspections firmadas".
   - "Sign-off por roles A, B, C".

2. **UI de transición de fase**: botón "Avanzar a fase N+1" sólo
   habilitado cuando exit_criteria pasan.

3. **Logging exhaustivo**: cada intento de avanzar (exitoso o no)
   queda en audit.

### Bloque SHUT.4 — Dashboard y visibilidad ejecutiva
**Esfuerzo: 18-25h**

#### Tareas

1. **`ShutdownDashboard.vue`**: vista consolidada por shutdown.
   - Progreso por fase (% completado).
   - Schedule vs actual (gantt comparativo).
   - Cost burn-down vs budget.
   - Critical path tasks status.
   - Issues / blockers actuales.

2. **`ExecutiveShutdownView.vue`**: vista más alta para
   superintendente / gerencia.
   - Multiple shutdowns en pipeline.
   - Health summary por shutdown (verde/amarillo/rojo).
   - Drill-down a dashboard específico.

3. **Reportes**:
   - Daily report (export PDF).
   - Lessons learned al cierre (template guiado).

### Bloque SHUT.5 — Movilidad y campo
**Esfuerzo: 10-18h**

#### Tareas

1. **Mobile shutdown view** para coordinador en planta.

2. **Bulk reassign de ShutdownTasks** desde mobile.

3. **Field-mode-friendly** para que coordinador pueda usar en
   planta con guantes.

### Bloque SHUT.6 — Integración con contratistas
**Esfuerzo: 8-15h**

#### Tareas

1. **`ContractorTeam` y `ContractorMember`** modelos completos.

2. **Login limitado para contratistas**: ven solo sus tareas
   asignadas.

3. **Tracking de credenciales y certificaciones** vencidas o
   próximas a vencer.

---

## Cierre

### Tests + Smoke + ADRs

ADRs:
- ADR-015 Shutdown architecture
- ADR-016 Critical Path computation strategy
- ADR-017 Phase gates and exit criteria

Smoke con cliente real ~12-15 pruebas.

Mini-commits ~30-40 distribuidos en 6 bloques.
