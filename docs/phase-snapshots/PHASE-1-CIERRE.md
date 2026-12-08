# Phase 1 — Cierre — Snapshot arquitectural

> **Audiencia:** consultor externo (Claude en sesiones futuras de
> arquitectura) sin acceso a la sesión de implementación de Phase 1.
> Este documento captura **qué quedó** en el sistema, no **cómo se llegó**.
> Para el detalle de commits y horas, ver
> [PHASE-1-REPORT.md](../phase-reports/PHASE-1-REPORT.md).
>
> **Tag de cierre:** `phase-1-complete` sobre `main` (commit de merge
> `c6358af`, mergeado 2026-05-04 con `--no-ff`).

## 1. Resumen ejecutivo

- **Multi-rol funcional.** Un usuario puede tener un rol primario
  (`User.role`) y N roles adicionales con vigencia opcional vía
  `UserRoleMembership`. Todo el stack de permisos (backend
  permission classes, frontend route guards y composables, sidebar)
  evalúa contra `effective_roles` — la unión del primario con los
  grants activos.

- **Multi-tenant cerrado del lado backend.** 14 endpoints flaggeados
  por la auditoría 2026-05 pasaron de `IsAuthenticated` a
  `HasCompanyAccess` con queryset scoping per-tenant. El más
  crítico (`predictive_trends_view`, riesgo HIGH) recibió un guard
  explícito `Equipment.objects.filter(area__division__company_id=
  user.company_id)`. 5 modelos con `code` único globalmente migraron
  a `unique_together` per-tenant.

- **Tercer industry profile vivo.** `FACILITY_MANAGEMENT` (Aeropuerto
  Demo Sur) habilitado en frontend (módulos, banner, KPIs, i18n
  trilingüe), backend (AI prompt con vocabulario chiller / AHU /
  ascensor / BMS / NFPA) y seed dedicado (`seed_airport_demo`).

- **Specialty se volvió un catálogo per-company.** Antes era un enum
  global de 7 oficios. Ahora cada company tiene su propio catálogo
  seedeable según industry profile (mining → +LUBRICATION, +PREDICTIVE;
  facility → +HVAC, ELEVATOR, FIRE_SYSTEM, BMS…).

- **Infraestructura E2E lista.** Playwright instalado en `frontend/`
  con 5 projects (Chrome / Safari / Firefox + Pixel 5 / iPhone 12),
  helpers Quasar/auth tipados, fixtures de los 3 tenants demo y
  workflow GitHub Actions corriendo chromium en cada push/PR sobre
  `main` y `refactor/phase-*`.

- **Audit log extendido.** `SapConfiguration` registrado en
  `core.audit`. `AuditLog` y `SapConfiguration` (junto con `SapEntityMapping`,
  `SapSyncRun`, `SapSyncError`) ahora son visibles en el Django admin
  para ops, no solo accesibles vía ORM.

## 2. Decisiones implementadas

Las 17 decisiones cerradas viven en
[REFACTORING-PLAN.md §2](../REFACTORING-PLAN.md). El estado de cada
una al cierre de Phase 1:

### Decisiones del modelo y arquitectura

| # | Decisión | Status | Notas |
|---|---|---|---|
| 1 | Forma del modelo multi-rol | ✅ implementada | Through model `UserRoleMembership` con vigencia opcional. Detalle en [ADR-001](../adr/ADR-001-multi-rol-shape.md). |
| 2 | Lubricación: clean break o migración | 🚫 diferida | Phase 1 no toca lubricación; el clean break sucede dentro de Phase 4 cuando se rediseña el módulo. Por ahora `_reset()` del seed se hizo robusto contra estados parciales (ver Sección 8). |
| 3 | Procedure snapshotting | ⏳ pendiente Phase 2 | Snapshot al crear OT con override explícito — bloque central de Phase 2. |
| 4 | VIEWER role | ⏳ pendiente Phase 5 | Aún en `User.Role.choices`. Removerlo requiere migración de datos para usuarios existentes y barrido de hardcoded checks; se hace en Polish (Phase 5) cuando ya no hay churn de roles. **Desviación:** el plan no especifica cuándo, pero no entró en Phase 1. |
| 5 | Shutdown UI cartel beta | ⏳ pendiente Phase 5 | Sin cambios en Phase 1. |
| 6 | Specialty per-company | ✅ implementada | 3-stage migration. Detalle en [ADR-002](../adr/ADR-002-specialty-per-company.md). |
| 7 | FailureMode taxonomy ISO 14224 | ⏳ pendiente Phase 2 | Bloque de Phase 2. |
| 8 | Verb catalog | ⏳ pendiente Phase 2 | Bloque de Phase 2. |
| 9 | Push opt-in flow | ⏳ pendiente Phase 4 | Phase 4 (memory & notifications). |
| 10 | Phase budget 250h base | ✅ implementada | Phase 1 ejecutada dentro de la banda (50–60h estimadas). |

