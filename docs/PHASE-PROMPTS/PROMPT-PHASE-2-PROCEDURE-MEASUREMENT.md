# PROMPT-PHASE-2-PROCEDURE-MEASUREMENT — Sentinel CMMS Refactor

> **Para Claude Code.** Este prompt arranca la Phase 2 del refactor.
> Es la phase más grande del plan: 110-130 horas distribuidas en 6
> bloques. Phase 1 debe estar mergeada a main antes de empezar esta.
>
> **Sesión nueva, contexto limpio.** No mezclar con la sesión de Phase 1.

---

## Contexto

Phase 2 es el corazón del refactor. Toca el modelo de datos profundo:
procedimientos, planes, mediciones, lubricación, taxonomía de fallas,
y agrega el Structured Task Language. Es la phase de mayor riesgo
arquitectural y la de mayor leverage.

**Antes de hacer cualquier cosa:**
1. Verificar que `main` tiene Phase 1 mergeada y verde.
2. Leer `docs/REFACTORING-PLAN.md` sección 6 (Phase 2) entera.
3. Leer `docs/phase-snapshots/PHASE-1-CIERRE.md` (estado al arranque
   de Phase 2: decisiones implementadas, modelo, multi-rol, tests,
   known issues que afectan Phase 2).

Crear rama: `refactor/phase-2-procedure-measurement` desde main.

## Autonomía y restricciones

Mismas reglas que Phase 1 (revisar `PROMPT-PHASE-1-FOUNDATIONS.md`
sección "Autonomía y restricciones"). Resumen:
- Autonomía completa para implementar bloques, hacer commits,
  push, crear ADRs, lanzar subagentes paralelos cuando aplique.
- NO mergeás a main, NO modificás plan, NO saltás tests, NO tomás
  atajos.

---

## Objetivo de Phase 2

Resolver los hallazgos estructurales del modelo:

1. **Procedimientos reusables entre planes** (M2M en lugar de FK).
2. **Snapshotting de procedimientos al emitir OT** para audit
   trail.
3. **Lubricación migrada al modelo general** (clean break, drop
   tables paralelas).
4. **Taxonomía ISO 14224** con integración a procedimientos
   correctivos.
5. **MeasurementSeries unificado** como serie temporal canónica
   (Opción B de la decisión 15).
6. **Threshold action policy unificada** sobre MeasurementPoint.
7. **Verb catalog y Structured Task Language** para creación de
   procedimientos por matriz en lugar de prosa.

## Bloques

### Bloque 2.A — Procedure ↔ Plan M2M + snapshotting
**Esfuerzo: 18-24h**

#### Tareas

1. **Migrar `MaintenanceProcedure.plan` de FK a M2M.** Crear
   tabla `PlanProcedure(plan, procedure, order, frequency_override)`
   como through model.
   - Migración aditiva: agregar M2M, mantener FK temporalmente,
     poblar el M2M con la relación FK existente.
   - Después de validar, eliminar FK.

2. **Modelo `WorkOrderProcedureSnapshot`:**
   ```python
   class WorkOrderProcedureSnapshot(models.Model):
       work_order = OneToOneField(WorkOrder, on_delete=CASCADE,
                                  related_name='snapshot')
       procedure_id = UUIDField()  # ID original del procedure
       procedure_version = IntegerField()
       snapshot_data = JSONField()  # Copia inmutable: nombre,
       # specialties, ppe, permits, steps con verb+params, etc.
       created_at = DateTimeField(auto_now_add=True)
       regenerated_at = DateTimeField(null=True, blank=True)
       regenerated_by = ForeignKey(User, null=True, ...)
       regeneration_reason = TextField(blank=True)
   ```

3. **Refactor de generación de OT** en `services.generate_work_orders_from_triggers`:
   - Al crear la OT, crear inmediatamente el snapshot copiando
     procedure + steps al JSON.
   - WorkOrder.procedure ya no apunta al procedure vivo (la
     verdad operacional sale del snapshot).

4. **Endpoint `POST /work-orders/<id>/regenerate-snapshot/`:**
   - Body: `{ reason: string (required) }`.
   - Valida: WO en estado SCHEDULED o PLANNED (no en IN_PROGRESS o
     posterior).
   - Audit log: AuditLog entry con la razón.
   - Permission: PLANNER o superior.

