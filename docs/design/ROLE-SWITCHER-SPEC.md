# Role-switcher con vista exclusiva — Spec de UX y técnica

- **Estado:** Aceptado para Phase 3 (Bloque 3.A bis).
- **Fecha:** 2026-05-04.
- **Driver:** [docs/known-issues/PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md).
- **Estimación:** 12–18 h.

## 1. Objetivo

Resolver la colisión "qué vista renderizo" cuando un usuario tiene
`effective_roles` con más de un rol (rol primario + grants
`UserRoleMembership` activos). El usuario opera con **un rol
activo a la vez**, lo cambia en el header, y toda la UI
(sidebar + dashboard + permisos visibles + landing) se rerenderea
como si solo tuviera ese rol.

El backend sigue evaluando contra `effective_roles` — el switcher
es **puramente UX**: filtra qué de los permisos efectivos se
expone como activo en este momento.

## 2. Modelo conceptual

```
User.role                 = "TECHNICIAN"      (primario, inmutable salvo Django admin)
User.effective_roles      = {TECHNICIAN, SUPERVISOR}  (primario ∪ grants activos)
User.preferences.active_role = "SUPERVISOR"   (selección del usuario, persistente)

Frontend "active role"    = User.preferences.active_role  o user.role  si no seteó
```

- **active_role** ∈ effective_roles. Si el grant que lo soportaba
  vence o se revoca, el sistema cae al rol primario.
- **active_role no es un nuevo permiso** — solo decide qué subset de
  permisos efectivos se "muestra" como contexto activo. Las
  permission classes del backend siguen evaluando con el set
  completo.
- **No multiplica peticiones**: la decisión "qué vista mostrar" es
  cliente-side, sin un nuevo header HTTP.

## 3. UX

### 3.1 Cuándo aparece el selector

```
caso A — usuario sin grants:
   effective_roles = {USER.role}       → no hay selector. UI igual a Phase 1.

caso B — usuario con 1+ grants activos:
   effective_roles ⊃ {USER.role}       → selector visible permanentemente.

caso C — PLATFORM_ADMIN:
   no aplica (panel de plataforma sin contexto tenant).
```

### 3.2 Ubicación y forma del selector

Header, a la izquierda del menú de usuario (`q-btn` con icon
`person`). En desktop, expandido como chip con label legible. En
mobile, ícono compacto que abre el dropdown al tap.

```
Desktop (1280×):
┌───────────────────────────────────────────────────────────────────┐
│ Sentinel CMMS               [QR] [sync] [translate] [TÉCNICO ▼] [👤]│
└───────────────────────────────────────────────────────────────────┘
                                             ↑
                                  Activo como: TÉCNICO  ▼
                                  ┌──────────────────────────┐
                                  │  ● Técnico (primario)    │
                                  │    Supervisor            │
                                  │    Planificador (vence   │
                                  │       2026-06-04)        │
                                  └──────────────────────────┘

Mobile (390×):
┌────────────────────────────────────┐
│ ☰  Sentinel CMMS    [👤▼SUP] [...] │
└────────────────────────────────────┘
```

### 3.3 Indicador del rol activo

Cuando el rol activo es **distinto** del primario, agregar:

- Banda fina horizontal bajo el header (~3 px) coloreada
  según el rol activo (mismo mapping que la paleta de avatars).
- Tooltip al hover sobre el chip: "Operando como Supervisor —
  rol primario: Técnico".
- En la página de detalle de cada acción (ej. "Crear OT"), un
  caption gris en la sección de meta del formulario:
  `Acción registrada como Supervisor (rol primario: Técnico)`.

### 3.4 Cambio de rol — comportamiento

Al cambiar de rol activo:

1. Guardado optimista en `User.preferences.active_role` (PATCH
   `/api/v1/auth/me/preferences/`).
2. Sidebar se rerenderea con los items del nuevo `active_role`
   (filtro `nav.roles.includes(activeRole)`, no `effective_roles`).
3. Si la URL actual está accesible para `active_role` →
   se queda en la URL pero la vista cambia (ej. `/dashboard`
   pasa de TechnicianDashboard a SupervisorDashboard).
4. Si la URL actual **no** está accesible → redirige al
   `landingRouteFor(active_role)`. Mostrar `q-notify` informativo:
   "Cambiaste a rol X — te llevamos al panel de X".

### 3.5 Casos edge

