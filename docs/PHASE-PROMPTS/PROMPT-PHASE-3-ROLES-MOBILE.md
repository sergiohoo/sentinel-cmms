# PROMPT-PHASE-3-ROLES-MOBILE — Sentinel CMMS Refactor

> **Para Claude Code.** Phase 3 del refactor. 70-85 horas en 5
> bloques. Phase 1 y Phase 2 deben estar mergeadas a main.
>
> **Sesión nueva, contexto limpio.**

---

## Contexto

Phase 3 cierra los gaps de UX por rol identificados en la auditoría:
PLANNER y SUPERVISOR sin pantallas dedicadas, mobile supervisor
inexistente, wizard de OT en mobile, field mode para operarios
40-55 años. Esta phase es 100% UX: muchos cambios visuales, muchos
E2E nuevos, mucho test de usabilidad.

**Antes de hacer cualquier cosa:**
1. Verificar que main tiene Phase 1 y Phase 2 mergeadas y verdes.
2. Leer `docs/REFACTORING-PLAN.md` sección 7 (Phase 3) entera —
   cubre per-role landings (Bloques 3.A/3.B), mobile supervisor
   y wizard de ejecución (3.C/3.D), field mode (3.E). Push opt-in
   se trata en Phase 4 (decisión 9).
3. Leer los snapshots de Phase 1 y Phase 2 en
   `docs/phase-snapshots/` para conocer el estado del modelo y
   los flujos sobre los que se construye la nueva UX.

Crear rama: `refactor/phase-3-roles-mobile` desde main.

## Autonomía

Mismas reglas que Phase 1. Ver `PROMPT-PHASE-1-FOUNDATIONS.md`
sección "Autonomía y restricciones".

---

## Bloques

### Bloque 3.A — PlannerDashboard.vue
**Esfuerzo: 12-18h**

Pantalla nueva que responde "qué necesita atención hoy" desde
perspectiva de planificador.

#### Tareas

1. **Página `frontend/src/pages/dashboards/PlannerDashboard.vue`**
   con secciones:
   - **Plans coming due**: lista de MaintenancePlan con next_due en
     próximos 7 / 30 días. Cliqueable a calendario filtrado.
   - **Unscheduled WO count**: número grande + acción "Schedule
     all".
   - **Scheduling conflicts**: técnicos con >100% carga el día N.
   - **Available technicians today**: por especialidad, con
     buffer disponible.
   - **Last week summary**: scheduled vs executed (gap analysis).
   - **Quick actions row**: planificar semana, generar OTs
     preventivas pendientes, importar plan masivo.

2. **Endpoint `GET /api/v1/dashboards/planner/`** que agrega los
   datos. Permission: PlannerOrAbove.

3. **Router config:** route `/planner-dashboard` con
   `meta: { roles: ['PLANNER', 'SUPERINTENDENT', 'PLATFORM_ADMIN'] }`.
   Default landing para PLANNER.

4. **Composable `usePlannerData()`** con lógica de caching y
   refetch.

#### Tests

- E2E: login PLANNER → ve PlannerDashboard como landing.
- E2E: click en "Plans coming due" → navega a calendario filtrado.
- Backend: `test_planner_dashboard_endpoint_aggregates_correctly`.
- Backend: `test_planner_dashboard_filtered_by_division`.

#### Mini-commits

```
feat(planner): 3.A.1 — endpoint /dashboards/planner/
feat(planner): 3.A.2 — PlannerDashboard.vue + composable
feat(planner): 3.A.3 — routing y landing por rol
feat(planner): 3.A.4 — E2E tests para flujo PLANNER
```

### Bloque 3.A bis — Role-switcher con vista exclusiva
**Esfuerzo: 12-18h**

Resuelve el known issue de Phase 1 documentado en
[docs/known-issues/PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md):
un usuario con `effective_roles` múltiples (rol primario + grants
`UserRoleMembership` activos) ve los items del sidebar de todos los
roles, pero las páginas con vistas per-rol (DashboardPage, /planning)
resuelven al rol primario. Este bloque introduce el switch explícito
de rol activo en el header, persistente en `User.ui_preferences`.

**Spec completa de UX, datos, audit y tests:**
[docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md).
Antes de tocar código, **leer la spec entera**.

Dependencia de orden: este bloque debe **cerrar antes** de Bloque 3.B
(SupervisorDashboard rebuild) y posteriores que dependen de la
resolución per-rol activo. Es la base sobre la cual los dashboards
nuevos se montan.

#### Tareas (resumen — detalle en la spec)