5. **Frontend `ProcedureBuilderPage.vue`:**
   - Mostrar arriba: "Este procedimiento se usa en N planes" con
     link a la lista de planes.
   - Botón "Duplicar procedimiento" que crea copia editable.

#### Tests críticos

- `test_procedure_used_in_two_plans`: crear procedure, asociarlo a
  2 planes, generar OTs de ambos → cada OT tiene su snapshot
  independiente.
- `test_edit_procedure_does_not_affect_existing_wos`: editar
  procedure original → OTs siguen mostrando versión congelada.
- `test_regenerate_snapshot_with_reason`: POST con razón →
  snapshot.regeneration_reason populated, AuditLog entry creado.
- `test_regenerate_snapshot_blocked_for_in_progress`: WO en
  IN_PROGRESS → 400.

#### Mini-commits

```
feat(procedure): 2.A.1 — PlanProcedure M2M + migración aditiva
feat(procedure): 2.A.2 — WorkOrderProcedureSnapshot model + service
feat(procedure): 2.A.3 — endpoint regenerate-snapshot con auditoría
feat(procedure): 2.A.4 — frontend ProcedureBuilderPage refactor
feat(procedure): 2.A.5 — eliminar FK procedure.plan (cleanup)
```

### Bloque 2.B — Lubricación clean break + reseed
**Esfuerzo: 30-40h**

#### Tareas

1. **Drop tables de `lubrication/`** (decisión 2: clean break, no
   hay datos productivos):
   - LubricationPoint, LubricationRoute, LubricationRoutePoint,
     LubricationExecution.
   - **Preservar:** LubricantCatalog, OilAnalysisSample,
     OilAnalysisThreshold (siguen como catálogos auxiliares útiles).
   - Generar migración con `RunSQL` para drop limpio.

2. **Mapear conceptos al modelo general:**
   - LubricationPoint → `Component` con
     `system_category=LUBRICATION`. Agregar SystemCategory si no
     está.
   - LubricationRoute → `MaintenancePlan` con `plan_type=LUBRICATION_ROUTE`
     (agregar al enum `MaintenancePlan.plan_type` si no existe el
     campo, crearlo).
   - LubricationExecution → `WorkOrder` con un procedimiento
     estructurado de lubricación.

3. **Preservar UI especializada:**
   - `LubricationRouteBuilderPage.vue` (drag-drop de puntos en
     ruta) sigue usando la misma UI pero ahora escribe en
     MaintenancePlan + ChecklistItems en lugar de tablas paralelas.
   - Mapa de planta con puntos coloreados por lubricante: refactor
     para leer de Components con system_category=LUBRICATION.

4. **Update de seeds:**
   - `seed_chancado_demo.py` regenera puntos de lubricación como
     Components.
   - Agregar lubricación al `seed_airport_demo.py` si aplica
     (chillers, generadores tienen lubricación).

5. **Verificación de KPIs:**
   - PMP ahora incluye OTs de lubricación.
   - MTBF se calcula correctamente sobre todas las OTs incluidas
     lubricación.
   - Calendario de planning muestra OTs de lubricación.

#### Tests

- `test_lubrication_point_is_component`: punto creado aparece en
  jerarquía de Equipment.
- `test_lubrication_route_generates_workorders`: trigger del plan
  → genera WO en calendario unificado.
- `test_pmp_includes_lubrication`: KPI PMP cuenta OTs de
  lubricación.
- `test_seed_regenerates_correctly`: re-correr seed → datos
  consistentes.

#### Mini-commits

```
feat(lubrication): 2.B.1 — drop tables paralelas
feat(lubrication): 2.B.2 — system_category=LUBRICATION + plan_type
feat(lubrication): 2.B.3 — refactor route builder al modelo general
feat(lubrication): 2.B.4 — seeds regenerados
feat(lubrication): 2.B.5 — KPIs incluyen lubricación
```

### Bloque 2.C — ISO 14224 FailureMode + integración procedimientos
**Esfuerzo: 24-34h**

#### Tareas