### Decisiones técnicas (predictivo, SAP, SCADA)

| # | Decisión | Status | Notas |
|---|---|---|---|
| 11 | ALERT vs WARNING orden | ⏳ pendiente Phase 2 | Phase 2 unifica thresholds y revierte orden a convención de industria. |
| 12 | WARNING crossing → preventive WO | ⏳ pendiente Phase 2 | Bloque de Phase 2 (action policy per MeasurementPoint). |
| 13 | Hysteresis policy N cruces | ⏳ pendiente Phase 2 | Phase 2. |
| 14 | SCADA CRITICAL → corrective WO | ⏳ pendiente Phase 2 | Phase 2 simetriza la action policy. |
| 15 | Measurement unification (`MeasurementSeries`) | ⏳ pendiente Phase 2 | Phase 2 — el rediseño grande. |
| 16 | SCADA bridge ownership | ⏳ pendiente Phase 5 | Estrategia mixta — formularios PDF Phase 5. |
| 17 | SAP investment trigger | ⏳ pendiente Phase 4 | UI + auditoría intermedia ya parcialmente cubierta (audit + admin); cliente OData en Phase 4 cuando firma cliente. |

## 3. Cambios al modelo de datos

### Modelos creados

**`accounts.UserRoleMembership`** — through model que otorga roles
adicionales a un user con vigencia opcional.

```
UserRoleMembership(
    user        FK User CASCADE related_name='role_memberships',
    role        CharField choices=User.Role,
    granted_by  FK User SET_NULL related_name='roles_granted',
    granted_at  auto_now_add,
    valid_from  DateField default=today,
    valid_until DateField nullable,
    notes       TextField,
)
constraints = [
    UniqueConstraint(fields=['user','role'],
                     condition=Q(valid_until__isnull=True),
                     name='unique_active_role_per_user'),
]
clean():
    rechaza role == user.role (redundante con primario)
    rechaza role == PLATFORM_ADMIN (debe ser primario)
    rechaza valid_from > valid_until
property is_active: valid_from ≤ today ≤ (valid_until or +∞)
```

Razón: ADR-001. Audit log registrado en `accounts/apps.py`.

### Modelos modificados — `unique_together` per-tenant

5 modelos cuyo `code` era globalmente único pasaron a unicidad
per-tenant (Bloque 1.A.3):

| Modelo | Constraint | Migración |
|---|---|---|
| `maintenance.MaintenancePlan` | `(company, code)` | `maintenance/0008_unique_code_per_tenant.py` |
| `lubrication.LubricationPoint` | `(equipment, code)` | `lubrication/0002_unique_code_per_tenant.py` |
| `lubrication.LubricationRoute` | `(division, code)` | `lubrication/0002_unique_code_per_tenant.py` |
| `predictive.PredictiveRoute` | `(division, code)` | `predictive/0010_unique_code_per_tenant.py` |
| `shutdowns.PlannedShutdown` | `(company, code)` | `shutdowns/0002_unique_code_per_tenant.py` |

Razón: aislar tenants en bases de datos compartidas (un tenant nuevo
no puede crear `RUTA-LUB-SEM-CHANC` porque ya existía en otro).

**Desviación del plan:** el plan original mencionaba 7 modelos
(incluyendo `MaintenanceProcedure`, `Component`, `FailureCode`,
`CauseCode`); al auditarlos resultó que los últimos 4 ya tenían
unicidad apropiada o no era aplicable, así que el cambio efectivo
fue de 5 modelos. Documentado en
[PHASE-1-REPORT §Hallazgos](../phase-reports/PHASE-1-REPORT.md).

### Modelos modificados — `Specialty` per-company

`accounts.Specialty` pasó de ser un modelo de catálogo global con
filas seedeadas a un modelo per-company:

```
Specialty(
    company     FK Company CASCADE,    # nuevo
    code        CharField,
    name        CharField,
    description TextField,
)
unique_together = [('company', 'code')]
```

