# PHASE-1 known issue — Role collision en vistas per-rol

- **Detectado:** 2026-05-04, durante Prueba 3 del smoke de Phase 1.
- **Severidad:** UX (no es bug de seguridad ni leak de datos).
- **Resolución prevista:** Phase 3, Bloque 3.A bis (role-switcher).
- **Spec:** [docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md).

## Problema

Phase 1 introdujo `UserRoleMembership` (multi-rol) y migró las
permission classes + sidebar + route guard a usar `effective_roles`.
Eso permite que, por ejemplo, un usuario con rol primario
TECHNICIAN y un grant SUPERVISOR activo pueda:

- Ver en el sidebar items que solo aparecen para SUPERVISOR+
  (Procedimientos, Reportes, Planificación).
- Pasar el route guard al navegar a esas rutas.
- Ejecutar acciones del backend cuya permission class checkea
  contra `effective_roles`.

Pero algunas páginas resuelven la **vista renderizada** (no el
permiso) por **rol primario**, no por rol activo seleccionado:

- [DashboardPage.vue](../../frontend/src/pages/dashboard/DashboardPage.vue)
  switchea entre `SuperintendentDashboard`, `SupervisorDashboard` y
  `TechnicianDashboard` con `switch (authStore.userRole)`.
- [router/index.ts](../../frontend/src/router/index.ts) línea ~410
  redirige `to.name === 'planning' && role === 'TECHNICIAN'` a
  `planning-mobile` (la My Day del técnico). Si el TECHNICIAN tiene
  grant SUPERVISOR, igual termina en la mobile y no en
  `PlanningPage`.

### Ejemplo concreto

`tecnico1.ccp` (rol primario TECHNICIAN) recibe un grant SUPERVISOR
activo (vía `UserRoleMembership` con `valid_until` en 30 días).

| Item del sidebar | Aparece | Click navega a | Vista que se renderiza |
|---|---|---|---|
| Panel de Control | ✓ | `/dashboard` | TechnicianDashboard ❌ (esperaba poder switchear a SupervisorDashboard) |
| Planificación | ✓ | `/planning` | redirigido a `/planning/m` (My Day) ❌ |
| Equipos | ✓ | `/equipment` | EquipmentList ✓ (no es per-rol) |
| Procedimientos | ✓ | `/maintenance/procedures` | ProcedureList ✓ |
| Reportes | ✓ | `/reports` | ReportsPage ✓ |

Las páginas marcadas ❌ son las que tienen variantes per-rol y se
resuelven por rol primario. Las marcadas ✓ no tienen vistas
distintas por rol — solo cambia qué acciones puede tomar el usuario,
y eso ya respeta `effective_roles`.

## Por qué no es un bug de seguridad

- No hay leak de datos cross-tenant ni cross-division.
- No se eleva el permiso del backend: las permission classes
  consultan `effective_roles`, así que un TECHNICIAN sin grant
  SUPERVISOR sigue siendo rechazado igual.
- Solo se "atasca" la vista en el rol primario cuando hay variantes.

## Comportamiento actual exacto

Páginas con resolución per-rol hoy:

| Ruta | Resolución | Donde |
|---|---|---|
| `/dashboard` | switch(userRole) | `pages/dashboard/DashboardPage.vue` |
| `/planning` | redirect TECHNICIAN → `/planning/m` | `router/index.ts:410` |

Páginas con permisos diferenciados pero **sin** variantes de vista
(funcionan correctamente con grants):

- `/equipment`, `/work-orders`, `/maintenance/*`, `/reports`,
  `/inventory`, `/predictive`, `/lubrication`, `/shutdowns`,
  `/history/*`, `/settings/*`, `/team`, `/shifts`, `/crew`.

## Workaround temporal

**No hay un workaround completo en Phase 1.** Las opciones son:

1. **Acceso directo por URL a la variante deseada** *cuando exista*:
   en este momento solo `/planning` (desktop) y `/planning/m` (mobile)
   son rutas hermanas. Un TECHNICIAN con grant SUPERVISOR puede
   intentar `/planning` directamente, pero el guard del router
   forzará `/planning/m`. Para Phase 1 no hay forma de llegar a la
   PlanningPage desktop como TECHNICIAN con grant SUPERVISOR sin
   modificar el router.
2. **Para acciones que no requieren variante de vista** (la gran
   mayoría — equipos, OTs, procedimientos, reportes, etc.): el
   sidebar lleva al usuario al destino correcto y los permisos
   funcionan por `effective_roles`. No hay problema.
3. **Modificar `User.role` primario** desde Django admin para
   usuarios que en la práctica trabajan más como rol secundario.
   No es workaround real — pierde la semántica del rol primario y
   afecta scoring/reportes.

## Impacto operacional en pilotos

Los tres pilotos confirmados (Minera Andina Demo, Aguas del Valle Demo, Demo Sur
Sur) **no usan grants en pre-producción**. Los grants se introducen
recién al onboarding del piloto cuando se nombra a alguien
"supervisor cubriendo planificación" durante un turno. Hasta Phase 3
los pilotos pueden:

- Operar con rol primario solo (sin grants) — sin colisiones.
- Crear grants de SUPERINTENDENT a un Supervisor: SUPERINTENDENT no
  tiene variante de vista de baja; las vistas relevantes
  (Reports/Planning) se ven correctamente al primary role
  SUPERVISOR.
- **Evitar** dar grants TECHNICIAN → SUPERVISOR/PLANNER hasta Phase
  3 (es justamente la combinación afectada por la colisión).

## Resolución

Phase 3 introduce un **role-switcher con vista exclusiva**: el
usuario elige en el header qué rol está activo, y la UI completa
(sidebar + dashboard component + route guard + audit log) se
rerendea como si solo tuviera ese rol. Spec completa en
[docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md).

Bloque dedicado: **3.A bis — Role-switcher con vista exclusiva**
(12-18h estimadas), antes de los rebuild de PlannerDashboard /
SupervisorDashboard que dependen del switch para que el usuario
pueda alternar entre vistas.

## Referencias

- [accounts/models.py — UserRoleMembership](../../accounts/models.py)
- [frontend/src/router/index.ts](../../frontend/src/router/index.ts)
- [frontend/src/pages/dashboard/DashboardPage.vue](../../frontend/src/pages/dashboard/DashboardPage.vue)
- [docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md)
- [docs/PHASE-PROMPTS/PROMPT-PHASE-3-ROLES-MOBILE.md](../PHASE-PROMPTS/PROMPT-PHASE-3-ROLES-MOBILE.md) Bloque 3.A bis
