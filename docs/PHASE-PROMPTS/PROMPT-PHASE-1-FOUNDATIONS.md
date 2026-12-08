# PROMPT-PHASE-1-FOUNDATIONS — Sentinel CMMS Refactor

> **Para Claude Code.** Este prompt arranca la Phase 1 del refactor
> completo de Sentinel CMMS. El plan completo vive en
> `docs/REFACTORING-PLAN.md` del repo. Es la primera de cinco phases.
> Tarda aproximadamente 50-60 horas distribuidas en 4 bloques.
>
> **Estado:** primera ejecución del refactor. Code arranca con
> autonomía completa (ver sección de autonomía abajo). El owner valida
> al cierre de la phase con smoke testing manual.
>
> **Sesión nueva, contexto limpio.** No mezclar con sesiones previas.

---

## Contexto del proyecto

Sentinel CMMS es un sistema de gestión de mantenimiento industrial
multi-tenant en Django + Vue/Quasar. Tres pilotos confirmados (Minera Andina Demo
MAD minero, Aguas del Valle Demo sanitaria, Aeropuerto Demo Sur facility
management). Nadie usa el sistema en producción todavía. El owner es
Sergio Ortiz Ojeda.

Dos auditorías técnicas (mayo 2026) identificaron áreas de refactor
profundo y selectivo. 17 decisiones del owner cerradas. Sus hallazgos
sustantivos están consolidados en `docs/REFACTORING-PLAN.md` y, para
el cierre de Phase 1, en `docs/phase-snapshots/PHASE-1-CIERRE.md`.

**Antes de hacer cualquier cosa, lee:**
1. `docs/REFACTORING-PLAN.md` entero (~5000 palabras).
2. `docs/phase-snapshots/PHASE-1-CIERRE.md` (resumen consolidado de
   los hallazgos multi-tenant, multi-rol y de specialty per-company).

Esto te da contexto operacional completo.

---

## Objetivo de Phase 1

Establecer la base sobre la cual se construye todo el refactor:

1. **Seguridad multi-tenant cerrada.** 14 endpoints con
   `IsAuthenticated` puro flaggeados → todos con `HasCompanyAccess` y
   queryset scoping. 7 modelos con `code` globalmente único →
   migrados a `unique_together = (company, code)`. SapConfiguration
   registrado en audit log.

2. **Multi-rol funcional.** Modelo `UserRoleMembership` paralelo al
   existente `UserDivisionMembership` (Sub-A.5). Property
   `User.effective_roles` que computa unión de role primary + roles
   activos en memberships. Refactor de `core/permissions.py` y
   `usePermissions.ts` para usar effective_roles. Refactor mecánico
   de ~55 hardcoded role checks.

3. **Tercer industry profile FACILITY_MANAGEMENT.** Enum extendido,
   Specialty migrado a per-company, frontend industryProfiles +
   banner + i18n + AI prompt + seed `seed_airport_demo`.

4. **Infraestructura E2E lista.** Playwright instalado y configurado,
   helpers Quasar específicos, GitHub Actions workflow, primeros 3
   E2E como prueba del setup.

Sin esta base, cada phase posterior parchea sobre cimientos dudosos.

---

## Autonomía y restricciones

### Tienes autonomía COMPLETA para:

- Crear la rama `refactor/phase-1-foundations` desde main.
- Decidir cómo implementar dentro del scope de cada bloque.
- Ejecutar `python manage.py`, `npm`, `git`, comandos shell sin
  pedir permiso.
- Hacer commits y push automáticamente cuando un mini-commit
  cierra con tests verdes.
- Lanzar **subagentes en paralelo** cuando la tarea lo justifique
  (ver criterios abajo).
- Crear archivos nuevos, modificar existentes, borrar cuando
  corresponda (ej. archivos generados).
- Generar ADRs en `docs/adr/` para decisiones nuevas que surjan
  durante implementación.

### NO tienes autonomía para:

- Mergear a `main` (lo hace el owner tras validar smoke).
- Modificar el plan de la phase sin consultar al owner.
- Saltar tests "porque tarda mucho". Sin excepciones.
- Tomar atajos que generen deuda técnica con tal de avanzar más
  rápido.
- Modificar archivos de phases posteriores (Phase 2-5).
- Empezar la siguiente phase aunque hayas terminado antes de
  tiempo.

### Subagentes paralelos

Úsalos cuando la tarea es independiente:
- Lectura masiva de archivos (auditoría intra-phase para entender
  scope antes de tocar).