`User.specialties` (M2M) sigue apuntando a las nuevas filas; la
data migration mapea cada user a las filas de su company. Helper
`accounts.specialties.ensure_default_specialties(company)` aplica
catálogo base + catálogo extra por industry profile (mining adds
LUBRICATION/PREDICTIVE; facility adds HVAC/ELEVATOR/FIRE_SYSTEM/BMS/
AUTOMATION/ELECTRICAL_LV/PLUMBING/GENERAL_BUILDING). Razón: ADR-002.

### Modelos no modificados pero relevantes

- `Equipment.code` y `Equipment.qr_code` ya habían perdido
  `unique=True` global en sesiones previas (anti-pattern multi-tenant
  documentado en feedback). **No** recibieron `unique_together` en
  Phase 1 — la unicidad per-tenant vive solo en el serializer
  (`_exists_in_company`). Fix DB-level pendiente, anotado en LOG-DEBUG
  (Sección 8).

- `core.Company.IndustryProfile` recibió un valor adicional:
  `FACILITY_MANAGEMENT`. Migración `core/0008_add_facility_management_profile.py`.

## 4. Cambios a permissions y multi-tenancy

### Endpoints migrados de `IsAuthenticated` a `HasCompanyAccess`

14 endpoints — la lista completa flaggeada por la auditoría 2026-05
(no commiteada al repo; los hallazgos sustantivos quedaron
consolidados en `docs/REFACTORING-PLAN.md` §5.2 Bloque 1.A):

**Predictive (5, Bloque 1.A.1):**

- `PredictiveTechniqueViewSet`
- `PredictiveRouteExecutionViewSet`
- `ScadaReadingViewSet`
- `predictive_trends_view` — además guard explícito
  `Equipment.objects.filter(id=…, area__division__company_id=
  user.company_id)`. Cierra el riesgo HIGH cross-tenant de la
  auditoría predictiva.
- `predictive_alerts_view`

**Lubrication (7, Bloque 1.A.2):**

- 4 ViewSets: `LubricantCatalogViewSet`, `LubricationRouteViewSet`,
  `LubricationPointViewSet`, `LubricationExecutionViewSet`.
- 5 function-views: `lubrication_compliance_view`,
  `lubrication_overdue_view`, `oil_analysis_results_view`,
  `oil_analysis_trends_view`, `oil_analysis_alerts_view`.

(El commit message dice "9" porque también sumó dos endpoints de
accounts; el conteo "7 lubrication + 2 accounts" es lo correcto.)

**Accounts (2, Bloque 1.A.2):**

- `auth/me/` y `auth/logout/` migrados a `IsPlatformAdminOrHasCompany`
  — semánticamente más permisivo (PLATFORM_ADMIN no tiene company,
  pero igual debe leer su propio user / cerrar sesión).

**Desviación:** el plan menciona "IsPlatformAdminOrHasCompany como
nueva clase". En realidad **ya existía** desde commits previos
(usada por catálogos globales de Etapa F), pero recién en Phase 1
se aplicó al endpoint de auth. No es nueva, solo nuevamente usada.

### Audit log

**`SapConfiguration` registrado** vía `register_audit_model` en
`sap_connector/apps.py:ready()`. Previamente, mutaciones a la
configuración SAP (cambio de `enabled`, rotación de credenciales)
no quedaban en `AuditLog`.

### Multi-rol en permission classes

`core.permissions` (clases `IsSupervisorOrAbove`, `IsPlannerOrAbove`,
`IsSuperintendentOrAbove`) chequea contra `User.has_effective_role()`
en vez de `user.role`. La firma pública de las clases no cambia —
solo el helper interno.

### Hardcoded role checks migrados

~35 hardcoded checks de la forma `user.role == 'PLANNER'` en backend
(maintenance/views, services, planning, assets) migraron a
`user.has_effective_role(...)`. Casos NO migrados intencionalmente
(documentados en el commit 1.B.5):

- Validación de rol del **assignee** en serializers (no del request
  user) — usa rol primario por costo de query.
- Filtros que ordenan miembros por especialidad (rol primario es
  semántico: "qué tipo de trabajo hace principalmente").
- Seeds (rol primario al sembrar fixtures).

## 5. Cambios al frontend

### Auth store + composables

`stores/auth.ts`:

- `effectiveRoles: ComputedRef<UserRole[]>` consume `user.value.effective_roles`
  del payload `/api/v1/auth/me/`.
- `hasRole(...roles: UserRole[]): boolean` evalúa contra
  `effectiveRoles`. Es lo que usan `isSuperintendent`, `isSupervisor`,
  `isTechnician`.

