# Sentinel CMMS — Plan de Refactorización 2026

> **Documento maestro técnico.** Este archivo es la fuente de verdad
> operacional del refactor. Vive en el repo en `docs/REFACTORING-PLAN.md`
> y se actualiza al cerrar cada phase.
>
> **Audiencia:** Sergio Ortiz Ojeda (owner) + Claude Code (ejecutor).
>
> **Estado:** Plan aprobado. Inicio de Phase 1 pendiente.

---

## Tabla de contenidos

1. [Contexto y objetivos](#1-contexto-y-objetivos)
2. [Decisiones cerradas](#2-decisiones-cerradas)
3. [Estrategia de testing](#3-estrategia-de-testing)
4. [Convenciones del refactor](#4-convenciones-del-refactor)
5. [Phase 1 — Foundations](#5-phase-1--foundations)
6. [Phase 2 — Procedure & Measurement core](#6-phase-2--procedure--measurement-core)
7. [Phase 3 — Role landings & Mobile](#7-phase-3--role-landings--mobile)
8. [Phase 4 — Memory & Notifications](#8-phase-4--memory--notifications)
9. [Phase 5 — Polish](#9-phase-5--polish)
10. [Bloques diferidos](#10-bloques-diferidos)
11. [Resumen presupuestario](#11-resumen-presupuestario)

---

## 1. Contexto y objetivos

Sentinel CMMS es un sistema de gestión de mantenimiento (Computerized
Maintenance Management System) industrial multi-tenant. El sistema lleva
~6 meses de desarrollo y pasó de MVP a beta. Tres pilotos confirmados:

- **Minera Andina Demo** (División Norte) — chancado minero.
- **Aguas del Valle Demo** (APA) — sanitaria multi-localidad en Aysén.
- **Aeropuerto Demo Sur** — facility management de edificio.

Adicional: **Aguas del Valle Demo** (sanitaria región del Biobío) como prospecto serio
con SAP excluyente.

### 1.1 Por qué se refactoriza

Dos auditorías técnicas (mayo 2026) identificaron cinco áreas con
necesidad de refactor profundo y aproximadamente diez de refactor
selectivo. Resumen:

- Procedimientos no son reusables entre planes (FK en lugar de M2M).
- Lubricación es universo paralelo al modelo general.
- PLANNER y SUPERVISOR no tienen pantallas dedicadas (caen al dashboard
  de supervisor por default).
- Sin push notifications.
- Tres universos paralelos de mediciones (predictivo manual, SCADA,
  ChecklistResponse) sin FK entre sí.
- SAP connector es shell sobre datos mock.
- SCADA solo soporta REST de los 9 protocolos del enum.

### 1.2 Filosofía del refactor

Tres principios que se aplican durante todo el plan:

1. **No quedar parchado.** Cada cambio se diseña como si fuera la
   primera versión, no como capa de remiendo. Si una decisión requiere
   refactorizar 50 archivos, se refactorizan 50.
2. **Tests primero.** Cada cambio nuevo viene con sus tests (unit,
   integration, o E2E según corresponda). Sin tests no se mergea.
3. **Visible y deployable al cerrar cada phase.** Cada phase deja el
   sistema funcional, deployable, y con smoke tests verdes.

### 1.3 Presupuesto total

~340-380 horas distribuidas en 5 phases activas más bloques diferidos
condicionales a contratos firmados. Detalle en sección 11.

---

## 2. Decisiones cerradas

17 decisiones tomadas durante el proceso de consultoría. Las que
afectan el modelo de datos están marcadas (M); las que afectan UX
están marcadas (UX); las comerciales (C).

### Decisiones del modelo y arquitectura

| # | Decisión | Resolución |
|---|---|---|
| 1 (M) | Forma del modelo multi-rol | Through model `UserRoleMembership` con vigencia opcional, paralelo al `UserDivisionMembership` |
| 2 (M) | Lubricación: clean break o migración | **Clean break** — drop tables + reseed |
| 3 (M) | Procedure snapshotting | **Al crear OT** con override explícito (motivo registrado) |
| 4 (M) | VIEWER role | **Eliminar del enum** |
| 5 (UX) | Shutdown UI | Diferir con cartel "beta", retomar al final |
| 6 (M) | Specialty per-company | **Hacerlo ahora** junto con facility_management profile |
| 7 (M) | FailureMode taxonomy | **Migrar a ISO 14224** con integración a procedimientos correctivos |
| 8 (UX) | Verb catalog | **Starter set por industry profile** + extensión per-company |
| 9 (UX) | Push opt-in flow | **Automático en primer login** (tablets preconfiguradas) |
| 10 (C) | Phase budget | **250h base** con todo programado, bloques opcionales hasta 380h |

### Decisiones técnicas (predictivo, SAP, SCADA)

| # | Decisión | Resolución |
|---|---|---|
| 11 (M) | ALERT vs WARNING orden | **Invertir** a convención industria (NORMAL < WARNING < ALERT < CRITICAL) |
| 12 (M) | WARNING crossing → preventive WO | **Configurable per MeasurementPoint** (NONE / NOTIFY / GENERATE_PREVENTIVE_WO) |
| 13 (M) | Hysteresis policy | **N cruces consecutivos**, default N=3, configurable |
| 14 (M) | SCADA CRITICAL → corrective WO | **Simetrizar con predictive** + extender configurabilidad a SCADA WARNING |
| 15 (M) | Measurement unification scope | **Opción B — `MeasurementSeries` unificado** como tabla canónica |
| 16 (UX/C) | SCADA bridge ownership | **Estrategia mixta**: solo REST funcional + formularios PDF descargables por protocolo + bridges como entregable contractual |
| 17 (C) | SAP investment trigger | **Salida intermedia**: 20-30h ahora (cierra gaps de UI + auditoría) + cliente OData cuando firma cliente, con formularios por entidad SAP |

### Decisión adicional sobre coherencia (de la nota 3)

Modelo unificado de **thresholds → acciones** sobre `MeasurementPoint`:
una sola tabla de configuración por punto físico, una sola función de
evaluación, sin distinguir source. Esto se aplica de forma transversal
en Phase 2.

---

## 3. Estrategia de testing

### 3.1 Pirámide de tests

| Capa | Tipo | Herramienta | Cobertura objetivo |
|---|---|---|---|
| Modelo | Unit | Django TestCase | >90% |
| API | Integration | Django APITestCase | >85% |
| Frontend lógica | Unit | Vitest | >80% |
| Frontend componentes | Component | Vitest + Testing Library | >70% en core |
| Flujos completos | E2E | **Playwright** | 12-15 flujos críticos por phase |
| Smoke deployment | E2E | Playwright headless en CI | 4-5 happy paths |

### 3.2 Tests E2E con Playwright — consideraciones Quasar

Quasar usa Vue 3 con runtime de SSR/hydration que ocasionalmente
genera race conditions con Playwright. Mitigaciones obligatorias:

- **Esperar `networkidle` antes de afirmaciones** en lugar de
  `domcontentloaded`.
- **Usar `page.locator(...).waitFor({ state: 'visible' })`** antes de
  cada interacción crítica con componentes Quasar (q-dialog, q-menu,
  q-select).
- **Evitar selectores por clase `.q-...`** — usar `data-testid`
  custom agregados al markup. Toda nueva UI debe llevar `data-testid`
  explícito en elementos que el test va a tocar.
- **Test de "componente Quasar listo"** como helper compartido en
  `tests/e2e/helpers/quasar.ts` con waits específicos para los
  componentes problemáticos (q-table render, q-dialog transition,
  q-select dropdown).

### 3.3 Reglas de testing por tipo de cambio

| Tipo de cambio | Tests obligatorios |
|---|---|
| Modelo nuevo | (a) tests del modelo (CRUD, validations, constraints, audit) (b) test de migración aditiva reversible |
| Endpoint nuevo | 5 escenarios mínimos: Happy / Permiso / Aislamiento → 404 / Validación / Audit |
| Cambio en serializer existente | (a) Test de back-compat (b) Test del shape nuevo |
| Cambio en permission existente | Tests de los 6 roles × endpoint, con matriz explícita |
| Componente Vue nuevo | (a) Render con props default (b) Eventos emitidos (c) States de loading/error |
| Refactor de página existente | (a) Snapshot test (b) Re-correr E2E que la usa |
| Eliminación de código | (a) Verificar que ningún test depende del código eliminado (b) Verificar que ningún E2E depende del comportamiento |

### 3.4 Smoke tests al cierre de phase

Cada phase termina con:

- Documento `docs/smoke/SMOKE-PHASE-N.md` con 8-15 pruebas manuales.
- Suite Playwright `tests/e2e/phase-N/` con los mismos flujos
  automatizados.
- CI configurado para correr la suite Playwright en headless mode al
  cerrar la rama de la phase. Verde obligatorio para mergear a main.

### 3.5 Convención de cierre por mini-commit

Antes de cada `git commit`:

```bash
# Backend (si tocó backend) — usa settings_test, sin Redis ni Celery
python manage.py test maintenance accounts core notifications --keepdb --settings=sentinel_cmms.settings_test

# Frontend (si tocó frontend)
cd frontend && npm run test && npm run typecheck

# E2E si tocó UX (al menos los flujos críticos de la phase)
cd frontend && npx playwright test tests/e2e/phase-N/
```

**Convención de testing del proyecto:** los tests Django usan
`--settings=sentinel_cmms.settings_test` que sobreescribe
`CACHES` con `LocMemCache` y configura
`CELERY_TASK_ALWAYS_EAGER=True`. Esto permite correr la suite
completa sin Redis ni Celery levantados, requisito para CI y
para máquinas nuevas. Ver `docs/TESTING.md` para detalles.

NO commit con tests rojos. Sin excepciones.

---

## 4. Convenciones del refactor

### 4.1 Estructura git

Una rama por phase, mergea a main al cerrar:

```
main (siempre estable, deployable)
  ├── refactor/phase-1-foundations    → merge al cerrar
  ├── refactor/phase-2-procedure      → merge al cerrar
  ├── refactor/phase-3-roles-mobile   → merge al cerrar
  ├── refactor/phase-4-memory-notif   → merge al cerrar
  └── refactor/phase-5-polish         → merge al cerrar
```

Después de cerrar cada phase, `main` recibe la rama y se deploya a
staging para validación con pilotos.

### 4.2 Commits

- **Mensaje**: `feat(scope): X.Y — descripción corta` donde X es
  número de phase, Y es número de mini-commit dentro de la phase.
- **Co-Authored-By**: `Co-Authored-By: Claude Opus 4.7 (1M context)
  <noreply@anthropic.com>` al final del cuerpo del mensaje.
- **Granularidad**: cada mini-commit es atómico, deja la rama
  compilable y con tests verdes. No hay commits "intermedios rotos".

### 4.3 ADRs (Architecture Decision Records)

Cada decisión irreversible se documenta en `docs/adr/NNN-titulo.md`
con formato:

```markdown
# ADR-NNN: Título corto
**Status:** Aceptado | Propuesto | Reemplazado por ADR-MMM
**Date:** 2026-MM-DD
**Phase:** N
**Decision-makers:** Sergio Ortiz Ojeda, Claude

## Context
Cuál era el problema y por qué se necesitaba decidir.

## Decision
Qué se decidió, en una frase.

## Alternatives considered
A, B, C — por qué se descartaron.

## Consequences
Positivas, negativas, neutrales.
```

ADRs obligatorios al inicio del refactor (Phase 1):
- ADR-001 Multi-rol shape
- ADR-002 Procedure snapshotting on WO creation
- ADR-003 MeasurementSeries como serie temporal canónica
- ADR-004 Threshold action policy unificada
- ADR-005 Lubricación como variante UX del modelo general

### 4.4 Documentación viva

Cuatro archivos que se mantienen durante todo el refactor:

- `docs/REFACTORING-PLAN.md` — este documento.
- `docs/ARCHITECTURE.md` — diagrama del estado actual del sistema.
- `docs/DECISIONS.md` — índice de los ADRs.
- `docs/TESTING.md` — convenciones de testing del proyecto.

Y por phase:

- `docs/smoke/SMOKE-PHASE-N.md` — pruebas de smoke manual.
- `docs/phase-reports/PHASE-N-REPORT.md` — reporte de cierre con
  hallazgos, fricciones encontradas, decisiones de implementación.

### 4.5 Subagentes paralelos

Code puede usar subagentes en paralelo para acelerar trabajo cuando:
- Lectura masiva de archivos (auditoría intra-phase).
- Generación de tests independientes entre apps.
- Escritura de documentación (smoke docs, ADRs).
- Migración de strings i18n a los 3 locales.

NO usar subagentes paralelos para:
- Modificaciones al mismo modelo.
- Refactors con orden semántico (modelos antes que serializers antes
  que views).
- Cambios en migraciones (deben ser secuenciales).

### 4.6 Autonomía de Code

Code tiene autonomía para:
- Decidir cómo implementar dentro del scope de cada mini-commit.
- Ejecutar Python, npm, comandos shell sin pedir permiso.
- Crear branches, hacer commits, pushear.
- Lanzar subagentes según criterio.

Code NO tiene autonomía para:
- Mergear a main (lo hace el owner tras validar smoke).
- Modificar el plan sin consulta.
- Saltar tests "porque tarda mucho".
- Tomar atajos que generen deuda técnica.

---

## 5. Phase 1 — Foundations

**Estimación:** 50-60 horas
**Rama:** `refactor/phase-1-foundations`
**Prompt:** `PROMPT-PHASE-1-FOUNDATIONS.md`
**Smoke:** `docs/smoke/SMOKE-PHASE-1.md`

### 5.1 Objetivo

Establecer la base sobre la cual se construye todo el refactor:
seguridad multi-tenant cerrada, multi-rol funcional,
facility_management como tercer industry profile, infraestructura de
testing E2E lista. Sin esta base, cada phase posterior parcheria sobre
cimientos dudosos.

### 5.2 Bloques

#### Bloque 1.A — Seguridad y unique-code fix
**Esfuerzo:** 6-8h

- Cerrar los 14 endpoints con `IsAuthenticated` puro identificados
  por la auditoría: agregar `HasCompanyAccess` y queryset scoping.
  Especial atención al `predictive_trends_view` (2h, riesgo HIGH
  cross-tenant).
- Fix de los 7 `code` globalmente únicos en modelos multi-tenant
  (TODO.md §1.1): `MaintenancePlan.code`, `LubricationPoint.code`,
  `Equipment.code`, etc. Cambiar a `unique_together = (company,
  code)` con migración aditiva.
- Registrar `SapConfiguration` en `core.audit` (gap auditado del
  connector SAP).

**Tests:** 5 escenarios mínimos por endpoint refactorizado +
multi-tenant isolation tests.

**Mini-commits sugeridos:**
1. `feat(security): 1.A.1 — HasCompanyAccess en predictive endpoints (5)`
2. `feat(security): 1.A.2 — HasCompanyAccess en lubrication + accounts (9)`
3. `feat(multi-tenant): 1.A.3 — unique_together (company, code) en 7 modelos`
4. `feat(audit): 1.A.4 — registrar SapConfiguration en audit log`

#### Bloque 1.B — Multi-rol con UserRoleMembership
**Esfuerzo:** 25-32h

- Crear modelo `UserRoleMembership` paralelo a
  `UserDivisionMembership`: campos `user`, `role`, `granted_by`,
  `granted_at`, `valid_from`, `valid_until`, `notes`, `is_active`.
  Constraints multi-tenant (mismo company que el user). Audit log
  registrado.
- Agregar property `User.effective_roles` que computa unión de
  `role` (primary) + roles activos en memberships.
- Refactorizar `core/permissions.py`: `IsSupervisorOrAbove`,
  `IsPlannerOrAbove`, etc. ahora chequean contra `effective_roles`.
- Refactorizar `usePermissions.ts` (frontend): `hasRole(role)` ahora
  consulta el array `effective_roles` que viene en el `/me/`
  endpoint.
- Refactor mecánico de los ~20 lugares en frontend y ~35 en backend
  que comparan `user.role === 'X'` para usar el nuevo helper.
- Migración de datos: para cada user existente, crear una entry en
  `UserRoleMembership` con su `role` actual como primary
  (idempotente, en data migration).

**Tests críticos:**
- Crear user con role=SUPERVISOR + additional_role=PLANNER → puede
  acceder a páginas de PLANNER.
- Membership expirada (valid_until < now) → ya no se cuenta en
  effective_roles.
- Membership cross-company → rechazada por validación.
- Audit log: cada cambio en UserRoleMembership queda registrado.

**Mini-commits sugeridos:**
1. `feat(multi-role): 1.B.1 — modelo UserRoleMembership + migration`
2. `feat(multi-role): 1.B.2 — User.effective_roles property + admin`
3. `feat(multi-role): 1.B.3 — refactor core/permissions.py`
4. `feat(multi-role): 1.B.4 — refactor usePermissions.ts frontend`
5. `feat(multi-role): 1.B.5 — migración mecánica de hardcoded role checks`
6. `feat(multi-role): 1.B.6 — UI de admin para gestionar memberships`

#### Bloque 1.C — facility_management profile + Specialty per-company
**Esfuerzo:** 18-24h

- Agregar valor `FACILITY_MANAGEMENT` al enum
  `Company.IndustryProfile` (migración aditiva).
- Convertir `Specialty` de enum global a modelo per-company con
  `(company, code)` unique. Seedear los 7 trades existentes para
  mining + water profiles, y agregar HVAC, ELEVATOR, FIRE_SYSTEM,
  BMS, AUTOMATION, ELECTRICAL_LV, PLUMBING, GENERAL_BUILDING para
  facility_management.
- Migración de datos: convertir `User.specialties` M2M para que
  apunte a las nuevas filas seedeadas.
- Frontend `industryProfiles.ts`: agregar entrada
  FACILITY_MANAGEMENT con módulos habilitados (predictive, inventory,
  reports, taxonomy, plans, procedures, shutdowns).
- Industry banner para facility_management en
  `INDUSTRY_BANNERS.FACILITY_MANAGEMENT`.
- i18n en es/en/pt para `facility.title`, `.subtitle`, `.breakdown`,
  `.kpiTargets.*`.
- AI system prompt para FACILITY_MANAGEMENT en `ai_service.py` con
  vocabulario específico (chiller, manejadora, ascensor, generador,
  UPS, sistema contra incendio, BACnet).
- Seed command `seed_airport_demo.py` modelado en seed_sanitaria
  con: equipos típicos (chillers, AHUs, ATS, generadores, ascensores
  OTIS, bombas contra incendio), failure codes específicos, KPIs
  (uptime crítico, MTBF chillers, response time ascensores).

**Tests:**
- Crear company con profile FACILITY_MANAGEMENT → seed correcto.
- Login user de tenant facility → ve módulos correctos en sidebar.
- Specialty M2M migración: usuarios existentes mantienen sus oficios.

**Mini-commits sugeridos:**
1. `feat(profile): 1.C.1 — agregar FACILITY_MANAGEMENT al enum`
2. `feat(specialty): 1.C.2 — Specialty per-company + migración`
3. `feat(specialty): 1.C.3 — seed de specialties por profile`
4. `feat(profile): 1.C.4 — frontend industryProfiles + banner + i18n`
5. `feat(profile): 1.C.5 — AI system prompt facility_management`
6. `feat(seed): 1.C.6 — seed_airport_demo command`

#### Bloque 1.D — Testing infrastructure (Playwright + CI)
**Esfuerzo:** 8-12h

- Instalar Playwright en frontend (`npm i -D @playwright/test`).
- Configurar `playwright.config.ts` con: chromium + webkit + firefox
  como projects, mobile emulation (iPhone 12, Pixel 5), screenshots
  on failure, video on first retry.
- Crear helper `tests/e2e/helpers/quasar.ts` con waits específicos
  para componentes Quasar problemáticos.
- Crear helper `tests/e2e/helpers/auth.ts` con login programático
  (bypass de la pantalla de login para tests).
- Crear helper `tests/e2e/fixtures/tenants.ts` con fixtures de los
  tres tenants demo cargados antes de los tests.
- Configurar GitHub Actions (o equivalente) workflow
  `.github/workflows/e2e.yml` que corre Playwright en headless en
  cada PR a `refactor/phase-*` y bloquea merge si falla.
- Crear 3 E2E iniciales como prueba del setup:
  - `tests/e2e/phase-1/multi-role.spec.ts`
  - `tests/e2e/phase-1/multi-tenant-isolation.spec.ts`
  - `tests/e2e/phase-1/facility-tenant.spec.ts`

**Mini-commits sugeridos:**
1. `feat(test): 1.D.1 — instalar y configurar Playwright`
2. `feat(test): 1.D.2 — helpers Quasar + auth + fixtures`
3. `feat(ci): 1.D.3 — workflow E2E en CI`
4. `feat(test): 1.D.4 — primeros 3 E2E de Phase 1`

### 5.3 Smoke al cierre de Phase 1

Documento `docs/smoke/SMOKE-PHASE-1.md` con pruebas:

1. Login con SUPERINTENDENT con additional_role PLANNER → ve sidebar
   combinado.
2. Login con tenant facility_management → ve banner correcto.
3. Crear UserRoleMembership con vigencia → expira automáticamente al
   pasar valid_until.
4. Endpoint `/api/v1/predictive-trends/?equipment_id=X` con UUID de
   otro tenant → 404.
5. CI verde con E2E corriendo en headless.

### 5.4 ADRs a generar en Phase 1

- ADR-001 Multi-rol shape (UserRoleMembership)
- ADR-002 Specialty per-company

### 5.5 Criterio de cierre

- Todos los mini-commits con tests verdes.
- Suite Playwright Phase 1 verde en CI.
- Smoke manual ejecutado por owner, todas las pruebas pasan.
- ADRs 001 y 002 escritos.
- Merge `refactor/phase-1-foundations` → `main`.
- Deploy a staging para validación con pilotos opcional.

---

## 6. Phase 2 — Procedure & Measurement core

**Estimación:** 110-130 horas
**Rama:** `refactor/phase-2-procedure-measurement`
**Prompt:** `PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md`
**Smoke:** `docs/smoke/SMOKE-PHASE-2.md`

### 6.1 Objetivo

La phase más grande del refactor. Resuelve los hallazgos estructurales
del modelo: procedimientos reusables, snapshotting, lubricación al
modelo general, taxonomía ISO 14224, unificación de mediciones,
Structured Task Language (verbs).

### 6.2 Bloques

#### Bloque 2.A — Procedure ↔ Plan M2M + snapshotting
**Esfuerzo:** 18-24h

- Migrar `MaintenanceProcedure.plan` de FK a M2M a través de
  `PlanProcedure(plan, procedure, order, frequency_override)`.
- Modelo nuevo `WorkOrderProcedureSnapshot` con FK a WO + JSON con
  copia inmutable del procedure + steps al momento de creación.
- Refactor de `WorkOrder.procedure` FK → `WorkOrder.snapshot` FK al
  snapshot.
- En `services.generate_work_orders_from_triggers`: crear el
  snapshot al emitir la OT.
- Endpoint `POST /work-orders/<id>/regenerate-snapshot/` con motivo
  obligatorio (registrado en audit).
- Frontend: refactor de ProcedureBuilderPage.vue para mostrar "este
  procedimiento se usa en N planes" + botón "duplicar".

**Tests:**
- Crear procedure, asociar a 2 planes, generar OTs → ambas OTs tienen
  snapshots independientes con misma versión inicial.
- Editar procedure original → OTs siguen mostrando versión congelada.
- Regenerar snapshot con motivo → audit log entry creado.

#### Bloque 2.B — Lubricación clean break + reseed
**Esfuerzo:** 30-40h

- Drop tables de `lubrication/`: LubricationPoint, LubricationRoute,
  LubricationRoutePoint, LubricationExecution. Preservar:
  LubricantCatalog, OilAnalysisSample, OilAnalysisThreshold (siguen
  como catálogos auxiliares).
- Migrar conceptualmente al modelo general:
  - LubricationPoint → `Component` con `system_category=LUBRICATION`.
  - LubricationRoute → `MaintenancePlan` con
    `plan_type=LUBRICATION_ROUTE`.
  - LubricationExecution → `WorkOrder` con procedimiento de
    lubricación estructurado.
- Preservar UI especializada como views sobre el modelo unificado:
  - Route builder drag-drop (`LubricationRouteBuilderPage.vue`)
    sigue usando la misma UI pero ahora escribe en MaintenancePlan
    + ChecklistItems.
  - Mapa de planta con puntos de colores por lubricante.
- Update de seeds: `seed_chancado_demo.py` regenera puntos como
  components.
- Verificar que MTBF, PMP, calendario de planning ahora incluyen las
  OTs de lubricación.

**Tests:**
- Seed → puntos de lubricación aparecen como Components en jerarquía
  de equipo.
- Plan de lubricación trigger → genera WorkOrder en calendario
  unificado.
- KPI PMP incluye OTs de lubricación.

#### Bloque 2.C — ISO 14224 FailureMode + integración procedimientos
**Esfuerzo:** 24-34h

- Migrar de tres catálogos planos (FailureCode, CauseCode,
  RemedyCode) a jerarquía ISO 14224:
  - `FailureMechanism` (proceso físico-químico subyacente).
  - `FailureMode` (manifestación observable, FK a Mechanism).
  - `FailureCause` (origen operacional, FK a Mode).
- Tabla intermedia `ComponentFailureMode(component, failure_mode,
  frequency_count)` que se popula automáticamente al cerrar OTs.
- Tabla intermedia `FailureModeProcedure(failure_mode,
  procedure, recommendation_score)` que asocia procedimientos
  correctivos típicos a cada modo de falla.
- Cuando un técnico (o el sistema, vía cruce de threshold) registra
  una falla en una OT, el sistema sugiere los procedimientos
  correctivos asociados al `FailureMode`.
- Seed de catálogos ISO 14224 por industry_profile (~150-200
  entradas para mining, ~120 para water, ~100 para facility).
- Refactor de reportes Pareto para usar la nueva jerarquía.

**Tests:**
- Cerrar OT con failure_mode X → ComponentFailureMode counter
  incrementa.
- Crear OT correctiva nueva → si el componente tiene failure_modes
  con procedimientos asociados, se sugieren.

#### Bloque 2.D — MeasurementSeries unificado (Opción B)
**Esfuerzo:** 35-50h

**El bloque de mayor leverage del refactor.**

- Crear modelo `MeasurementSeries(equipment, measurement_point,
  value, timestamp, source, source_id, recorded_by, severity)` como
  serie temporal canónica.
- Source enum: `PREDICTIVE_MANUAL`, `SCADA`, `OT_CHECKLIST`,
  `LAB_EXTERNAL`, `MANUAL_ENTRY`.
- Refactor de `services.evaluate_reading`: ahora opera sobre
  `MeasurementSeries`, no sobre `PredictiveReading`.
- Migración de los services existentes:
  - `PredictiveReadingViewSet.create` ahora escribe en
    `MeasurementSeries` con source=PREDICTIVE_MANUAL.
  - `evaluate_scada_reading` ahora escribe en `MeasurementSeries`
    con source=SCADA.
  - `ChecklistResponse.save` con `value_numeric` set y template con
    measurement_point ahora escribe en `MeasurementSeries` con
    source=OT_CHECKLIST.
- Agregar FK `ChecklistTemplate.measurement_point` (nullable) y
  `ScadaTag.measurement_point` (nullable).
- Refactor de reportes (predictive_trends_view, dashboards
  predictivos) para consumir `MeasurementSeries` en lugar de
  `PredictiveReading`.
- Eliminación de `PredictiveReading` y `ScadaReading` como tablas
  separadas (si se decide consolidar) o quedan como tablas de
  origen (auditoría) — confirmar con owner durante implementación.

**Tests críticos:**
- Lectura desde 3 fuentes distintas para mismo MeasurementPoint →
  todas aparecen en el mismo gráfico de tendencia.
- Reporte predictive_trends muestra serie unificada.
- Dashboard predictivo cuenta alertas de cualquier source.

#### Bloque 2.E — Threshold action policy unificada
**Esfuerzo:** 14-18h

- Refactor de `MeasurementPoint`: agregar campos
  `action_normal`, `action_warning`, `action_alert`,
  `action_critical` cada uno con choices de:
  - `NONE` — solo registrar valor.
  - `NOTIFY` — Alert + Notification a roles configurados.
  - `GENERATE_PREVENTIVE_WO` — OT priority=MEDIUM, type=PM_CONDITION,
    ventana 7-14 días.
  - `GENERATE_CORRECTIVE_WO` — OT priority=HIGH, type=CM_PLANNED,
    ventana 3 días.
  - `ESCALATE` — corrective_wo + push urgente al supervisor + email
    al superintendente.
- Defaults: NONE / NOTIFY / NOTIFY / GENERATE_CORRECTIVE_WO.
- Eliminar lógica especial de SCADA — ahora ScadaTag apunta a
  MeasurementPoint y hereda config.
- Implementar hysteresis: campo `consecutive_crossings_required`
  (default 3, configurable per MeasurementPoint).
- Refactor de `services.evaluate_reading` y
  `services.evaluate_scada_reading` para mergearse en una sola
  función `services.evaluate_measurement(series_entry)`.
- ALERT vs WARNING: invertir orden a convención industria
  (NORMAL < WARNING < ALERT < CRITICAL). Search-and-replace + tests.

**Tests:**
- 3 lecturas consecutivas WARNING → genera evento (con N=3).
- 2 lecturas WARNING + 1 NORMAL + 1 WARNING → no genera (no
  consecutivo).
- Per-MeasurementPoint config CRITICAL=ESCALATE → cruce dispara
  push + email.

#### Bloque 2.F — Verb catalog + Structured Task Language
**Esfuerzo:** 18-25h

- Modelo `ProcedureVerb(code, name, category, parameter_schema)` con
  scope per-company y starter set por industry_profile.
- Verbs core: MEASURE, TIGHTEN, INSPECT, REPLACE, LUBRICATE, CLEAN,
  TEST, ENERGIZE, DEENERGIZE, BLOCK, UNBLOCK, CALIBRATE, ADJUST.
- Cada verb tiene `parameter_schema` JSON que define los slots:
  - MEASURE: `{magnitude: enum, unit: string, expected_range: tuple}`.
  - TIGHTEN: `{torque_nm: number, sequence: string}`.
  - LUBRICATE: `{lubricant_type: fk, quantity: number, unit:
    string, method: enum}`.
- Refactor de `ChecklistTemplate`: agregar campos `verb` (FK
  nullable, opcional), `parameters` JSON, `executor_role` (FK a
  Specialty). Mantener `description` para compat.
- Refactor de UI ProcedureBuilderPage: matriz de verb + parameter
  inputs en lugar de campo de texto libre.
- Wizard de creación de procedimiento: paso 1 = especialidad, paso 2 =
  equipo/componente, paso 3 = pasos (una fila por paso con verb +
  params).
- Cálculo automático de `estimated_duration_minutes` del template
  desde la suma de `time_estimate_minutes` de cada paso (con
  tolerancia configurable).

**Tests:**
- Crear procedimiento con 5 pasos verbs distintos → duración total
  calculada correctamente.
- Procedimiento legacy (con description text) sigue funcionando
  (back-compat).
- Verb con parameter_schema inválido → rechaza.

### 6.3 Smoke al cierre de Phase 2

8-15 pruebas en `docs/smoke/SMOKE-PHASE-2.md`:

1. Crear procedure y asociarlo a 2 planes → editar procedure → OTs
   en curso mantienen versión congelada.
2. Lubricación: ejecutar plan de ruta → genera OT en calendario
   unificado, KPI PMP incluye.
3. Cerrar OT con failure_mode X → ComponentFailureMode contador
   incrementa, próxima OT del mismo componente sugiere
   procedimiento correctivo.
4. Medición SCADA + medición predictiva manual + step de checklist
   en OT, todas para misma temperatura → aparecen en mismo gráfico
   de tendencia.
5. MeasurementPoint con action_warning=GENERATE_PREVENTIVE_WO →
   cruce de WARNING crea OT preventiva con prioridad MEDIUM.
6. Hysteresis: 2 lecturas WARNING + 1 NORMAL → no dispara acción.
7. Crear procedimiento con wizard de verbs → duración calculada
   automáticamente.

### 6.4 ADRs

- ADR-003 MeasurementSeries como serie temporal canónica
- ADR-004 Threshold action policy unificada
- ADR-005 Lubricación como variante UX del modelo general
- ADR-006 ISO 14224 con jerarquía Mechanism→Mode→Cause
- ADR-007 Procedure snapshotting on WO creation

### 6.5 Criterio de cierre

- Todos los mini-commits con tests verdes.
- Suite Playwright Phase 2 verde.
- Smoke manual completo.
- ADRs 003-007 escritos.
- Merge a main.

---

## 7. Phase 3 — Role landings & Mobile

**Estimación:** 70-85 horas
**Rama:** `refactor/phase-3-roles-mobile`
**Prompt:** `PROMPT-PHASE-3-ROLES-MOBILE.md`
**Smoke:** `docs/smoke/SMOKE-PHASE-3.md`

### 7.1 Objetivo

Resolver los gaps de UX por rol identificados en la auditoría: PLANNER
sin dashboard, SUPERVISOR sub-servido, mobile supervisor inexistente,
wizard de ejecución de OT, field mode para operarios 40-55 años.

### 7.2 Bloques

#### Bloque 3.A — PlannerDashboard.vue
**Esfuerzo:** 12-18h

Pantalla nueva que responde "qué necesita atención hoy":
- Plans coming due (próximos 7 / 30 días).
- Unscheduled WO count.
- Scheduling conflicts.
- Available technicians today.
- Scheduled vs executed last week.
- Acciones rápidas: planificar semana, generar OTs preventivas pendientes.

#### Bloque 3.B — SupervisorDashboard rebuild
**Esfuerzo:** 18-28h

Reconstruir alrededor de tres columnas:
- **Today** — per-tech rows con asignación + estado.
- **Decisions** — propuestas pendientes + OTs blocked esperando supervisor.
- **Team Health** — per-tech compliance + skill snapshot.

Vista compatible con tablet (split en 2 columnas en pantallas < 1200px).

#### Bloque 3.C — Mobile supervisor view
**Esfuerzo:** 18-28h

Vista mobile-first dedicada (no responsive del desktop):
- "Mi equipo hoy" — lista vertical de técnicos con status.
- Shift roster con bulk reassign.
- Escalation queue.
- Quick actions: tap técnico → opciones (reasignar día, ver carga,
  llamar).

#### Bloque 3.D — Wizard de ejecución OT en mobile
**Esfuerzo:** 12-18h

Modo wizard step-by-step en `ChecklistExecutor`:
- Una pantalla por paso.
- Control específico por step_type (cámara, slider torque, input
  numérico grande, etc.).
- Navegación adelante/atrás con indicador de progreso.
- Auto-save por paso.
- Modo "lista" (actual) sigue disponible como toggle.

#### Bloque 3.E — Field mode + ScadaIngestionToken UI
**Esfuerzo:** 10-16h

- Toggle "Field mode" en user prefs: aumenta tipografía base a 18px,
  targets táctiles a 56px, contraste alto.
- UI de admin de `ScadaIngestionToken`: list, create, rotate, revoke
  (Settings → Integraciones → SCADA tokens).

### 7.3 Smoke

10-12 pruebas que validan: PLANNER ve dashboard dedicado, SUPERVISOR
puede reasignar bulk desde mobile en <60s, técnico ejecuta OT con
wizard step-by-step, field mode aumenta tamaños perceptiblemente.

### 7.4 ADRs

- ADR-008 Per-role landing experience
- ADR-009 Mobile-first supervisor view

---

## 8. Phase 4 — Memory & Notifications

**Estimación:** 52-72 horas
**Rama:** `refactor/phase-4-memory-notifications`
**Prompt:** `PROMPT-PHASE-4-MEMORY-NOTIFICATIONS.md`
**Smoke:** `docs/smoke/SMOKE-PHASE-4.md`

### 8.1 Objetivo

Sistema de notificaciones extendido (push PWA + nuevos triggers),
preferencias por usuario, sistema de memoria para sugerencias basadas
en histórico, watchdog SCADA, certificaciones de usuarios.

### 8.2 Bloques

#### Bloque 4.A — Push notifications PWA
**Esfuerzo:** 18-28h

- Modelo `UserPushSubscription` (id, user, endpoint, p256dh_key,
  auth_key, user_agent, last_used_at, is_active).
- Dependencia `pywebpush` en requirements.txt.
- VAPID keys configurables vía env.
- Service worker push handler en `frontend/src/service-worker/`.
- Endpoint `POST /api/v1/push/subscribe/` y `POST /api/v1/push/unsubscribe/`.
- Celery task `deliver_push_notification(notification_id)`.
- Signal post_save de `Notification` encola task si recipient tiene
  subscriptions activas.
- Opt-in automático en primer login (decisión 9): prompt
  navigator.permissions.request() con priming.

#### Bloque 4.B — Nuevos triggers de notificación
**Esfuerzo:** 8-14h

Extender Notification.kind con: `PREDICTIVE_THRESHOLD`, `SCADA_ALARM`,
`SAP_SYNC_FAILED`, `OIL_ANALYSIS_ALERT`, `SHUTDOWN_PHASE_DELAY`. Wire
en los services correspondientes.

#### Bloque 4.C — NotificationPreference per user
**Esfuerzo:** 6-10h

Tabla `NotificationPreference(user, kind, push_enabled,
inapp_enabled)`. UI en Settings → Notificaciones para que el usuario
configure qué recibe.

#### Bloque 4.D — Watchdog SCADA tag stopped reporting
**Esfuerzo:** 4-6h

Celery beat task que cada 5 min revisa ScadaTags activos y emite
Alert si no hay ScadaReadings recientes (> 2x el polling esperado).

#### Bloque 4.E — Sistema de memoria
**Esfuerzo:** 12-18h

Tres signals lightweight:
1. On WO close, incrementar `Component × FailureMode` counter (top-3
   surfaces in next-WO form).
2. On procedure execution, store actual duration → median used as
   default suggestion.
3. On assignment, remember last 5 assignees per "this procedure on
   this equipment" — surface in dropdown.

#### Bloque 4.F — UserCertification model
**Esfuerzo:** 4-6h

Modelo mínimo (user, certification_type, issued_at, expires_at,
file). Notification automática 30 días antes de expiración. Crítico
para Minera Andina Demo (eléctrica) y APA (espacios confinados).

### 8.3 ADRs

- ADR-010 Push notification opt-in flow
- ADR-011 Sistema de memoria: signals lightweight

---

## 9. Phase 5 — Polish

**Estimación:** 23-30 horas
**Rama:** `refactor/phase-5-polish`
**Prompt:** `PROMPT-PHASE-5-POLISH.md`
**Smoke:** `docs/smoke/SMOKE-PHASE-5.md`

### 9.1 Objetivo

Refinamientos finales antes de entregar a pilotos. Form defaults,
drill-downs, sync conflict UI, idempotency, polish general.

### 9.2 Bloques

#### Bloque 5.A — Form defaults composable
**Esfuerzo:** 8-12h

`useFormDefaults(formType, context)` que lee parent equipment,
industry profile, last-used values del user. Aplicar en
EquipmentForm, ComponentForm, WorkOrderForm.

#### Bloque 5.B — Drill-downs en gauges
**Esfuerzo:** 4-6h

Click en gauge del SuperintendentDashboard → navega a lista
filtrada de los registros que componen el KPI.

#### Bloque 5.C — Sync conflict resolution UI
**Esfuerzo:** 8-14h

Página "Sync Issues" en mobile que expone registros con conflicto
LWW, side-by-side diff, opción de resolver manualmente.

#### Bloque 5.D — SCADA idempotency
**Esfuerzo:** 3h

Aceptar `external_id` en payload de POST a /scada/readings/, rechazar
duplicados por (token, external_id) con TTL 1h.

### 9.3 ADRs

- ADR-012 Sync conflict resolution policy

---

## 10. Bloques diferidos

Estos bloques NO se ejecutan en el plan inicial. Se ejecutan cuando
hay disparador comercial específico. Cada uno tiene su prompt
preparado para usar cuando corresponda.

| Bloque | Disparador | Esfuerzo | Prompt |
|---|---|---|---|
| **SAP OData Client real** | PO firmada de Minera Andina Demo o Aguas del Valle Demo + acceso QA | 80-100h | `PROMPT-DEFERRED-SAP-OData-Client.md` |
| **Shutdown UI completo** | Cliente firma con shutdown como entregable | 80-120h | `PROMPT-DEFERRED-Shutdown-UI.md` |
| **OPC-UA Bridge** | Plant deployment en cliente con OPC-UA | 40-60h | `PROMPT-DEFERRED-OPC-UA-Bridge.md` |
| **Modbus + BACnet bridges** | Plant deployment en cliente correspondiente | 25-50h por cada uno | `PROMPT-DEFERRED-OPC-UA-Bridge.md` (mismo doc) |
| **Specialized predictive reports** | Cliente con vibración / termografía analyst dedicado | 30-60h | `PROMPT-DEFERRED-Specialized-Predictive-Reports.md` |
| **VIEWER role** | Cliente pide read-only access (auditor / gerencia) | 12-18h | `PROMPT-DEFERRED-VIEWER-Role.md` |

---

## 11. Resumen presupuestario

| Phase | Esfuerzo | Acumulado |
|---|---:|---:|
| Phase 1 — Foundations | 50-60h | 50-60h |
| Phase 2 — Procedure & Measurement | 110-130h | 160-190h |
| Phase 3 — Roles & Mobile | 70-85h | 230-275h |
| Phase 4 — Memory & Notifications | 52-72h | 282-347h |
| Phase 5 — Polish | 23-30h | 305-377h |
| **TOTAL plan activo** | **305-377h** | |
| | | |
| **Bloques diferidos (condicionales):** | | |
| SAP OData Client | 80-100h | |
| Shutdown UI completo | 80-120h | |
| OPC-UA Bridge | 40-60h | |
| Modbus / BACnet bridges | 50-100h | |
| Specialized predictive reports | 30-60h | |
| VIEWER role | 12-18h | |
| **TOTAL si todos diferidos se ejecutan** | **+292-458h** | |

**Estimación temporal trabajando solo (Sergio Ortiz Ojeda + Code):** 4-6 meses
para cerrar las 5 phases activas. Cada phase es una entrega
deployable independiente.

---

**Última actualización:** Mayo 2026
**Próxima revisión:** Al cierre de Phase 1
