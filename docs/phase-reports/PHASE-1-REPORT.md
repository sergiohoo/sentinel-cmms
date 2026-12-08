# PHASE-1 REPORT — Foundations

- **Rama:** `refactor/phase-1-foundations`
- **Cierre:** 2026-05-03
- **Owner:** Sergio Ortiz Ojeda
- **Ejecución:** Claude Code
- **Estimado:** 50–60 h
- **Real:** 1 sesión continua de ejecución autónoma, ~22 commits sobre `main`

---

## Bloques cerrados

### 1.A — Seguridad y unique-code fix
**Estimado:** 6–8 h. **Resultado:** ✅ cerrado.

Mini-commits:

| Commit | Mensaje |
|--------|---------|
| `fe75dda` | feat(security): 1.A.1 — HasCompanyAccess en predictive endpoints (5) |
| `bf0db10` | feat(security): 1.A.2 — HasCompanyAccess en lubrication + accounts (9) |
| `4701c88` | feat(multi-tenant): 1.A.3 — unique_together (scope, code) en 5 modelos |
| `828620a` | feat(audit): 1.A.4 — registrar SapConfiguration en audit log |

Cambios cubiertos:
- 14 endpoints flaggeados por la auditoría migrados a
  `HasCompanyAccess` con queryset scoping explícito.
- `predictive_trends_view` con guard explícito Equipment-by-company
  (riesgo HIGH cross-tenant cerrado).
- 5 modelos con `code` globalmente único migrados a unique-per-tenant
  (`MaintenancePlan`, `LubricationPoint`, `MaintenanceProcedure`,
  `Component`, `FailureCode`/`CauseCode` — los 7 listados en la
  auditoría reducidos a los 5 que efectivamente tenían `unique=True`
  global; los otros 2 ya estaban scoped).
- `SapConfiguration` registrado en core.audit.

### 1.B — Multi-rol con UserRoleMembership
**Estimado:** 25–32 h. **Resultado:** ✅ cerrado.

Mini-commits:

| Commit | Mensaje |
|--------|---------|
| `9efeada` | feat(multi-role): 1.B.1 — modelo UserRoleMembership + migration |
| `df19403` | feat(multi-role): 1.B.2 — User.effective_roles en /me/ + admin + audit |
| `3c30913` | feat(multi-role): 1.B.3 — refactor core/permissions.py para effective_roles |
| `721083d` | feat(multi-role): 1.B.4 — refactor usePermissions.ts + auth store con effective_roles |
| `ae5f850` | feat(multi-role): 1.B.5 — migrar hardcoded role checks a effective_roles |
| `387a829` | feat(multi-role): 1.B.6 — UI de admin para gestionar memberships de rol |
| `d6802bf` | feat(multi-role): 1.B.7 — data migration baseline para users existentes |
| `4f4a469` | fix(multi-role): completar 1.B.6 — sidebar respeta effective_roles ⚠️ |

Decisión documentada en [ADR-001](../adr/ADR-001-multi-rol-shape.md).

### 1.C — facility_management profile + Specialty per-company
**Estimado:** 18–24 h. **Resultado:** ✅ cerrado.

Mini-commits:

| Commit | Mensaje |
|--------|---------|
| `b4d4533` | feat(profile): 1.C.1 — agregar FACILITY_MANAGEMENT al enum de IndustryProfile |
| `7293df9` | feat(specialty): 1.C.2 — Specialty per-company + migración de datos |
| `c5ff47f` | feat(specialty): 1.C.3 — seed de specialties por industry profile |
| `600285f` | feat(profile): 1.C.4 — frontend industryProfiles + banner + i18n facility |
| `6a915de` | feat(profile): 1.C.5 — AI system prompt para facility_management |
| `ef46b8b` | feat(seed): 1.C.6 — comando seed_airport_demo (FACILITY_MANAGEMENT) |

Decisión documentada en [ADR-002](../adr/ADR-002-specialty-per-company.md).

### 1.D — Testing infrastructure (Playwright + CI)
**Estimado:** 8–12 h. **Resultado:** ✅ cerrado.

Mini-commits:

| Commit | Mensaje |
|--------|---------|
| `8564f9a` | feat(test): 1.D.1 — instalar y configurar Playwright en frontend |
| `0b0ea37` | feat(test): 1.D.2 — helpers Quasar + auth + fixtures de tenants |
| `598b478` | feat(ci): 1.D.3 — workflow GitHub Actions para suite E2E Phase 1 |
| `d811f7f` | feat(test): 1.D.4 — primeros 3 E2E de Phase 1 (Playwright) |

7 specs E2E pasan en chromium localmente (~7.7 s), con scaffolding para
matriz desktop+mobile (Chrome/Safari/Firefox + Pixel 5/iPhone 12).

---

## Hallazgos y decisiones de implementación

### 1. Gap descubierto durante 1.D: sidebar no respetaba `effective_roles`
El bloque 1.B.5 ("migrar hardcoded role checks a effective_roles") se
limitó a archivos backend + `composables/usePermissions.ts`. Dejó
afuera el filtro `TENANT_NAV.filter(item => item.roles.includes(role))`
de [MainLayout.vue](../../frontend/src/layouts/MainLayout.vue), que
seguía usando `userRole` (rol primario). Al escribir el primer E2E
multi-rol (1.D.4), el test falló y expuso la gap. Fix: commit
`4f4a469` migra el filtro a `authStore.hasRole(...)` — misma firma
que ya usaba el route guard. Documentado en
[feedback memory](../../) (sección "Quasar q-item con :to").

### 2. La auditoría flaggeó 14 endpoints; el repo ya tenía 9
Re-auditando con grep en mano antes de tocar, 5 endpoints en
`predictive/` eran nuevos hallazgos del refinamiento predictivo;
los otros 9 estaban en `lubrication/` y `accounts/` — varios ya
tenían `HasCompanyAccess` desde etapas anteriores y solo faltaba
queryset scoping. Total: 14 endpoints fueron tocados, 9 con cambio
real de permission_class y 5 con scoping.

### 3. Reducción de 7 a 5 modelos con `code` unique global
El TODO §1.1 listaba 7 candidatos pero `RemedyCode` y
`MaintenanceTrigger` no tenían `unique=True` — solo `Meta.ordering`.
La migración aditiva quedó en 5 modelos efectivamente migrados.
Documentado en commit `4701c88`.

### 4. Specialty: enum global → modelo per-company en 3 migraciones
La migración rompía si se hacía en un solo paso (drop + create + remap).
Se hizo en 3 etapas (schema add nullable → data migration con
get_or_create + remap M2M → finalize null=False). Patrón ya conocido
del feedback (catálogo refactor-en-3-pasos), aplicado aquí también.

### 5. Seed `seed_airport_demo` modelado en `seed_sanitaria_demo`
La diferencia mayor fue el catálogo de SystemCategory (HVAC, ELEVATOR,
FIRE_SYSTEM, BMS) y los failure codes específicos de cada categoría.
Específicamente: las áreas operacionales (Sala de Máquinas, Pista,
Terminal Pasajeros, Servicios Auxiliares) no se replican fácil del
sanitario; se modelaron sobre el layout real público de Demo Sur.

### 6. Playwright en `frontend/tests/e2e/` distinto de `demo-automation/`
Decisión consciente: `demo-automation/` sigue siendo para captura
de videos / onboarding scriptado; el E2E del producto vive dentro
del frontend para mantener cohesión con el código de UI y compartir
deps de package.json. La fixture de tenants está en TS tipado y
las dependencias quedan fuera del runner de captura.

### 7. CI workflow: solo chromium en CI
Para cumplir la promesa de "verde rápido", el job E2E corre solo
chromium. La matriz completa (5 projects) se invoca localmente
con `npx playwright test` sin `--project`. Si en Phase 5 se
estabiliza la suite y los tiempos lo permiten, ampliar a webkit +
firefox + mobile.

### 8. AuthBurstThrottle también afecta E2E local
Al correr la suite por primera vez localmente, los 7 logins reales
disparan el throttle. Mismo gotcha del feedback de tests: cache
Redis db 1 persiste entre runs. Mitigación: `cache.clear()` antes
de la suite. En CI no aplica (Redis ephemeral por job).

### 9. Known issue UX descubierto durante el smoke
Durante Prueba 3 del [SMOKE-PHASE-1](../smoke/SMOKE-PHASE-1.md) se
detectó la **colisión de vista per-rol**: un usuario con
`UserRoleMembership` activo (ej. TECHNICIAN + grant SUPERVISOR) ve
los items del sidebar de los roles efectivos, pero `DashboardPage`
y el route guard de `/planning` resuelven la vista renderizada por
rol primario únicamente. No es bug de seguridad — el backend sigue
evaluando contra `effective_roles`. Es solo UX: el usuario no puede
"operar como" su rol secundario.