`composables/usePermissions.ts`: todos los `canX` (canCreateWO,
canAssignWO, canCloseWO, etc.) consumen `auth.hasRole(...)`.

`router/index.ts`: el guard `requiresAuth + meta.roles` consulta
`effective_roles` (no rol primario). Fix de un bug en que SUPERVISOR
+ grant PLANNER recibía landing-redirect en `/planning`.

`layouts/MainLayout.vue`: filtro del sidebar `TENANT_NAV` también
chequea contra `authStore.hasRole(...item.roles)` (último hardcoded
check del frontend, descubierto durante el smoke E2E y corregido
como parte del cierre).

### Industry profile FACILITY_MANAGEMENT

`config/industryProfiles.ts`:

- Mapping `PROFILE_MODULES.FACILITY_MANAGEMENT = ['shutdowns',
  'predictive', 'inventory', 'reports', 'taxonomy', 'plans',
  'procedures']`. Lubricación NO entra (los lubricantes en facility
  van como pasos de checklist en PMs, no como módulo formal).
- `INDUSTRY_BANNERS.FACILITY_MANAGEMENT` con icon `apartment`,
  título "Gestión de Instalaciones" y KPI targets típicos
  (chillers > 2.000 h, ascensores < 2 h MTTR, < 10% no programado).

`pages/dashboard/SuperintendentDashboard.vue` agrega
`data-testid="industry-banner"` para localización estable desde E2E.

`i18n/{es,en,pt}.json`: keys `facility.title`, `facility.subtitle`,
`facility.breakdown`, `facility.kpiTargets.{mtbf,mttr,unscheduled}`
en los 3 locales.

### AI service

`maintenance/ai_service.py` agrega rama `elif profile ==
'FACILITY_MANAGEMENT'` con vocabulario (chiller, AHU, ascensor,
generador, UPS, sistema CI, BMS, BACnet, refrigerante, evaporador,
condensador, torre de enfriamiento) y normativas (NCh Eléctrica
4/2003, SEC TE-1, NFPA 13/14/72, DGAC para sistemas críticos de
aeropuerto, ASHRAE 62.1). Se inyecta en el system prompt cuando
el tenant tiene profile facility.

### Admin Django (gap descubierto en smoke)

`core/admin.py` y `sap_connector/admin.py` estaban vacíos. Phase 1
agrega registraciones para que ops vea `AuditLog` (read-only),
`SapConfiguration`, `SapEntityMapping`, `SapSyncRun`, `SapSyncError`
en `/admin/`.

## 6. Infraestructura agregada

### Playwright

- `frontend/` — `@playwright/test ^1.59` como devDependency.
- `frontend/playwright.config.ts` — 5 projects (Chrome/Safari/
  Firefox desktop + Pixel 5/iPhone 12 mobile), retries CI-only,
  trace on first retry, baseURL parametrizable por
  `E2E_BASE_URL` y `E2E_PORT`.
- `frontend/tests/e2e/`:
  - `helpers/quasar.ts`: `waitForQDialog`, `selectQOption`,
    `waitForQTable`, `expectToastPositive`, `closeMobileDrawer`.
  - `helpers/auth.ts`: `fetchTokens`, `loginAs` (inyecta JWT
    via `addInitScript`), `authHeaders`.
  - `fixtures/tenants.ts`: estructura tipada de los 3 tenants
    demo (MDN, AUS, CCP) con sus passwords y usernames.
  - `tsconfig.json` local que extiende el del frontend con
    types de `@playwright/test`.
- `phase-1/multi-role.spec.ts`, `multi-tenant-isolation.spec.ts`,
  `facility-tenant.spec.ts` — 7 escenarios totales.

### Management command

`core/management/commands/seed_phase1_e2e.py` — wrapper idempotente
que corre los 3 seeds demo (chancado / sanitaria / airport) y
agrega los grants extra (`UserRoleMembership` PLANNER a
`supervisor.hvac.ccp`) requeridos por la suite. Flags `--reset` y
`--skip-seeds`.

### CI

`.github/workflows/e2e.yml` — job dedicado que levanta Postgres+
Redis, migra, seedea con `seed_phase1_e2e`, arranca Django runserver
y `vite preview` en background con healthcheck, instala chromium con
`--with-deps`, corre `npx playwright test --project=chromium
tests/e2e/phase-1/`. Sube `playwright-report/` siempre y logs si
falla. Triggers: push y PR sobre `main`/`master`/`refactor/phase-*`.