- Generación de tests independientes entre apps.
- Escritura de documentación (smoke docs, ADRs).
- Migración de strings i18n a los 3 locales (es, en, pt).

NO uses subagentes paralelos cuando:
- Modifican el mismo modelo desde subagentes distintos.
- El refactor tiene orden semántico (modelos antes que serializers
  antes que views antes que tests).
- Cambios en migraciones (deben ser secuenciales).

---

## Bloques de la phase

### Bloque 1.A — Seguridad y unique-code fix
**Esfuerzo estimado: 6-8h**

#### Tareas

1. **Endpoints con `IsAuthenticated` puro → `HasCompanyAccess`.**
   La auditoría flaggeó 14 endpoints (lista consolidada en
   `docs/REFACTORING-PLAN.md` §5.2 Bloque 1.A; estado al cierre en
   `docs/phase-snapshots/PHASE-1-CIERRE.md` §4) y refinó 5 de ellos
   en `predictive/`. Especial atención al `predictive_trends_view`
   que tiene riesgo HIGH cross-tenant identificado.
   - Cambiar `permission_classes = [IsAuthenticated]` por
     `[HasCompanyAccess]` en cada uno.
   - Agregar queryset scoping explícito si no estaba.
   - En `predictive_trends_view`: agregar guard explícito
     `Equipment.objects.get(id=…, area__division__company_id=user.company_id)`.

2. **Fix de `code` globalmente únicos.** El TODO.md §1.1 lista 7
   modelos: `MaintenancePlan`, `LubricationPoint`, `Equipment`, y
   posiblemente `MaintenanceProcedure`, `Component`, `FailureCode`,
   `CauseCode`. Verificar todos.
   - Migración aditiva: cambiar `unique=True` por
     `unique_together = (company, code)`.
   - Cuidado con datos existentes: si hay duplicados de código entre
     tenants demo, regenerarlos.

3. **Registrar `SapConfiguration` en `core.audit`.** En
   `sap_connector/apps.py`:
   ```python
   from core.audit import register_audit_model
   class SapConnectorConfig(AppConfig):
       def ready(self):
           from .models import SapConfiguration
           register_audit_model(SapConfiguration)
   ```

#### Tests obligatorios (5 escenarios mínimos por endpoint)

Por cada endpoint refactorizado:
- Happy path 200 con user del mismo tenant.
- Permiso 403 con user sin permission.
- Aislamiento cross-tenant 404 con user de otro tenant.
- Validación 400 con payload inválido.
- Audit log entry creado en mutaciones.

Tests adicionales:
- `test_unique_code_per_tenant`: dos tenants pueden tener
  Equipment con mismo code.
- `test_unique_code_within_tenant`: rechazo de duplicado.
- `test_sap_config_change_audited`: cambio en SapConfiguration deja
  entry en AuditLog.

#### Mini-commits sugeridos

```
feat(security): 1.A.1 — HasCompanyAccess en predictive endpoints (5)
feat(security): 1.A.2 — HasCompanyAccess en lubrication + accounts (9)
feat(multi-tenant): 1.A.3 — unique_together (company, code) en 7 modelos
feat(audit): 1.A.4 — registrar SapConfiguration en audit log
```

---

### Bloque 1.B — Multi-rol con UserRoleMembership
**Esfuerzo estimado: 25-32h**

#### Tareas

1. **Modelo `UserRoleMembership`** paralelo al
   `UserDivisionMembership` ya existente:
   ```python
   class UserRoleMembership(models.Model):
       user = ForeignKey(User, on_delete=CASCADE,
                         related_name='role_memberships')
       role = CharField(choices=Role.choices, max_length=20)
       granted_by = ForeignKey(User, ..., related_name='roles_granted')
       granted_at = DateTimeField(auto_now_add=True)
       valid_from = DateField(default=timezone.now)
       valid_until = DateField(null=True, blank=True)
       notes = TextField(blank=True)
       is_active = property → valid_until is None or valid_until >= today

       class Meta:
           constraints = [
               UniqueConstraint(fields=['user', 'role'],
                                condition=Q(valid_until__isnull=True),
                                name='unique_active_role_per_user'),
           ]
   ```
   - `clean()` rechaza role mismo que `user.role` (primary).
   - Audit log registrado en `accounts/apps.py`.
   - Admin Django con list_display, list_filter, readonly_fields.

2. **Property `User.effective_roles`** que devuelve
   `[user.role] + [m.role for m in active_memberships]` como set.