| Caso | Comportamiento |
|---|---|
| Grant vence mientras el switcher tiene ese rol activo | Al próximo `/me/` (ya sea por refresh o intervalo de auth refresh), `active_role` se valida contra `effective_roles`; si no está, se cae a `user.role` y se notifica al usuario. |
| Refresh del browser | `active_role` viene en `/me/` desde user preferences. UI arranca ya con el rol activo correcto. |
| Multi-tab | Cada tab guarda su `active_role` en localStorage al cambiar. Al cambiar en una tab, se emite un `storage` event; las otras tabs reaccionan y se sincronizan al nuevo rol activo. |
| Login | Si `user.preferences.active_role` existe y está en `effective_roles`, lo usa. Si no, usa `user.role`. |
| Cambio de URL dentro de la misma sesión | El `active_role` no cambia automáticamente — solo el usuario lo cambia explícitamente desde el switcher. |
| `User.role` cambia (Django admin) | Próximo refresh de `/me/`: si el nuevo `user.role` está en `effective_roles`, no afecta `active_role`. Si la mutación implicó borrar grants y `active_role` ya no es válido, fallback a `user.role`. |
| Logout | Limpiar `active_role` del localStorage (no del backend — la preferencia persiste para el próximo login). |

## 4. Datos y persistencia

### 4.1 Modelo backend

Nuevo campo en `User` (preferencia, no rol):

```python
# accounts/models.py — User
ui_preferences = models.JSONField(default=dict, blank=True)
# {
#   "active_role": "SUPERVISOR",
#   "locale": "es",
#   ... (otros prefs UI futuros)
# }
```

JSONField en lugar de tabla aparte porque son user prefs UI sin
queries cross-user. Llave `active_role` opcional — si falta, usa
`User.role`.

Validación al setearlo:

- Backend: serializer write rechaza valor que no esté en
  `instance.effective_roles` o que sea PLATFORM_ADMIN cuando el
  usuario no es PLATFORM_ADMIN.
- Frontend: el dropdown solo lista valores válidos.

### 4.2 Endpoint

`PATCH /api/v1/auth/me/preferences/`:

```jsonc
// Request:
{ "active_role": "SUPERVISOR" }

// Response 200:
{ "active_role": "SUPERVISOR", "applied_at": "2026-06-15T14:23:00Z" }

// Response 400 si no está en effective_roles:
{ "detail": "Rol no incluido en tus permisos efectivos." }
```

`GET /api/v1/auth/me/` extiende su payload con
`ui_preferences: { active_role: "SUPERVISOR" }`.

### 4.3 Audit log

`accounts.User.ui_preferences` **no** se registra en
`register_audit_model(User)` por flooding (cada cambio de locale
escribiría una entry). En su lugar, el endpoint `PATCH
/me/preferences/` emite `core.audit.log_change` solo cuando cambia
`active_role`:

```python
core.audit.log_change(
    user, action='ROLE_SWITCH',
    changes={'active_role': {'from': prev, 'to': new}},
)
```

`AuditLog.action` extiende su enum con `ROLE_SWITCH`. El display de
audit log en admin agrupa los `ROLE_SWITCH` y muestra "operó como X
durante T minutos" calculado del siguiente switch o login.

### 4.4 Inclusión del rol activo en otras audit entries

Las audit entries existentes (`UPDATE`, `CREATE`, `DELETE`) ya
capturan `user_id`. Para que el reporte sepa "qué rol estaba
activo en el momento", agregar al middleware
`core.audit.thread_local`:

```python
audit_context.set('active_role', request.user.ui_preferences.get(
    'active_role', request.user.role,
))
```

`AuditLog.context` (ya existente como JSONField) recibe `active_role`.
Sin migración nueva — solo populación.

## 5. Frontend — diseño técnico

### 5.1 Store

`stores/auth.ts` agrega:

```typescript
const activeRole = ref<UserRole | null>(null)

const initActiveRole = () => {
  // 1) leer del localStorage (más rápido)
  const cached = localStorage.getItem('active_role') as UserRole | null
  // 2) consolidar con user.preferences.active_role del /me/
  const fromBackend = user.value?.ui_preferences?.active_role
  const candidate = fromBackend ?? cached ?? user.value?.role ?? null
  if (candidate && effectiveRoles.value.includes(candidate)) {
    activeRole.value = candidate
  } else {
    activeRole.value = user.value?.role ?? null
  }
}

const switchActiveRole = async (role: UserRole) => {
  if (!effectiveRoles.value.includes(role)) {
    throw new Error('Rol no permitido')
  }
  activeRole.value = role
  localStorage.setItem('active_role', role)
  await authApi.patchPreferences({ active_role: role })
}
```