1. **Migrar a jerarquía ISO 14224.** Reemplazar los 3 catálogos
   planos (FailureCode, CauseCode, RemedyCode) por:
   - `FailureMechanism` — proceso físico-químico subyacente
     (desgaste adhesivo, fatiga térmica, corrosión galvánica,
     cavitación).
   - `FailureMode` — manifestación observable, FK a Mechanism
     (vibración alta, fuga de aceite, sobrecalentamiento).
   - `FailureCause` — origen operacional, FK a Mode (sobre-
     velocidad, contaminación, error humano, vida útil).
   - Migración de datos: convertir los códigos planos existentes
     a la jerarquía. Cuando ambiguo, preguntar al owner via ADR.

2. **Tabla intermedia `ComponentFailureMode`:**
   ```python
   class ComponentFailureMode(models.Model):
       component = ForeignKey(Component, on_delete=CASCADE)
       failure_mode = ForeignKey(FailureMode, on_delete=CASCADE)
       frequency_count = IntegerField(default=0)
       last_occurred_at = DateTimeField(null=True, blank=True)

       class Meta:
           unique_together = ('component', 'failure_mode')
   ```
   Signal post_save de WorkOrder con failure_mode set →
   incrementar counter.

3. **Tabla intermedia `FailureModeProcedure`:**
   ```python
   class FailureModeProcedure(models.Model):
       failure_mode = ForeignKey(FailureMode, on_delete=CASCADE)
       procedure = ForeignKey(MaintenanceProcedure, on_delete=CASCADE)
       recommendation_score = IntegerField(default=50)  # 0-100
       notes = TextField(blank=True)
   ```

4. **UI: cuando un técnico reporta una falla en una OT, sistema
   sugiere los procedimientos correctivos asociados al
   FailureMode.** En `WorkOrderFormPage.vue` modo correctivo:
   - Selecciona FailureMode → backend devuelve top-3 procedimientos
     por recommendation_score.
   - Sugiere el procedimiento como pre-población del campo, planner
     puede aceptar o cambiar.

5. **Seed de catálogos ISO 14224 por industry_profile:**
   - Mining: ~150-200 entradas (con base en ISO 14224 Annex B para
     equipos rotativos).
   - Water utility: ~120 entradas.
   - Facility: ~100 entradas (HVAC, ascensores, sistemas
     eléctricos).

6. **Refactor de reportes Pareto** para usar la nueva jerarquía:
   - Pareto por mechanism (mantenimiento estratégico).
   - Pareto por mode (analítica operacional).
   - Pareto por cause (mejora continua).

#### Tests

- `test_close_wo_increments_component_failure_counter`: cerrar OT
  con failure_mode X → counter de ComponentFailureMode incrementa.
- `test_corrective_wo_suggests_procedure`: crear OT correctiva con
  failure_mode → API devuelve top-3 procedures.
- `test_pareto_by_mode_groups_correctly`: reporte Pareto agrupa por
  mode (no por mechanism ni cause).

#### Mini-commits

```
feat(iso14224): 2.C.1 — modelos FailureMechanism/Mode/Cause
feat(iso14224): 2.C.2 — migración de catálogos planos a jerarquía
feat(iso14224): 2.C.3 — ComponentFailureMode + signal counter
feat(iso14224): 2.C.4 — FailureModeProcedure + sugerencia API
feat(iso14224): 2.C.5 — UI sugerencia procedure en OT correctiva
feat(iso14224): 2.C.6 — refactor reportes Pareto
feat(iso14224): 2.C.7 — seed catálogos por industry_profile
```

### Bloque 2.D — MeasurementSeries unificado (Opción B)
**Esfuerzo: 35-50h**

**El bloque de mayor leverage del refactor.** Decisión 15 es Opción B:
crear tabla canónica nueva.

#### Tareas

1. **Crear modelo `MeasurementSeries`:**
   ```python
   class MeasurementSeries(models.Model):
       company = ForeignKey(Company, on_delete=CASCADE)
       equipment = ForeignKey(Equipment, on_delete=CASCADE)
       measurement_point = ForeignKey(MeasurementPoint,
                                      on_delete=PROTECT)
       value = DecimalField(max_digits=15, decimal_places=4)
       timestamp = DateTimeField(db_index=True)
       source = CharField(choices=Source.choices, max_length=20)
       source_id = CharField(max_length=255, blank=True)
       recorded_by = ForeignKey(User, null=True,
                                on_delete=SET_NULL)
       severity = CharField(choices=Severity.choices,
                            max_length=20, default='NORMAL')
       evaluated_at = DateTimeField(null=True, blank=True)
       work_order = ForeignKey(WorkOrder, null=True,
                               on_delete=SET_NULL,
                               related_name='measurements')

       class Meta:
           indexes = [
               Index(fields=['equipment', 'measurement_point',
                             '-timestamp']),
               Index(fields=['company', '-timestamp']),
               Index(fields=['source', '-timestamp']),
           ]
   ```
   Source enum: `PREDICTIVE_MANUAL`, `SCADA`, `OT_CHECKLIST`,
   `LAB_EXTERNAL`, `MANUAL_ENTRY`.