3. **Migración de datos:** para cada user existente, crear una entry
   en UserRoleMembership con su role actual como primary
   (idempotente, en data migration). Esto es por consistencia con
   Sub-A.5 que hizo lo análogo para divisions.

4. **Refactor de `core/permissions.py`:** `IsSupervisorOrAbove`,
   `IsPlannerOrAbove`, `IsSuperintendentOrAbove` ahora chequean
   contra `effective_roles`, no contra `user.role`. Mantener
   compatibilidad: los hierarchy checks siguen funcionando.

5. **Refactor de `frontend/src/composables/usePermissions.ts`:**
   `hasRole(role)` ahora consulta el array `effective_roles` que
   viene en el `/api/v1/me/` endpoint. Verificar que el endpoint
   `/me/` devuelve `effective_roles` (modificar serializer si no).

6. **Refactor mecánico de hardcoded role checks.** ~20 ocurrencias
   frontend y ~35 backend (lista consolidada en
   `docs/phase-snapshots/PHASE-1-CIERRE.md` §4 — "Hardcoded role
   checks migrados"). Revisar todas:
   - `if user.role === 'PLANNER'` → `hasRole('PLANNER')` o
     `userHasRole(user, 'PLANNER')`.
   - `v-if="user.role === 'SUPERVISOR'"` → similar.
   - `meta.roles: ['PLANNER']` en router → no cambia (evalúa contra
     effective_roles en el guard).

7. **UI de admin para gestionar memberships.** Página nueva en
   `/admin/users/<id>/memberships/` (o sección dentro de UsersAdmin)
   donde un PLATFORM_ADMIN o SUPERINTENDENT puede:
   - Ver memberships actuales del user.
   - Agregar membership nuevo (role, valid_from, valid_until,
     notes).
   - Revocar (set valid_until = today).

#### Tests críticos

- `test_user_with_additional_role_passes_permission_check`: user con
  role=SUPERVISOR + additional_role=PLANNER accede a página de
  PLANNER.
- `test_expired_membership_excluded_from_effective_roles`:
  membership con valid_until pasado → role no se cuenta.
- `test_membership_audited_on_create`: crear membership deja entry
  en AuditLog.
- `test_cannot_create_membership_same_as_primary_role`:
  ValidationError si role == user.role.
- `test_two_active_memberships_same_role_blocked`: constraint DB.

#### Mini-commits sugeridos

```
feat(multi-role): 1.B.1 — modelo UserRoleMembership + migration
feat(multi-role): 1.B.2 — User.effective_roles property + admin
feat(multi-role): 1.B.3 — refactor core/permissions.py
feat(multi-role): 1.B.4 — refactor usePermissions.ts frontend
feat(multi-role): 1.B.5 — migración mecánica de hardcoded role checks
feat(multi-role): 1.B.6 — UI de admin para gestionar memberships
feat(multi-role): 1.B.7 — data migration para users existentes
```

---

### Bloque 1.C — facility_management profile + Specialty per-company
**Esfuerzo estimado: 18-24h**

#### Tareas

1. **Agregar `FACILITY_MANAGEMENT` al enum
   `Company.IndustryProfile`** en `core/models.py`. Migración
   aditiva.

2. **Convertir `Specialty` de enum global a modelo per-company.**
   - Crear modelo `Specialty(company, code, name, description)` con
     `(company, code)` unique.
   - Borrar el enum hardcoded en `accounts/models.py`.
   - Migración de datos: para cada company existente, seedear los 7
     trades existentes (MECHANICAL, ELECTRICAL, INSTRUMENTATION,
     HYDRAULIC, WELDING, CIVIL, GENERAL).
   - Para companies con profile FACILITY_MANAGEMENT, además
     seedear: HVAC, ELEVATOR, FIRE_SYSTEM, BMS, AUTOMATION,
     ELECTRICAL_LV, PLUMBING, GENERAL_BUILDING.
   - Migrar User.specialties M2M para que apunte a las nuevas filas
     seedeadas.

3. **Frontend `industryProfiles.ts`:** agregar entrada
   FACILITY_MANAGEMENT con módulos habilitados:
   `['predictive', 'inventory', 'reports', 'taxonomy', 'plans',
   'procedures', 'shutdowns']` (lubricación opcional, decidir con
   owner si shutdowns aparece o no — facility management de aeropuerto
   sí tiene mantenciones anuales tipo shutdown).

4. **Industry banner.** `INDUSTRY_BANNERS.FACILITY_MANAGEMENT` con
   labels, KPI targets típicos (uptime crítico, MTBF chillers,
   response time ascensores).

5. **i18n.** En `frontend/src/i18n/{es,en,pt}.json`:
   - `facility.title`: "Facility Management" / "Gestión de
     Instalaciones" / "Gestão de Instalações".
   - `facility.subtitle`, `.breakdown`, `.kpiTargets.*`.

6. **AI system prompt** en `maintenance/ai_service.py`:
   ```python
   elif profile == 'FACILITY_MANAGEMENT':
       prompt += """
       VOCABULARY: chiller, manejadora de aire (AHU), ascensor,
       generador, UPS, sistema contra incendio, BMS, BACnet,
       refrigerante, evaporador, condensador, torre de enfriamiento.
       NORMATIVAS: NCh Eléctrica 4/2003, SEC TE-1, NFPA 13/14/72,
       DGAC para sistemas críticos de aeropuerto, ASHRAE 62.1
       (calidad de aire interior).
       """
   ```

7. **Seed command `seed_airport_demo.py`.** Modelado en
   `seed_sanitaria_demo.py`. Contenido:
   - Company "Aeropuerto Demo Sur" con profile
     FACILITY_MANAGEMENT.
   - 1 división "Operaciones".
   - 4 áreas: "Sala de Máquinas", "Pista", "Terminal Pasajeros",
     "Servicios Auxiliares".
   - Equipos típicos: 2 chillers de 500 ton, 4 AHUs, 2 generadores
     diesel de 1MW, 2 ATS, 6 ascensores OTIS, 8 escaleras mecánicas,
     3 bombas contra incendio, sistema CCTV, BMS Siemens.
   - Specialties locales (por SystemCategory): HVAC, ELEVATOR,
     FIRE_SYSTEM, BMS, AUTOMATION.
   - Failure codes específicos por categoría (HVAC: low refrigerant,
     compressor failure, sensor drift; Elevator: governor trip,
     door fault).
   - Users: 1 superintendente, 2 supervisores (HVAC y eléctrico),
     8 técnicos.
   - Planes de mantenimiento típicos (chiller anual, AHU
     trimestral, generador bimestral, ascensor mensual).

#### Tests

- `test_facility_management_profile_enabled`: company creada con
  FACILITY_MANAGEMENT muestra módulos correctos.
- `test_specialty_per_company`: dos companies con profiles distintos
  tienen specialties distintas.
- `test_user_specialty_migration`: users existentes mantienen sus
  oficios después de la migración.
- `test_seed_airport_runs`: comando de seed corre sin errores.

#### Mini-commits sugeridos

```
feat(profile): 1.C.1 — agregar FACILITY_MANAGEMENT al enum
feat(specialty): 1.C.2 — Specialty per-company + migración datos
feat(specialty): 1.C.3 — seed de specialties por profile
feat(profile): 1.C.4 — frontend industryProfiles + banner + i18n
feat(profile): 1.C.5 — AI system prompt facility_management
feat(seed): 1.C.6 — seed_airport_demo command
```

---

### Bloque 1.D — Testing infrastructure (Playwright + CI)
**Esfuerzo estimado: 8-12h**

#### Tareas

1. **Instalar Playwright en frontend.**
   ```bash
   cd frontend
   npm install -D @playwright/test
   npx playwright install --with-deps chromium webkit firefox
   ```

2. **Configurar `frontend/playwright.config.ts`:**
   ```typescript
   import { defineConfig, devices } from '@playwright/test';

   export default defineConfig({
     testDir: './tests/e2e',
     fullyParallel: true,
     forbidOnly: !!process.env.CI,
     retries: process.env.CI ? 2 : 0,
     workers: process.env.CI ? 1 : undefined,
     reporter: 'html',
     use: {
       baseURL: process.env.E2E_BASE_URL || 'http://localhost:8080',
       trace: 'on-first-retry',
       screenshot: 'only-on-failure',
       video: 'retain-on-failure',
     },
     projects: [
       { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
       { name: 'webkit', use: { ...devices['Desktop Safari'] } },
       { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
       { name: 'mobile-chrome', use: { ...devices['Pixel 5'] } },
       { name: 'mobile-safari', use: { ...devices['iPhone 12'] } },
     ],
   });
   ```

3. **Helpers Quasar críticos** en
   `frontend/tests/e2e/helpers/quasar.ts`:
   ```typescript
   import { Page } from '@playwright/test';

   /**
    * Espera que un q-dialog termine de animar y esté listo para
    * interacción.
    */
   export async function waitForQDialog(page: Page) {
     await page.locator('.q-dialog').waitFor({ state: 'visible' });
     await page.waitForTimeout(300); // dialog transition
   }

   /**
    * Selecciona una opción en un q-select por su label visible.
    */
   export async function selectQOption(page: Page,
                                       selectTestId: string,
                                       optionLabel: string) {
     await page.locator(`[data-testid="${selectTestId}"]`).click();
     await page.locator('.q-menu').waitFor({ state: 'visible' });
     await page.locator(`.q-item:has-text("${optionLabel}")`).click();
   }

   /**
    * Espera que una q-table termine de renderizar todas las filas.
    */
   export async function waitForQTable(page: Page,
                                       tableTestId: string,
                                       expectedRows: number) {
     const table = page.locator(`[data-testid="${tableTestId}"]`);
     await table.waitFor({ state: 'visible' });
     await page.waitForFunction(
       ({ selector, count }) => {
         const rows = document.querySelectorAll(
           `${selector} tbody tr`);
         return rows.length === count;
       },
       { selector: `[data-testid="${tableTestId}"]`,
         count: expectedRows }
     );
   }
   ```

4. **Helper de auth** `tests/e2e/helpers/auth.ts`:
   ```typescript
   /**
    * Login programático que bypassea la pantalla de login.
    * Setea el JWT directamente en localStorage.
    */
   export async function loginAs(page: Page,
                                 username: string,
                                 password: string = 'DemoLocal2026!') {
     // POST a /api/auth/login/, recibe token, setea en localStorage
     const response = await page.request.post('/api/auth/login/', {
       data: { username, password },
     });
     const { access, refresh } = await response.json();
     await page.addInitScript(({ a, r }) => {
       localStorage.setItem('access_token', a);
       localStorage.setItem('refresh_token', r);
     }, { a: access, r: refresh });
   }
   ```

5. **Fixtures** `tests/e2e/fixtures/tenants.ts`:
   - Reset de DB antes de cada test (via management command).
   - Carga de seeds de los tres tenants demo.
   - Usuarios típicos por rol disponibles para uso en tests.

6. **GitHub Actions workflow** `.github/workflows/e2e.yml`:
   ```yaml
   name: E2E Tests
   on:
     pull_request:
       branches: ['refactor/phase-*', 'main']

   jobs:
     e2e:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@v4
         - name: Setup Python
           uses: actions/setup-python@v5
           with: { python-version: '3.11' }
         - name: Install backend
           run: |
             pip install -r requirements.txt
             python manage.py migrate
             python manage.py seed_demo_data
         - name: Run backend
           run: python manage.py runserver &
         - name: Setup Node
           uses: actions/setup-node@v4
           with: { node-version: '20' }
         - name: Install frontend
           run: |
             cd frontend
             npm ci
             npx playwright install --with-deps
         - name: Build frontend
           run: cd frontend && npm run build
         - name: Run frontend
           run: cd frontend && npm run preview &
         - name: Run E2E
           run: cd frontend && npx playwright test
         - name: Upload report
           if: always()
           uses: actions/upload-artifact@v4
           with:
             name: playwright-report
             path: frontend/playwright-report/
   ```

7. **Primeros 3 E2E** en `tests/e2e/phase-1/`:
   - `multi-role.spec.ts`: user con role primary SUPERVISOR +
     additional PLANNER ve sidebar combinado.
   - `multi-tenant-isolation.spec.ts`: user de tenant A intenta
     acceder a equipment de tenant B → 404.
   - `facility-tenant.spec.ts`: login en Aeropuerto Demo Sur
     muestra banner correcto + módulos correctos.

#### Mini-commits sugeridos

```
feat(test): 1.D.1 — instalar y configurar Playwright
feat(test): 1.D.2 — helpers Quasar + auth + fixtures
feat(ci): 1.D.3 — workflow E2E en CI
feat(test): 1.D.4 — primeros 3 E2E de Phase 1
```

---

## Cierre de Phase 1

### Tests obligatorios al cierre

```bash
# Backend completo (usa settings_test, sin necesidad de Redis ni Celery)
python manage.py test --keepdb --settings=sentinel_cmms.settings_test

# Frontend
cd frontend
npm run test
npm run typecheck
npx playwright test tests/e2e/phase-1/
```

**Nota sobre el comando de tests:** este proyecto tiene un settings
específico para testing en `sentinel_cmms/settings_test.py` que usa
`LocMemCache` y `CELERY_TASK_ALWAYS_EAGER=True` para correr sin
Redis ni broker Celery. La convención del proyecto es usar siempre
`--settings=sentinel_cmms.settings_test` salvo cuando se está
probando explícitamente la integración con Redis o Celery real.
Detalles en `docs/TESTING.md`.

Todo verde antes de declarar la phase cerrada.

### Documentos a generar

1. **`docs/smoke/SMOKE-PHASE-1.md`** — pruebas de smoke manual:
   1. Login con SUPERINTENDENT que tiene additional_role PLANNER
      → ver sidebar combinado.
   2. Login con tenant facility_management (Aeropuerto Demo Sur)
      → ver banner correcto + módulos correctos.
   3. Crear UserRoleMembership con valid_until = mañana → mañana
      el role ya no aparece en effective_roles.
   4. Endpoint `/api/v1/predictive-trends/?equipment_id=X` con UUID
      de otro tenant → 404 (verificable con curl + JWT).
   5. Crear Equipment en tenant A con code=BOMBA-001, crear
      Equipment en tenant B con mismo code → ambos creados sin
      conflicto.
   6. Cambiar SapConfiguration (ej. enabled=true) → entry en
      AuditLog visible.
   7. CI verde con E2E corriendo en headless.
   - Tiempo estimado del smoke completo: 25-30 minutos.
   - Criterio de "phase aprobada": todas las pruebas pasan + cero
     errores en consola browser.

2. **`docs/phase-reports/PHASE-1-REPORT.md`** — reporte de cierre
   con: bloques completados, hallazgos, fricciones encontradas,
   horas reales vs estimadas, decisiones de implementación tomadas,
   ADRs generados.

3. **ADRs en `docs/adr/`:**
   - ADR-001 Multi-rol shape (UserRoleMembership)
   - ADR-002 Specialty per-company

### Cuando cerrar

Cuando todo lo siguiente esté verdadero:

- [ ] Todos los mini-commits hechos con tests verdes.
- [ ] Suite Playwright Phase 1 verde en CI.
- [ ] `docs/smoke/SMOKE-PHASE-1.md` escrito con las pruebas.
- [ ] `docs/phase-reports/PHASE-1-REPORT.md` escrito.
- [ ] ADR-001 y ADR-002 escritos.
- [ ] Branch `refactor/phase-1-foundations` push'eada.
- [ ] CI verde sobre la branch.

Reporta al owner con el siguiente formato:

```
✅ Phase 1 — Foundations completa

Bloques cerrados:
- 1.A Seguridad y unique-code fix (Nh)
- 1.B Multi-rol con UserRoleMembership (Nh)
- 1.C facility_management profile + Specialty per-company (Nh)
- 1.D Testing infrastructure Playwright + CI (Nh)

Total: Nh reales (estimado 50-60h)

Tests:
- Backend: N/N passed
- Frontend unit: N/N passed
- E2E Phase 1: N/N passed
- CI: ✅

Archivos:
- Modelos nuevos: N
- Endpoints nuevos: N
- Tests nuevos: N
- ADRs: 001, 002

Smoke listo: docs/smoke/SMOKE-PHASE-1.md

Próximos pasos:
1. Ejecutar smoke manual.
2. Si verde, mergear refactor/phase-1-foundations → main.
3. Deploy a staging si aplica.
4. Abrir nueva sesión con PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md.
```

---

## Recordatorios finales

- **No tomes atajos.** Si te encontrás pensando "esto es feo pero lo
  arreglo después", parate. La regla del refactor es no quedar
  parchado. Si algo merece ser feo temporalmente, documentalo en un
  ADR como decisión consciente.
- **Tests primero.** Cada nuevo modelo, endpoint, componente lleva
  tests del nivel apropiado. Sin tests no hay merge.
- **Reportá progreso.** Al cerrar cada bloque grande (1.A, 1.B, 1.C,
  1.D), un mensaje compacto de progreso al owner. No esperés a
  cerrar la phase entera para reportar.
- **Pedí ayuda solo si el plan no cubre el caso.** Las 17 decisiones
  ya están tomadas. Si te encontrás con una decisión nueva que el
  plan no cubre, documentala como ADR y avanzá con la opción más
  conservadora; el owner la valida en el smoke.

Buena suerte. Phase 2 te espera al cerrar.