**Throttle de auth en E2E:** la suite hace ~14 logins en <30s desde
el mismo IP del runner; el rate default `auth: 10/hour` la rompe a
mitad. Override env-only en el workflow:
`DRF_THROTTLE_AUTH=10000/hour`,
`DRF_THROTTLE_AUTH_USER=10000/hour`. **Desviación del plan original:**
el spec mencionaba "settings_e2e.py con throttle desactivado para
E2E". En la implementación se eligió el override por env var en el
workflow (más simple, no agrega un nuevo settings file), pero
funcionalmente equivalente. Producción y unit tests mantienen los
rates restrictivos.

### Convención de testing

`docs/TESTING.md` (existente) y prompts de phase actualizados
indican usar siempre `--settings=sentinel_cmms.settings_test` para
unit tests (LocMemCache, `CELERY_TASK_ALWAYS_EAGER=True`). El
backend en E2E usa `settings.py` regular con env override para
`DRF_THROTTLE_*`.

## 7. ADRs creados

- **[ADR-001 — Forma del modelo multi-rol](../adr/ADR-001-multi-rol-shape.md).**
  Decisión: through model `UserRoleMembership` paralelo a
  `UserDivisionMembership`. Alternativas consideradas: lista plana
  de roles (B), Django Guardian (C). Justificación + constraints
  DB + consecuencias positivas y negativas.

- **[ADR-002 — Specialty per-company](../adr/ADR-002-specialty-per-company.md).**
  Decisión: convertir `Specialty` de enum global a modelo per-company
  con seeding por industry profile. Migración 3-stage. Alternativas:
  mantener global con tag (A), per-company sin seeding (C).

## 8. Known issues documentados

### Role-collision en vistas per-rol

- **Documento:** [PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md).
- **Síntoma:** un user con `effective_roles` múltiples ve los items
  del sidebar de los roles efectivos, pero `DashboardPage` y el
  guard de `/planning` resuelven la **vista renderizada** por rol
  primario únicamente. No es bug de seguridad — el backend sigue
  evaluando contra `effective_roles`.
- **Impacto:** UX. Un TECHNICIAN con grant SUPERVISOR no puede
  "operar como" SUPERVISOR aunque su sidebar lo sugiere.
- **Resolución prevista:** Phase 3, Bloque 3.A bis (12-18h),
  agrega un role-switcher en el header. Spec completa en
  [ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md).
- **Mitigación operacional para pilotos:** no dar grants TECHNICIAN
  → SUPERVISOR/PLANNER en producción hasta cerrar Phase 3.

### `Equipment.code` sin DB-level uniqueness

- **Documento:** [LOG-DEBUG entrada 2026-05-04](../LOG-DEBUG.md).
- `Equipment.code` perdió `unique=True` global en sesiones previas
  pero no recibió `unique_together` apropiado en Phase 1. La
  unicidad per-tenant vive solo en `EquipmentWriteSerializer
  ._exists_in_company` (validación a nivel API), no en la DB.
- Manifestación práctica: un seed que use
  `Equipment.objects.get_or_create(code=code, ...)` puede retornar
  Equipment de otro tenant y causar inconsistencias. Bug encontrado
  en `seed_chancado_demo` durante el smoke; el seed se hizo robusto
  pasando `area=` al filtro, pero el modelo sigue con el agujero.
- **Resolución pendiente:** migración aditiva con
  `unique_together = [('area', 'code')]` en una sesión de hardening.

### `LubricationExecution` huérfanos en seed reset

- **Documento:** [LOG-DEBUG entrada 2026-05-04](../LOG-DEBUG.md).
- `seed_chancado_demo._reset()` filtraba LubricationExecution por
  chain via equipment; un reset previo fallido podía dejar
  executions huérfanas con `point=None` que no eran capturadas.
- Resuelto en Phase 1: filtros directos por
  `lubricant_used__company` y `lubricant__company`.

## 9. Tests al cierre

- **Backend:** 473/473 passed (`python manage.py test --keepdb
  --settings=sentinel_cmms.settings_test`, ~7 minutos en hardware
  típico de dev). 11 archivos `tests.py` (uno por app activa).
- **Frontend unit (Vitest):** 124/124 passed, 27 archivos. `vue-tsc
  --noEmit` sin errores.
- **E2E Playwright (chromium en CI):** 7/7 passed en 3m 1s
  (chromium, mobile-chrome, mobile-safari, firefox y webkit
  configurados; la matriz completa se invoca local con
  `npx playwright test`).