2. **Refactor de `services.evaluate_reading`:** ahora opera sobre
   MeasurementSeries. Renombrar a `services.evaluate_measurement(series_entry)`.

3. **Migrar services existentes:**
   - `PredictiveReadingViewSet.create` → escribe en
     MeasurementSeries con source=PREDICTIVE_MANUAL. Mantener
     PredictiveReading temporalmente como tabla espejo (deprecar
     en Phase 5).
   - `evaluate_scada_reading` → escribe en MeasurementSeries con
     source=SCADA.
   - `ChecklistResponse.save` con value_numeric set y template con
     measurement_point → escribe en MeasurementSeries con
     source=OT_CHECKLIST.

4. **Agregar FKs:**
   - `ChecklistTemplate.measurement_point` (nullable, FK a
     MeasurementPoint).
   - `ScadaTag.measurement_point` (nullable, FK a MeasurementPoint).
   - Cuando estos FKs están poblados, las lecturas se canalizan
     a MeasurementSeries.

5. **Refactor de reportes** para consumir MeasurementSeries en
   lugar de PredictiveReading:
   - `predictive_trends_view` → query a MeasurementSeries
     filtrando por equipment + measurement_point.
   - Dashboard predictivo → counts y gauges sobre
     MeasurementSeries.
   - Heatmap de salud de equipo → mismo refactor.

6. **Decidir consolidación de tablas legacy.** En el cierre del
   bloque, generar ADR-003 con la decisión final del owner sobre:
   - Eliminar PredictiveReading y ScadaReading (más limpio).
   - Mantenerlas como tablas de origen (más conservador,
     histórico preservado).
   - Recomendación: mantenerlas durante Phase 2-4 como tablas
     espejo, eliminar en Phase 5.

#### Tests críticos

- `test_three_sources_appear_in_same_series`: lectura desde
  predictive + SCADA + checklist para mismo MeasurementPoint →
  todas aparecen en mismo gráfico de tendencia.
- `test_predictive_trends_view_uses_measurement_series`: endpoint
  refactorizado consume MeasurementSeries.
- `test_scada_tag_with_measurement_point_writes_to_series`:
  cuando ScadaTag.measurement_point está set, ScadaReading
  triggers escriben también en MeasurementSeries.
- `test_checklist_template_with_measurement_point_writes_to_series`:
  análogo para checklist.

#### Mini-commits

```
feat(measurement): 2.D.1 — modelo MeasurementSeries + indexes
feat(measurement): 2.D.2 — evaluate_measurement service unificado
feat(measurement): 2.D.3 — FK ChecklistTemplate.measurement_point
feat(measurement): 2.D.4 — FK ScadaTag.measurement_point
feat(measurement): 2.D.5 — services escriben a MeasurementSeries
feat(measurement): 2.D.6 — refactor predictive_trends_view
feat(measurement): 2.D.7 — refactor dashboards y heatmap
```

### Bloque 2.E — Threshold action policy unificada
**Esfuerzo: 14-18h**

#### Tareas

1. **Refactor de `MeasurementPoint`** agregando campos:
   ```python
   action_normal = CharField(choices=ActionPolicy.choices,
                              default='NONE', max_length=30)
   action_warning = CharField(...,
                               default='NOTIFY')
   action_alert = CharField(...,
                             default='NOTIFY')
   action_critical = CharField(...,
                                default='GENERATE_CORRECTIVE_WO')
   consecutive_crossings_required = IntegerField(default=3)
   ```
   Choices: NONE, NOTIFY, GENERATE_PREVENTIVE_WO,
   GENERATE_CORRECTIVE_WO, ESCALATE.

