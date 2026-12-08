# PROMPT-PHASE-5-POLISH — Sentinel CMMS Refactor

> **Para Claude Code.** Phase 5 — phase final del plan activo.
> 23-30 horas en 4 bloques. Phase 1, 2, 3, 4 deben estar mergeadas.
>
> **Sesión nueva, contexto limpio.**

---

## Contexto

Phase 5 es la phase de polish: refinamientos finales antes de
entregar a pilotos. Form defaults inteligentes, drill-downs,
sync conflict UI, idempotency.

**Antes de hacer cualquier cosa:**
1. Verificar main con todas las phases anteriores mergeadas.
2. Leer `docs/REFACTORING-PLAN.md` sección 9.

Crear rama: `refactor/phase-5-polish`.

## Autonomía

Mismas reglas. Ver Phase 1.

---

## Bloques

### Bloque 5.A — useFormDefaults composable
**Esfuerzo: 8-12h**

#### Tareas

1. **Composable `frontend/src/composables/useFormDefaults.ts`:**
   ```typescript
   export function useFormDefaults<T>(
     formType: 'equipment' | 'component' | 'workorder' | 'procedure',
     context: { equipmentId?, parentId?, equipmentType?, ... }
   ): Partial<T>
   ```

2. **Lógica de inferencia por formType:**
   - **Equipment**: criticality del padre, area del padre, profile
     del tenant, last-used values del user.
   - **Component**: equipment del padre, system_category sugerido
     según context.
   - **WorkOrder**: estimated_duration desde
     ProcedureDurationStat (Phase 4 Bloque 4.E), assignee
     sugerido desde LastAssigneesMemory, priority por failure_mode
     históricos.
   - **Procedure**: especialidad del user creador, plan_type del
     plan al que se asocia.

3. **Aplicar en formularios existentes:**
   - `EquipmentForm.vue`
   - `ComponentForm.vue`
   - `WorkOrderForm.vue`
   - `ProcedureBuilderPage.vue`

4. **Indicador visual** "(sugerido)" al lado del campo cuando
   el valor viene de defaults inteligentes. Click → revertir
   a empty.

#### Tests

- E2E: crear Component bajo Equipment de mining → system_category
  pre-poblado con sugerencia razonable.
- E2E: crear OT con procedure que tiene historial → duration
  pre-poblada desde median.

#### Mini-commits

```
feat(form-defaults): 5.A.1 — useFormDefaults composable
feat(form-defaults): 5.A.2 — apply en EquipmentForm + ComponentForm
feat(form-defaults): 5.A.3 — apply en WorkOrderForm + ProcedureBuilder
feat(form-defaults): 5.A.4 — indicador visual + revertir
```

### Bloque 5.B — Drill-downs en gauges
**Esfuerzo: 4-6h**

#### Tareas

1. **Agregar `clickAction` a cada gauge** del
   SuperintendentDashboard:
   - PMP gauge → navega a `/work-orders?status=COMPLETED&type=PM&date_range=last_30d`.
   - MTBF gauge → navega a `/equipment?sort=mtbf_desc`.
   - Compliance gauge → navega a
     `/work-orders?compliance=below_target`.
   - Predictive alerts → navega a
     `/predictive/alerts?status=open`.

2. **Cursor pointer + tooltip** "Click para ver detalle".

3. **Mismo patrón en SupervisorDashboard** y dashboards de phases
   anteriores.

#### Tests

- E2E: click en cada gauge → navega a la lista correcta.

#### Mini-commits

```
feat(drill-down): 5.B.1 — clickAction en gauges del SuperintendentDashboard
feat(drill-down): 5.B.2 — drill-downs en SupervisorDashboard
feat(drill-down): 5.B.3 — drill-downs en dashboards de phase anteriores
```

### Bloque 5.C — Sync conflict resolution UI
**Esfuerzo: 8-14h**

#### Tareas

1. **Página `frontend/src/pages/mobile/SyncIssuesPage.vue`:**
   - Lista de registros con conflicto LWW (last-write-wins).
   - Cada item: tipo (WO update, OT close, etc.), timestamp local,
     timestamp server, user que generó cada lado.
   - Botón "Resolver" → abre modal con side-by-side diff:
     - Columna izquierda: versión local.
     - Columna derecha: versión servidor.
     - Highlight de campos diferentes.
     - 3 opciones: Mantener local / Mantener servidor / Resolver
       manualmente (campo por campo).

2. **Modelo `SyncConflict`:**
   ```python
   class SyncConflict(models.Model):
       user = ForeignKey(User, ...)
       entity_type = CharField(max_length=50)
       entity_id = UUIDField()
       local_data = JSONField()
       server_data = JSONField()
       detected_at = DateTimeField(auto_now_add=True)
       resolved_at = DateTimeField(null=True, blank=True)
       resolved_by = ForeignKey(User, null=True, ...)
       resolution = CharField(choices=Resolution.choices, ...)
   ```