1. **Backend** — `accounts.User.ui_preferences` JSONField (migración
   aditiva), endpoint `PATCH /api/v1/auth/me/preferences/` con
   validación contra `effective_roles`, audit log con action
   `ROLE_SWITCH`, propagación de `active_role` al
   `audit_context.thread_local` para que las entries existentes
   capturen "qué rol estaba activo".
2. **Frontend store** — `auth.activeRole` con init que respeta
   `backend > localStorage > primary`, `switchActiveRole()` con
   guard y persistencia, sync multi-tab via `storage` event.
3. **Componente** — `components/header/RoleSwitcher.vue` (chip +
   q-menu con icono y caption por grant), visible solo si
   `effective_roles.length > 1`. Banner indicador
   (`impersonation-stripe` 3 px) cuando el rol activo no es el
   primario.
4. **Sidebar y vistas per-rol** — `MainLayout.vue` filtra por
   `activeRole`, no por `effective_roles`. `DashboardPage.vue` y el
   route guard de `/planning` switchean por `activeRole`. Tras el
   switch, mantener URL si es accesible o redirect al landing del
   nuevo rol con notificación.
5. **i18n** — 3 keys nuevas (`roles.primary`, `roles.expiresOn`,
   `roles.switched`) en es/en/pt.

#### Tests

Resumen (detalle de cada test en la spec, sección 6):

- Backend `accounts/tests.py` clase `UIPreferencesTests`: 7 tests
  (validación, audit, fallback al vencer grant, /me/ payload, defense
  in depth contra PLATFORM_ADMIN escalation).
- Frontend Vitest: `stores/__tests__/auth.activeRole.spec.ts` (5),
  `components/header/__tests__/RoleSwitcher.spec.ts` (5).
- E2E Playwright `tests/e2e/phase-3/role-switcher.spec.ts` (7
  escenarios: visibilidad, sidebar, dashboard, redirect cuando URL
  no aplica, persistencia, multi-tab, fallback al vencer grant).
- Smoke manual: 5 pasos en `docs/smoke/SMOKE-PHASE-3.md`.

#### Mini-commits

```
feat(role-switch): 3.A-bis.1 — User.ui_preferences + endpoint /me/preferences/
feat(role-switch): 3.A-bis.2 — audit log ROLE_SWITCH + propagación a audit_context
feat(role-switch): 3.A-bis.3 — auth store activeRole + persistencia
feat(role-switch): 3.A-bis.4 — RoleSwitcher.vue + impersonation stripe
feat(role-switch): 3.A-bis.5 — MainLayout/sidebar/DashboardPage usan activeRole
feat(role-switch): 3.A-bis.6 — sync multi-tab + i18n
feat(role-switch): 3.A-bis.7 — E2E tests + smoke
```

### Bloque 3.B — SupervisorDashboard rebuild
**Esfuerzo: 18-28h**

Reconstruir alrededor de tres columnas semánticas.

#### Tareas

1. **Refactor de `SupervisorDashboard.vue`** con layout de 3
   columnas en desktop, 1 columna scrolleable en mobile:
   - **Today** — lista de técnicos con su asignación y status
     actual. Cada fila: avatar, nombre, especialidad, OT actual,
     progress, ETA. Click → drill-down al técnico.
   - **Decisions** — propuestas pendientes de aprobación + OTs
     blocked esperando supervisor. Cada item con CTA visible.
   - **Team Health** — per-tech compliance (% completion last
     week), skill snapshot (especialidad + certificaciones),
     workload trend.

2. **Endpoint `GET /api/v1/dashboards/supervisor/`** con tres
   sub-respuestas:
   ```json
   {
     "today": [...],
     "decisions": [...],
     "team_health": [...]
   }
   ```

3. **Responsive breakpoints:**
   - Desktop ≥1200px: 3 columnas lado a lado.
   - Tablet 768-1199px: 2 columnas (Today + Decisions; Team Health
     debajo).
   - Mobile <768px: 1 columna stacked, con tabs para
     Today/Decisions/TeamHealth.

4. **Auto-refresh** cada 60s con WebSocket fallback a polling.

#### Tests

- E2E: login SUPERVISOR → ve nueva dashboard con 3 columnas en
  desktop.
- E2E: viewport mobile → ve tabs.
- E2E: click en técnico de Today → drill-down funciona.
- E2E: click en propuesta de Decisions → ProposalReviewModal abre.
- Backend: aggregator endpoint con scoping correcto por division.

#### Mini-commits