2. **Eliminar lógica especial de SCADA.** ScadaTag apunta a
   MeasurementPoint y hereda toda la config. Eliminar
   ScadaAlarmConfig (la config de threshold y acción sale del MP).

3. **Implementar hysteresis** con consecutive_crossings_required:
   - State machine que mantiene contador de crossings consecutivos
     por (measurement_point, severity_target).
   - Solo promueve la condición cuando alcanza N consecutivos.
   - Reset del contador cuando el valor vuelve a banda anterior.

4. **Mergear evaluators:** `services.evaluate_reading` y
   `services.evaluate_scada_reading` se mergean en una sola
   `services.evaluate_measurement(series_entry)`.

5. **Invertir ALERT vs WARNING** (decisión 11):
   - Search-and-replace en código + migración de datos para
     intercambiar valores en filas existentes.
   - Tests existentes: actualizar afirmaciones.
   - i18n: actualizar etiquetas.

#### Tests

- `test_three_consecutive_warnings_promote_to_warning`: 3 lecturas
  consecutivas WARNING → status promueve.
- `test_two_warnings_one_normal_does_not_promote`: 2 WARNING + 1
  NORMAL + 1 WARNING → no promueve (no consecutivo).
- `test_action_critical_escalate_sends_email_and_push`: cruce a
  CRITICAL con action_critical=ESCALATE → side effects.
- `test_warning_action_generate_preventive_wo`: cruce a WARNING
  con action_warning=GENERATE_PREVENTIVE_WO → OT creada con
  priority=MEDIUM.

#### Mini-commits

```
feat(threshold): 2.E.1 — campos action_* en MeasurementPoint
feat(threshold): 2.E.2 — eliminar ScadaAlarmConfig
feat(threshold): 2.E.3 — implementar hysteresis con N consecutivos
feat(threshold): 2.E.4 — mergear evaluators en evaluate_measurement
feat(threshold): 2.E.5 — invertir ALERT vs WARNING (decisión 11)
```

### Bloque 2.F — Verb catalog + Structured Task Language
**Esfuerzo: 18-25h**

#### Tareas

1. **Modelo `ProcedureVerb`:**
   ```python
   class ProcedureVerb(models.Model):
       company = ForeignKey(Company, null=True,
                            on_delete=CASCADE)
       # null = global (starter set), no null = custom per-tenant
       code = CharField(max_length=50)
       name_es = CharField(max_length=100)
       name_en = CharField(max_length=100)
       name_pt = CharField(max_length=100)
       category = CharField(choices=Category.choices,
                            max_length=30)
       parameter_schema = JSONField()
       icon = CharField(max_length=50, blank=True)
       description = TextField(blank=True)
       industry_profiles = JSONField(default=list)
       # ['MINING_CRUSHING', 'WATER_UTILITY', ...] o ['ALL']
   ```

2. **Starter set de verbos.** Migración de datos crea verbos
   globales (company=null) por industry_profile:
   - **Universales (ALL):** MEASURE, INSPECT, CLEAN, REPLACE,
     TIGHTEN, ADJUST, TEST.
   - **Mining:** LUBRICATE, ALIGN, BALANCE, BLOCK, UNBLOCK.
   - **Water:** CALIBRATE, FLUSH, CHLORINATE, SAMPLE, BACKWASH.
   - **Facility:** ENERGIZE, DEENERGIZE, INSPECT_VISUAL,
     INSPECT_THERMAL, FILTER_CHANGE.

3. **Parameter schemas por verb:**
   - MEASURE: `{magnitude: enum[temperature, pressure, vibration,
     flow, current, voltage], unit: string, expected_min: number,
     expected_max: number}`.
   - TIGHTEN: `{torque_nm: number, sequence: enum[cross, linear,
     star]}`.
   - LUBRICATE: `{lubricant_type: fk(LubricantCatalog), quantity:
     number, unit: enum[g, ml, l], method: enum[manual, gun,
     centralized]}`.
   - REPLACE: `{component_name: string, part_number: string,
     quantity: number}`.
   - CALIBRATE: `{instrument_type: enum, calibration_standard:
     string, target_accuracy: number}`.

4. **Refactor `ChecklistTemplate`:**
   - Agregar `verb` (FK a ProcedureVerb, nullable, opcional).
   - Agregar `parameters` JSONField (validado contra
     verb.parameter_schema).
   - Agregar `executor_role` (FK a Specialty).
   - Mantener `description` para back-compat (procedimientos
     legacy con texto libre siguen funcionando).