### 5.2 Composable

`useActiveRole()` deja a los componentes leer el rol activo sin
acoplarse al store entero:

```typescript
export function useActiveRole() {
  const auth = useAuthStore()
  const isMultiRole = computed(() => auth.effectiveRoles.length > 1)
  const activeRole = computed(() => auth.activeRole)
  const isImpersonating = computed(() =>
    !!activeRole.value && activeRole.value !== auth.user?.role,
  )
  return { isMultiRole, activeRole, isImpersonating, switchActiveRole: auth.switchActiveRole }
}
```

### 5.3 Sidebar

`MainLayout.vue` filtra `TENANT_NAV` por `activeRole` (no por
`effective_roles`). Pierde "ítems de otros roles efectivos" — los
recupera al cambiar el rol activo en el switcher.

### 5.4 Resolución de vista per-rol

`DashboardPage.vue`:

```typescript
const dashboardComponent = computed(() => {
  switch (auth.activeRole) {
    case 'SUPERINTENDENT': return SuperintendentDashboard
    case 'SUPERVISOR': return SupervisorDashboard
    case 'PLANNER': return PlannerDashboard           // nuevo en 3.A
    case 'TECHNICIAN': return TechnicianDashboard
    default: return SupervisorDashboard
  }
})
```

Mismo cambio en el route guard de `router/index.ts:410`:

```typescript
if (to.name === 'planning' && auth.activeRole === 'TECHNICIAN') {
  return { name: 'planning-mobile' }
}
```

### 5.5 Componente switcher

`components/header/RoleSwitcher.vue`:

```vue
<template>
  <q-btn
    v-if="isMultiRole"
    flat dense
    :ripple="false"
    class="role-switcher q-px-sm"
    data-testid="role-switcher"
  >
    <q-chip dense :class="['role-chip', activeRoleClass]">
      <q-icon :name="activeRoleIcon" size="16px" class="q-mr-xs" />
      {{ t(`roles.${activeRole}`) }}
    </q-chip>
    <q-icon name="expand_more" size="14px" />
    <q-menu data-testid="role-switcher-menu">
      <q-list>
        <q-item
          v-for="r in effectiveRoles"
          :key="r"
          clickable v-close-popup
          :active="r === activeRole"
          @click="select(r)"
        >
          <q-item-section avatar>
            <q-icon :name="iconFor(r)" />
          </q-item-section>
          <q-item-section>
            <q-item-label>{{ t(`roles.${r}`) }}</q-item-label>
            <q-item-label v-if="r === user.role" caption>
              {{ t('roles.primary') }}
            </q-item-label>
            <q-item-label v-else-if="grantExpiry(r)" caption>
              {{ t('roles.expiresOn', { date: grantExpiry(r) }) }}
            </q-item-label>
          </q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
</template>
```

### 5.6 Banner indicador de impersonation

```vue
<!-- MainLayout.vue, justo debajo del q-header -->
<div
  v-if="isImpersonating"
  class="impersonation-stripe"
  :style="{ background: roleColor(activeRole) }"
  data-testid="impersonation-stripe"
/>
```

3 px de altura, color full-width, sin texto. El chip del switcher ya
dice cuál es el rol; este es solo recordatorio periférico.

## 6. Tests requeridos

### 6.1 Backend

Crear en `accounts/tests.py` clase `UIPreferencesTests`:

- `test_patch_preferences_active_role_in_effective_roles_ok`:
  Supervisor con grant Planner → PATCH `active_role=PLANNER` → 200,
  el backend persiste.
- `test_patch_preferences_active_role_not_in_effective_roles_400`:
  Supervisor sin grants → PATCH `active_role=PLANNER` → 400 con
  detail apropiado.
- `test_patch_preferences_active_role_platform_admin_blocked`: User
  no-PLATFORM_ADMIN no puede setear active_role=PLATFORM_ADMIN
  aunque ese rol estuviese en su effective_roles (defense in depth).
- `test_role_switch_emits_audit_entry`: PATCH dispara
  `core.audit.log_change` con action ROLE_SWITCH y diff correcto.