3. **Endpoint `POST /api/v1/sync-conflicts/<id>/resolve/`** con
   body `{strategy: 'keep_local'|'keep_server'|'manual',
   manual_data?: object}`.

4. **Detection en sync engine**: cuando push offline encuentra
   server version con timestamp más nuevo → crea SyncConflict en
   lugar de auto-resolve. Notification al user.

#### Tests

- E2E: crear conflicto simulado → user ve en SyncIssuesPage →
  resuelve "keep server" → registro sincroniza con server version.
- E2E: resolver "manual" con cambios en 2 campos → server queda
  con esos campos modificados.

#### Mini-commits

```
feat(sync-conflict): 5.C.1 — modelo SyncConflict + endpoint resolve
feat(sync-conflict): 5.C.2 — detection en sync engine
feat(sync-conflict): 5.C.3 — UI SyncIssuesPage + diff modal
feat(sync-conflict): 5.C.4 — E2E tests
```

### Bloque 5.D — SCADA idempotency
**Esfuerzo: 3h**

#### Tareas

1. **Aceptar `external_id`** opcional en payload del POST a
   `/api/v1/scada/readings/`:
   ```python
   class ScadaReadingSerializer(serializers.Serializer):
       equipment_code = ...
       tag_name = ...
       value = ...
       timestamp = ...
       external_id = serializers.CharField(required=False)
   ```

2. **Idempotency check**: tabla `ScadaIngestionDedup(token,
   external_id, created_at)` con TTL 1 hora. Antes de crear el
   ScadaReading, verificar si ya existe entry para
   (token, external_id) en última hora. Si existe → 200 con
   `{deduped: true}` sin crear duplicado.

3. **Cleanup task**: Celery beat cada hora elimina entries >1h.

#### Tests

- POST 2 veces con mismo external_id en menos de 1h → segunda
  vez devuelve deduped sin duplicar reading.
- POST con mismo external_id pero distinto token → ambos creados
  (idempotency es por token).

#### Mini-commits

```
feat(scada-idempotency): 5.D.1 — modelo ScadaIngestionDedup
feat(scada-idempotency): 5.D.2 — check + cleanup task
```

---

## Cierre de Phase 5

### Tests

```bash
python manage.py test --keepdb --settings=sentinel_cmms.settings_test
cd frontend && npm run test && npm run typecheck
cd frontend && npx playwright test tests/e2e/phase-5/
```

**Nota:** usar siempre `--settings=sentinel_cmms.settings_test`
para correr tests sin Redis ni Celery (ver `docs/TESTING.md`).

### Smoke `docs/smoke/SMOKE-PHASE-5.md`

8-10 pruebas. Las críticas:

1. Crear nuevo Equipment bajo área existente → criticality
   pre-poblada por el padre.
2. Crear nueva OT con procedure que tiene historial → duración
   sugerida visible con label "(sugerido)".
3. Click en gauge PMP del SuperintendentDashboard → navega a
   /work-orders filtrada.
4. Editar OT en mobile offline + editar misma OT en desktop
   online → al sincronizar mobile, conflicto detectado → user
   resuelve en SyncIssuesPage.
5. POST 2x a /scada/readings/ con mismo external_id → segunda
   devuelve deduped sin crear duplicado.

### ADRs

- ADR-012 Sync conflict resolution policy

---

## Cierre del refactor completo

Al terminar Phase 5 + smoke + merge a main, el plan principal está
COMPLETO. El sistema queda con base sólida para entrega a pilotos.

### Acciones recomendadas post-Phase 5

1. **Tag git de versión:**
   ```bash
   git tag -a v2.0.0 -m 'Refactor completo, listo para pilotos'
   git push origin v2.0.0
   ```

2. **Documento de cierre del refactor**: pedir generación de
   `docs/REFACTOR-COMPLETION-REPORT.md` que consolide:
   - Las 5 phase reports.
   - ADRs 001-012.
   - Balance de horas reales vs estimadas.
   - Lessons learned.

3. **Validación con piloto real**: walkthrough de 2-3 horas con
   uno de los pilotos confirmados (recomendado: Minera Andina Demo).
   Recoger feedback, abrir tickets para items nuevos.

4. **Decidir bloques diferidos según pipeline comercial**:
   - SAP OData Client (si Minera Andina Demo/Aguas del Valle Demo firma).
   - Shutdown UI (si cliente lo pide).
   - SCADA bridges (si plant deployment).
   - Specialized predictive reports.
   - VIEWER role.

   Cada uno tiene su prompt en `docs/DEFERRED-PROMPTS/` para
   ejecutar cuando corresponda.

¡Buen trabajo!
