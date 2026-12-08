# ADR-001 — Forma del modelo multi-rol

- **Estado:** Aceptado
- **Fecha:** 2026-05-03
- **Phase:** 1 — Foundations (Bloque 1.B)
- **Decisión cerrada del owner:** [docs/REFACTORING-PLAN.md §2 fila 1](../REFACTORING-PLAN.md)

## Contexto

Antes de Phase 1, `accounts.User` exponía un único campo `role`
(`User.Role` enum: `PLATFORM_ADMIN`, `SUPERINTENDENT`, `PLANNER`,
`SUPERVISOR`, `TECHNICIAN`, `VIEWER`). Eso colisiona con la realidad
operacional de los pilotos: un Supervisor frecuentemente cubre la
planificación cuando el Planner falta o está de turno opuesto, y un
Superintendent ocasionalmente revisa fixtures de Planner. Forzar un
único `role` lleva a una de estas tres soluciones malas:

1. Multi-cuenta (`maria.supervisor` y `maria.planner` separadas) — duplica
   identidad, fragmenta auditoría, rompe assignment.
2. Hierarchy stretch (otorgar PLANNER a quien debería ser SUPERVISOR
   "para que pueda planificar") — pierde semántica de rol primario y
   dispersa permisos.
3. Hardcode de excepciones por usuario en el código — deuda técnica
   crónica.

El refactor de Phase 1 introduce multi-rol como modelo de primera clase.

## Opciones consideradas

### A. Lista de roles (`User.roles = [...]`)
Migrar `User.role` (CharField) a un ArrayField/M2M de roles, sin
distinción primario vs adicional.

**Contras:**
- Pierde el concepto de "rol principal" — útil para reportes,
  scoring de planning, defaults de UI.
- Sin metadata por grant: no se puede saber quién otorgó un rol,
  cuándo, por qué, ni revocar con vigencia.
- Migración destructiva de un campo en uso desde fecha 0 → mucho
  riesgo en pilotos.

### B. Through model `UserRoleMembership` (elegida)
Mantener `User.role` como rol primario inmutable y agregar un modelo
separado `UserRoleMembership(user, role, granted_by, granted_at,
valid_from, valid_until, notes)` para roles adicionales. La unión
`{user.role} ∪ {m.role for m in active memberships}` se expone via
`User.effective_roles`. Permission classes y composables del frontend
checkean contra `effective_roles`, no contra `user.role`.

### C. Sistema de permisos granular (Django Guardian / per-object perms)
Reemplazar roles por permisos atómicos asignables.

**Contras:**
- Cambio de paradigma demasiado grande para Phase 1.
- Las permission classes existentes (`IsSupervisorOrAbove`, etc.)
  perderían sentido y habría que reescribir 100% del check de
  acceso.
- El modelo conceptual del producto vende "Superintendent /
  Supervisor / Planner / Technician" — los clientes piloto no
  piensan en términos de permisos atómicos.

## Decisión

**Opción B**, paralela a `UserDivisionMembership` (Sub-A.5 anterior),
para mantener simetría: ya existía un modelo análogo para multi-división
y multi-rol sigue exactamente el mismo shape. Esto reduce sorpresas para
quien ya entendió el patrón de divisions.

### Detalles de implementación

- `accounts.UserRoleMembership` ([accounts/models.py:189-254](../../accounts/models.py)).
- Constraint DB: `UniqueConstraint(fields=['user','role'], condition=Q(valid_until__isnull=True))`
  — un usuario no puede tener dos grants del mismo rol simultáneamente abiertos.
- `clean()` rechaza:
  - role primario igual al rol del grant (sería redundante con `User.role`).
  - `PLATFORM_ADMIN` como adicional (debe ser primario por diseño).
  - `valid_from > valid_until`.
- `is_active` es property: vence automáticamente sin tarea Celery.
- `User.effective_roles` es property cacheable a nivel de request
  (no se cachea en sesión: cada request recomputa con el estado actual de la DB).
- `User.has_effective_role(*roles)` es helper para callers fuera del
  request scope.
- Audit: registrado en `accounts/apps.py` via `register_audit_model(UserRoleMembership)`.
- Data migration `accounts.0008_userrolemembership_data` documenta que NO se
  inserta ninguna fila de bootstrap — el rol primario es siempre parte de
  `effective_roles` por la propiedad, no por una entry seedeada.
- Frontend: `usePermissions.ts` y `auth.ts` consumen `effective_roles`
  via el endpoint `/api/v1/auth/me/`; `MainLayout.vue` filtra el sidebar
  con `authStore.hasRole(...)` — corregido en commit 4f4a469 (era el
  último hardcoded check del frontend).

## Consecuencias

### Positivas
- María (Supervisor) puede ser nombrada Planner por 30 días con
  auditoría completa y revocación automática.
- El `User.role` primario sigue siendo single-source-of-truth para
  reportes ("supervisores activos del turno"), defaults de
  asignación y scoring de planning.
- Audit log captura el quién/cuándo/porqué de cada grant.
- Permission classes existentes (`IsPlannerOrAbove`, etc.) no
  cambian su firma — solo el helper interno pasa de `user.role` a
  `user.has_effective_role(...)`.

### Negativas
- Cada permission check ahora puede disparar 1 query extra
  (`UserRoleMembership.objects.filter(user=, valid_until__gte=today)`).
  Mitigación: `effective_roles` es property no-cacheada pero
  trivialmente cacheable a futuro si aparece N+1.
- Migración tuvo que tocar ~35 hardcoded role checks en backend +
  ~20 en frontend (commit 1.B.5 backend, 4f4a469 frontend) — cada
  uno potencialmente un punto donde la simetría se rompe si un dev
  futuro vuelve al patrón viejo.
- UI de admin (`/admin/users/<id>/memberships/`) es nueva y agrega
  complejidad al flujo de onboarding: hay que enseñar al
  Superintendent qué es un "grant adicional".

### Riesgos abiertos
- Si en Phase 2-5 aparece un caso donde el rol primario debe ser
  mutable (ej. ascenso de SUPERVISOR a SUPERINTENDENT permanente),
  hoy solo se puede hacer en admin Django. Es aceptable: la decisión
  consciente es no fomentar cambios de rol primario por su impacto
  en históricos.
- `PlatformAdmin` no puede otorgarse como adicional. Si en el futuro
  se necesita un usuario tenant-scoped que sea también platform admin
  temporal, este constraint hay que revisarlo.

## Referencias

- [accounts/models.py](../../accounts/models.py) — modelo + property.
- [core/permissions.py](../../core/permissions.py) — permission classes.
- [accounts/admin.py](../../accounts/admin.py) — admin Django.
- [accounts/tests.py](../../accounts/tests.py) clase `UserRoleMembershipTests`.
- [frontend/src/stores/auth.ts](../../frontend/src/stores/auth.ts) — `effectiveRoles`, `hasRole`.
- [frontend/tests/e2e/phase-1/multi-role.spec.ts](../../frontend/tests/e2e/phase-1/multi-role.spec.ts) — E2E.