```
feat(supervisor): 3.B.1 — endpoint /dashboards/supervisor/
feat(supervisor): 3.B.2 — layout 3-columnas desktop
feat(supervisor): 3.B.3 — responsive tablet + mobile con tabs
feat(supervisor): 3.B.4 — auto-refresh con WebSocket/polling
feat(supervisor): 3.B.5 — drill-downs por técnico y por decisión
feat(supervisor): 3.B.6 — E2E tests SUPERVISOR
```

### Bloque 3.C — Mobile supervisor view
**Esfuerzo: 18-28h**

Vista mobile-first dedicada (no responsive del desktop, sino
pantalla pensada para supervisor en planta con tablet/teléfono).

#### Tareas

1. **Página `frontend/src/pages/mobile/SupervisorMobilePage.vue`**:
   - Sticky header: filtro de fecha (hoy / mañana / semana) +
     filtro de división.
   - **"Mi equipo hoy"** — lista vertical de técnicos. Cada card:
     avatar grande, nombre, especialidad, status visual (verde =
     en OT activa, amarillo = idle, rojo = blocked).
   - **Shift roster** con bulk reassign (multi-select técnicos →
     reasignar todos a otro turno).
   - **Escalation queue** — OTs con problema visible.
   - **Quick actions**: tap técnico → bottom sheet con opciones:
     reasignar día, ver carga, llamar (tel: link).

2. **Routing:** `/m/supervisor` (prefijo `/m/` para mobile pages).
   Auto-redirect desde `/supervisor-dashboard` cuando viewport
   <768px y user es SUPERVISOR.

3. **Dependencias UX:**
   - Tipografía base 16px (no 14px del desktop).
   - Touch targets ≥48px.
   - Bottom navigation con 4 tabs principales (Equipo, Calendar,
     Decisions, Profile).

#### Tests

- E2E mobile (Pixel 5 emulation): login SUPERVISOR + viewport
  mobile → redirect a /m/supervisor.
- E2E: bulk reassign 3 técnicos en <60s.
- E2E: tap técnico → bottom sheet abre con opciones.
- Backend: endpoint mobile-specific que devuelve payload reducido.

#### Mini-commits

```
feat(mobile-sup): 3.C.1 — routing /m/supervisor + auto-redirect
feat(mobile-sup): 3.C.2 — SupervisorMobilePage layout principal
feat(mobile-sup): 3.C.3 — bulk reassign con multi-select
feat(mobile-sup): 3.C.4 — bottom sheet con acciones por técnico
feat(mobile-sup): 3.C.5 — escalation queue
feat(mobile-sup): 3.C.6 — E2E tests mobile supervisor
```

### Bloque 3.D — Wizard de ejecución OT en mobile
**Esfuerzo: 12-18h**

Modo wizard step-by-step en `ChecklistExecutor` para reemplazar el
modo lista actual en mobile.

#### Tareas

1. **Toggle de modo de ejecución** en
   `ChecklistExecutor.vue`:
   - Modo "lista" (actual) — todos los pasos visibles, técnico
     navega scrolling.
   - Modo "wizard" (nuevo) — un paso por pantalla, navegación
     adelante/atrás con indicador de progreso.
   - Default: wizard en mobile, lista en desktop. Toggle disponible
     en ambos.

2. **Componente `ChecklistStepView.vue`** con renders específicos
   por step_type:
   - **MEASUREMENT/TORQUE**: input numérico grande con unit
     visible, validación de rango, indicador WARNING/CRITICAL.
   - **PHOTO**: cámara fullscreen + preview + retake.
   - **SIGNATURE**: canvas de firma fullscreen + clear + accept.
   - **CHECKBOX**: toggle grande con label.
   - **SELECT**: q-select fullscreen con opciones grandes.

3. **Navegación:**
   - Botón "Siguiente" disabled hasta completar paso.
   - Botón "Anterior" siempre disponible (preserva valores).
   - Indicador de progreso: "Paso N de M" + barra visual.
   - Botón "Pausar" siempre disponible (auto-save y vuelve a OT
     list).

4. **Auto-save por paso** en localStorage + sync engine.

#### Tests

- E2E: técnico ejecuta OT con 8 pasos en wizard → todos los
  valores persistidos.
- E2E: técnico pausa en paso 4 → vuelve más tarde → reanuda en
  paso 4 con valores anteriores intactos.
- E2E: paso MEASUREMENT con valor fuera de rango → muestra warning
  pero permite continuar.
- E2E: paso obligatorio sin completar → botón Siguiente disabled.

#### Mini-commits