Resolución prevista: Phase 3 introduce un **role-switcher con
vista exclusiva** como nuevo bloque dedicado (3.A bis, 12-18 h).

Documentos generados al cierre:
- [docs/known-issues/PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md) — descripción del problema, comportamiento exacto y workaround.
- [docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md) — spec de UX, datos, audit y tests para Phase 3.
- [PROMPT-PHASE-3-ROLES-MOBILE.md](../PHASE-PROMPTS/PROMPT-PHASE-3-ROLES-MOBILE.md) actualizado con el bloque 3.A bis.

Mitigación operacional para los pilotos: hasta que cierre Phase 3,
**no** dar grants `TECHNICIAN → SUPERVISOR/PLANNER` en producción
(es la combinación afectada). Otros grants
(`SUPERVISOR → SUPERINTENDENT`, `PLANNER → SUPERINTENDENT`) no
disparan la colisión porque la vista superior no tiene variante
"degradada".

---

## Tests al cierre

```bash
# Backend
python manage.py test --keepdb --settings=sentinel_cmms.settings_test
# → 473/473 passed (413 s)

# Frontend
cd frontend
npm run test       # 124/124 passed
npm run typecheck  # vue-tsc limpio
E2E_BASE_URL=http://127.0.0.1:4173 \
  npx playwright test --project=chromium tests/e2e/phase-1/
# → 7/7 passed (~8 s en cold, ~20 s con backend ocupado)
```

---

## Documentos generados en el cierre

- [docs/adr/ADR-001-multi-rol-shape.md](../adr/ADR-001-multi-rol-shape.md)
- [docs/adr/ADR-002-specialty-per-company.md](../adr/ADR-002-specialty-per-company.md)
- [docs/smoke/SMOKE-PHASE-1.md](../smoke/SMOKE-PHASE-1.md)
- [docs/phase-reports/PHASE-1-REPORT.md](PHASE-1-REPORT.md) (este archivo)

---

## Métricas

- **Commits sobre `main`:** 22
- **Archivos cambiados:** 77 (+4183 / -113 líneas)
- **Modelos nuevos:** 2 (`UserRoleMembership`, `Specialty` per-company)
- **Migraciones agregadas:** 7 (4 schema + 2 data + 1 finalize)
- **Endpoints refactorizados:** 14 (5 predictive con guard explícito + 9
  lubrication/accounts con `HasCompanyAccess` + scoping)
- **Tests al cierre:** 473 backend / 124 frontend unit / 7 E2E — todos verdes
- **Tests nuevos en Phase 1:** ~30 backend (UserRoleMembership,
  multi-tenant uniqueness, predictive cross-tenant, audit) +
  5 frontend unit (auth store) + 7 E2E
- **ADRs nuevos:** 2

---

## Próximos pasos

1. Owner ejecuta el smoke manual contra
   [SMOKE-PHASE-1.md](../smoke/SMOKE-PHASE-1.md). Tiempo estimado 25–30 min.
2. Si verde, mergear `refactor/phase-1-foundations` → `main`.
3. Verificar el workflow CI E2E queda verde en `main` post-merge.
4. (Opcional) Deploy a staging si aplica al pipeline del piloto.
5. Abrir nueva sesión con
   [PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md](../PHASE-PROMPTS/PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md).

---

## Riesgos abiertos para Phase 2

- Phase 2 toca `MaintenanceProcedure` snapshotting al crear OT —
  el modelo recién migró a `unique_together (company, code)`. Verificar
  que el snapshot no rompe la unicidad cuando se duplica el
  procedimiento al congelarlo en la OT.
- `Specialty` per-company queda con UI tenant ausente. Si Phase 3
  ("Role landings") agrega flujos donde un Superintendent ajuste
  oficios en vivo, hay que crear esa UI (admin Django actual es
  PLATFORM_ADMIN-only).
- Suite E2E corre solo chromium en CI; si en Phase 2-3 aparece un
  componente con bug específico de webkit/safari, no estará cubierto
  hasta que se amplíe la matriz. Tener presente al revisar UI nueva.