- **CI:** workflows `ci.yml` (backend + frontend typecheck/build) y
  `e2e.yml` (E2E Playwright) verde sobre el commit de merge.

## 10. Listo para Phase 2

- **Branch mergeada:** `refactor/phase-1-foundations` → `main` con
  `--no-ff` (commit `c6358af`). Tag `phase-1-complete` empujado.
- **Smoke ejecutado:** las 7 pruebas de
  [SMOKE-PHASE-1.md](../smoke/SMOKE-PHASE-1.md) pasaron por el owner
  el 2026-05-04. Una de ellas (Prueba 3) confirmó la role-collision
  ya documentada como known issue.
- **Pre-condiciones para Phase 2** cubiertas:
  - Multi-tenant guards y unique_together en su lugar.
  - Audit log enganchado para los modelos sensibles existentes.
  - E2E infrastructure lista para agregar specs Phase 2 en
    `frontend/tests/e2e/phase-2/`.
  - 3 industry profiles activos, lo que matters para Phase 2 cuando
    `MeasurementSeries` unificado y FailureMode ISO 14224 deban
    funcionar para los tres.
- **Bloques pendientes de Phase 2** según
  [REFACTORING-PLAN §6](../REFACTORING-PLAN.md):
  - 2.A — `MeasurementSeries` unificado (decision #15) y reescritura
    de `evaluate_*_reading` sobre la tabla canónica.
  - 2.B — Procedure snapshotting al crear OT (decision #3).
  - 2.C — Action policy per MeasurementPoint (decisions #11, #12,
    #13, #14): NORMAL < WARNING < ALERT < CRITICAL invertido,
    NONE/NOTIFY/GENERATE_PREVENTIVE_WO, hysteresis N=3 default.
  - 2.D — FailureMode ISO 14224 + integración a procedimientos
    correctivos (decision #7).
  - 2.E — Verb catalog starter set por industry profile (decision #8).

Phase 2 arranca **en sesión nueva con contexto limpio**, leyendo el
prompt
[PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md](../PHASE-PROMPTS/PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md).

---

## Desviaciones del plan vs. implementación efectiva

Resumen de los puntos donde el plan original y lo que quedó en el
código difieren — relevantes al consultor que use este snapshot:

1. **5 modelos con `unique_together`, no 7.** El plan listaba 7
   candidatos; al auditar resultó que `RemedyCode`,
   `MaintenanceTrigger` y otros ya estaban scoped o no aplicaba.

2. **`IsPlatformAdminOrHasCompany` no es nueva en Phase 1.** Existía
   desde commits previos (catálogos globales). Phase 1 la aplicó al
   endpoint de auth (`me/`, `logout/`).

3. **Throttle E2E vía env override, no settings_e2e.py.** Decisión
   pragmática: `DRF_THROTTLE_AUTH=10000/hour` en el yaml del
   workflow es más simple que mantener un settings file separado.
   Funcionalmente equivalente.

4. **VIEWER role no removido aún.** Decision #4 ("eliminar del
   enum") se difiere a Phase 5 (Polish) — la remoción requiere
   migración de datos y el plan no asignó un bloque explícito.

5. **Gap de `Equipment.code` sin unique_together.** El refactor
   1.A.3 cubrió 5 modelos pero no Equipment. Se descubrió durante
   el smoke (corrupción accidental de seed_chancado). Documentado
   en LOG-DEBUG; fix técnicamente fuera del scope de Phase 1, queda
   para una sesión de hardening corta.

6. **Sidebar fix tardío.** El refactor mecánico de hardcoded role
   checks (1.B.5) cubrió backend pero **omitió** el filtro del
   sidebar en `MainLayout.vue`. Se descubrió escribiendo el primer
   E2E multi-rol (1.D.4) y se corrigió como parte del cierre de
   Phase 1. La gap llegó a quedar en un commit dedicado
   (`fix(multi-role): completar 1.B.6`).

7. **Admin Django de SAP/AuditLog.** No estaba en el plan; era
   prerequisito real para que la Prueba 6 del smoke funcionara por
   UI. Se agregó como ajuste durante el smoke.

8. **Role-switcher como spec, no implementación.** Phase 1
   originalmente esperaba que multi-rol "funcione". Lo que quedó es
   correcto a nivel permisos pero genera la colisión de vista
   per-rol. La spec del switcher quedó documentada y enrutada a
   Phase 3 — esto es una desviación menor del alcance esperado.