```
feat(wizard): 3.D.1 — toggle modo wizard/lista en ChecklistExecutor
feat(wizard): 3.D.2 — ChecklistStepView por step_type
feat(wizard): 3.D.3 — navegación adelante/atrás + progreso
feat(wizard): 3.D.4 — auto-save por paso
feat(wizard): 3.D.5 — E2E tests wizard mobile
```

### Bloque 3.E — Field mode + ScadaIngestionToken UI
**Esfuerzo: 10-16h**

#### Tareas

1. **Toggle "Field mode"** en user preferences (UserPreferences
   model, agregar campo `field_mode_enabled`):
   - Tipografía base 18px (vs 14px default).
   - Touch targets 56px.
   - Contraste alto (color-scheme adjustment).
   - Iconos 32px (vs 24px default).

2. **CSS variables condicionales** en
   `frontend/src/css/field-mode.scss`:
   ```scss
   .field-mode {
     --typography-base: 18px;
     --touch-target: 56px;
     --icon-base: 32px;
     --color-text: #000;
     --color-bg: #fff;
   }
   ```
   Body class toggled by field_mode_enabled.

3. **Toggle UI:** En `UserSettingsPage.vue`, sección
   "Accesibilidad", toggle con preview en vivo.

4. **UI de ScadaIngestionToken** en
   `frontend/src/pages/settings/integrations/ScadaTokensPage.vue`:
   - Lista de tokens activos: name, last_used, created_by.
   - Botón "Crear token" con form (name, description).
   - Acción "Rotar" — genera token nuevo, marca anterior como
     deprecated, mantiene activo por 24h para transición.
   - Acción "Revocar" — desactiva inmediato.
   - Token plaintext mostrado UNA SOLA VEZ tras crear (con copy
     button).

5. **Endpoints:**
   - `GET /api/v1/scada/tokens/` (list).
   - `POST /api/v1/scada/tokens/` (create).
   - `POST /api/v1/scada/tokens/<id>/rotate/`.
   - `DELETE /api/v1/scada/tokens/<id>/` (revoke).
   Permissions: SUPERINTENDENT o PLATFORM_ADMIN.

#### Tests

- E2E: enable field_mode → tipografía y targets visiblemente más
  grandes.
- E2E: crear ScadaToken → ver plaintext una vez → cerrar dialog →
  intentar volver a ver plaintext → no disponible.
- E2E: rotar token → token viejo sigue activo 24h, nuevo activo.
- Backend: tests de cada endpoint con permissions correctos.

#### Mini-commits

```
feat(field-mode): 3.E.1 — toggle en UserPreferences
feat(field-mode): 3.E.2 — CSS variables + body class
feat(field-mode): 3.E.3 — UI toggle en UserSettingsPage
feat(scada-tokens): 3.E.4 — endpoints + ViewSet
feat(scada-tokens): 3.E.5 — UI ScadaTokensPage
feat(scada-tokens): 3.E.6 — E2E tests
```

---

## Cierre de Phase 3

### Tests obligatorios

```bash
python manage.py test --keepdb --settings=sentinel_cmms.settings_test
cd frontend && npm run test && npm run typecheck
cd frontend && npx playwright test tests/e2e/phase-3/
```

**Nota:** usar siempre `--settings=sentinel_cmms.settings_test`
para correr tests sin Redis ni Celery (ver `docs/TESTING.md`).

### Smoke `docs/smoke/SMOKE-PHASE-3.md`

10-12 pruebas. Las críticas:

1. Login PLANNER → ve PlannerDashboard como landing por default.
2. Login SUPERVISOR desktop → ve dashboard 3-columnas.
3. Login SUPERVISOR mobile → redirect a /m/supervisor.
4. Bulk reassign 3 técnicos en mobile → completado en <60 segundos.
5. Técnico ejecuta OT con wizard step-by-step → todos los valores
   persistidos al cerrar.
6. Pausar wizard a mitad → reanudar → valores intactos.
7. Activar field mode → tipografía visiblemente más grande.
8. Crear ScadaIngestionToken → plaintext visible una vez → copiar.
9. Rotar token → ambos activos 24h.
10. **Role-switcher**: TECHNICIAN con grant SUPERVISOR cambia el rol
    activo en el header → sidebar y dashboard se rerenderean como
    SUPERVISOR. Refresh persiste el rol activo. AuditLog de la OT
    creada en estado SUPERVISOR muestra `context.active_role`.

### ADRs

- ADR-008 Per-role landing experience
- ADR-009 Mobile-first supervisor view
- ADR-010 Role-switcher con vista exclusiva (referencia
  [docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md))