5. **UI ProcedureBuilderPage refactor:**
   - Modo nuevo: matriz de pasos donde cada paso tiene fila con
     selector de verb + inputs dinámicos según parameter_schema.
   - Modo legacy: campo de texto libre (preservado para
     procedimientos viejos).
   - Toggle entre modos.

6. **Wizard de creación.** Tres pasos:
   - Paso 1: especialidad principal del procedimiento + tiempo
     estimado.
   - Paso 2: equipo / componente target (opcional).
   - Paso 3: agregar pasos uno por uno desde matriz.

7. **Cálculo automático de duración** del template:
   ```python
   @property
   def estimated_duration_minutes(self):
       return sum(step.time_estimate_minutes for step in self.steps.all()) * (1 + self.tolerance_factor)
   ```
   tolerance_factor configurable, default 0.15 (15%).

#### Tests

- `test_create_procedure_with_verbs`: crear procedure con 5 pasos
  con verbos distintos → duración total calculada.
- `test_legacy_procedure_still_works`: procedure con description
  text (sin verb) sigue funcionando.
- `test_verb_parameter_schema_validation`: parameters JSON con
  shape inválido → rechaza.
- `test_starter_set_seeded_per_profile`: verbs disponibles dependen
  del profile del tenant.

#### Mini-commits

```
feat(verb): 2.F.1 — modelo ProcedureVerb + parameter_schema
feat(verb): 2.F.2 — starter set per industry_profile
feat(verb): 2.F.3 — ChecklistTemplate verb + parameters + executor_role
feat(verb): 2.F.4 — UI ProcedureBuilderPage matriz de verbos
feat(verb): 2.F.5 — wizard de creación de procedimiento
feat(verb): 2.F.6 — cálculo automático de duración
```

---

## Cierre de Phase 2

### Tests obligatorios

```bash
python manage.py test --keepdb --settings=sentinel_cmms.settings_test
cd frontend && npm run test && npm run typecheck
cd frontend && npx playwright test tests/e2e/phase-2/
```

**Nota:** usar siempre `--settings=sentinel_cmms.settings_test`
para correr tests sin Redis ni Celery levantados (convención del
proyecto, ver `docs/TESTING.md`).

### Smoke `docs/smoke/SMOKE-PHASE-2.md`

12-15 pruebas. Las críticas:

1. Crear procedure y asociarlo a 2 planes → editar procedure → OTs
   en curso de ambos planes mantienen versión congelada.
2. Lubricación: crear plan de ruta → trigger genera OT en
   calendario unificado → KPI PMP incluye.
3. Cerrar OT con failure_mode X → ComponentFailureMode contador
   incrementa, próxima OT correctiva del mismo componente sugiere
   procedimiento.
4. Medición SCADA + medición predictiva manual + step de checklist
   en OT, todas para misma temperatura → aparecen en mismo gráfico
   de tendencia.
5. MeasurementPoint con action_warning=GENERATE_PREVENTIVE_WO →
   cruce de WARNING crea OT preventiva con prioridad MEDIUM.
6. Hysteresis: 2 lecturas WARNING + 1 NORMAL → no dispara acción.
7. Crear procedimiento con wizard de verbs → duración calculada.
8. ALERT vs WARNING orden invertido visible en UI.

### ADRs

- ADR-003 MeasurementSeries como serie temporal canónica
- ADR-004 Threshold action policy unificada
- ADR-005 Lubricación como variante UX del modelo general
- ADR-006 ISO 14224 jerarquía Mechanism→Mode→Cause
- ADR-007 Procedure snapshotting on WO creation

### Reporte al owner

Mismo formato que Phase 1, ajustando bloques. Indicar próximos
pasos: validar smoke, mergear, abrir Phase 3.

---

## Recordatorios

- Bloque 2.D (MeasurementSeries) es el de mayor leverage. Si tenés
  duda en otros bloques, priorizá calidad de 2.D.
- Bloque 2.B (lubricación clean break) es destructivo. Doble check
  antes de drop.
- ALERT vs WARNING (decisión 11): la inversión afecta tests, i18n,
  documentación. Buscar todas las ocurrencias.