- `test_audit_context_includes_active_role_during_request`: dentro
  de un POST `/work-orders/` con `active_role=SUPERVISOR`, la entry
  AuditLog generada por el create incluye
  `context['active_role'] == 'SUPERVISOR'`.
- `test_grant_expiry_clears_active_role`: usuario con
  active_role=PLANNER y el grant vence → próximo `/me/` devuelve
  active_role=user.role (fallback).
- `test_me_endpoint_includes_ui_preferences`: respuesta de
  `/api/v1/auth/me/` tiene la llave `ui_preferences.active_role`.

### 6.2 Frontend unit (Vitest)

`stores/__tests__/auth.activeRole.spec.ts`:

- `initActiveRole respeta backend > localStorage > primary`.
- `initActiveRole cae a primary si el cached no está en effective_roles`.
- `switchActiveRole rechaza si no está en effective_roles`.
- `switchActiveRole persiste en localStorage y llama al endpoint`.
- `effective_roles cambia → activeRole se valida y cae a primary si invalida`.

`components/header/__tests__/RoleSwitcher.spec.ts`:

- `no se renderiza si effective_roles tiene solo el primario`.
- `lista todos los effective_roles ordenados por (primary first → grants)`.
- `marca el primary con caption`.
- `muestra fecha de vencimiento del grant si existe`.
- `click selecciona y cierra el menú`.

### 6.3 E2E (Playwright)

En `frontend/tests/e2e/phase-3/role-switcher.spec.ts`:

- `multi-rol con grant SUPERVISOR — switcher visible y permite cambiar`.
- `cambio a Supervisor → sidebar se reduce a items de Supervisor (sin Cuadrillas, sin Planificador-only)`.
- `cambio a Supervisor → /dashboard renderea SupervisorDashboard`.
- `cambio a Supervisor → si estaba en /crew (sin permiso de Supervisor) redirige al landing y notifica`.
- `recargar página persiste el rol activo via /me/`.
- `multi-tab: cambio de rol en tab A propaga a tab B en <2s`.
- `grant vence (mock backend) → switcher cae a primary y muestra notification`.

### 6.4 Smoke manual (Phase 3 SMOKE doc)

- Login con `tecnico1.ccp` (TECHNICIAN + grant SUPERVISOR) → ver
  switcher.
- Cambiar a SUPERVISOR → sidebar muestra solo items de SUPERVISOR;
  /dashboard muestra SupervisorDashboard.
- Volver a TECHNICIAN → vuelve la vista original.
- Cerrar sesión y volver a entrar → arranca en el rol que dejó
  activo.
- Crear una OT estando en SUPERVISOR → el AuditLog correspondiente
  muestra `context.active_role = "SUPERVISOR"`.

## 7. Migración / rollout

1. Migración aditiva: `User.ui_preferences` JSONField default `{}`.
   Sin data migration — usuarios existentes arrancan con dict vacío;
   el frontend cae a `user.role` como antes.
2. Endpoint `PATCH /me/preferences/` y campo en `me/` agregados sin
   romper clientes legacy (responden el campo extra; los clientes
   viejos lo ignoran).
3. UI: switcher solo aparece si `effective_roles.length > 1`. Tenants
   sin grants en producción no ven cambio en el header.
4. Documentar en el manual de usuario (Phase 5) cómo usar el
   switcher.

## 8. No-objetivos

- **No** es impersonation cross-user (un usuario no puede ver el
  sistema "como" otro usuario; solo cambia su propio contexto de rol
  efectivo).
- **No** introduce un sistema de permisos atómicos (`Django Guardian`,
  per-object) — sigue siendo el modelo de roles existente.
- **No** permite operar como dos roles a la vez en la misma sesión
  (decisión de simplicidad UX).
- **No** afecta los reportes/scoring que usan `User.role` primario:
  el rol primario sigue siendo single-source-of-truth para
  agregaciones cross-tenant.

## 9. Referencias

- [docs/known-issues/PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md)
- [docs/adr/ADR-001-multi-rol-shape.md](../adr/ADR-001-multi-rol-shape.md)
- [docs/PHASE-PROMPTS/PROMPT-PHASE-3-ROLES-MOBILE.md](../PHASE-PROMPTS/PROMPT-PHASE-3-ROLES-MOBILE.md)
  Bloque 3.A bis.
- [accounts/models.py — UserRoleMembership + User](../../accounts/models.py)
- [frontend/src/stores/auth.ts](../../frontend/src/stores/auth.ts)
