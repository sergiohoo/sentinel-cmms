# Phase 2 — Procedure & Measurement core (en curso)

> Documento vivo. Se actualiza al cierre de cada bloque. Cuando
> Phase 2 cierre completamente, este archivo se reemplaza por
> PHASE-2-CIERRE.md con el snapshot final, siguiendo el modelo de
> [PHASE-1-CIERRE.md](./phase-snapshots/PHASE-1-CIERRE.md).

**Rama:** refactor/phase-2-procedure-measurement
**Base:** main @ `c6358af` (cierre Phase 1, tag `phase-1-complete`)
**Plan original:** [REFACTORING-PLAN.md §6](./REFACTORING-PLAN.md)

## Bloques

### 2.A — Procedure ↔ Plan M2M + snapshotting

✅ Bloque 2.A.6 completado 2026-05-06 (sub-bloques a / a.1 / b / b.1 / bb / c).

| # | Sub-bloque | Status | Commit | Notas |
|---|---|---|---|---|
| 2.A.1 | M2M Plan ↔ Procedure via PlanProcedure | ✅ | `79cef84` | Through model con `order` y `frequency_override`. Migración aditiva (no rompe la FK existente todavía) |
| 2.A.2 | Modelo WorkOrderProcedureSnapshot + helpers + audit + backfill | ✅ | `1c6e56c` | OneToOne a WO via `related_name='procedure_snapshot'`. Campo `snapshot_data` (JSON inmutable). Migration 0010 con backfill RunPython idempotente |
| 2.A.3 | Migración de consumers de `wo.procedure` → `wo.procedure_snapshot` | ✅ | `8a07316` / `a14ef9e` / `da7fbb1` / `7002c76` | 4 mini-commits (a backend / b frontend / c perform_create+seeds / d docstring sync). Cierra bug latente de `_validate_required_checklist_completion` |
| 2.A.4 | Endpoint POST `/work-orders/<id>/regenerate-snapshot/` | ✅ | `7458de8` | PLANNER+, motivo obligatorio (min 10 / max 500), validación de status (REQUESTED/PLANNED/SCHEDULED/RESCHEDULED permite, resto 409). 18 tests |
| 2.A.5 | Frontend ProcedureBuilderPage refactor (M2M usage indicator + duplicar) | ✅ | `69ea2fc` / `dca7004` / `bd58675` | Indicador `used_in_plans` + endpoint POST `/maintenance-procedures/<id>/duplicate/` (PLANNER+, name único per-tenant). UI con sección de uso clickeable + dialog Duplicar + i18n es/en/pt. 16 tests backend + 1 vitest + 1 spec E2E (chromium verde local). CI workflow extendido para correr `tests/e2e/phase-2/` |
| 2.A.6.a | FK Company directa en MaintenanceProcedure (3-stage migration) | ✅ | `9dc82e1` | Patrón Phase 1 specialty per-company. Migraciones 0011 schema + 0012 data + 0013 finalize. Backfill desde `plan.company`. 6 tests nuevos |
| 2.A.6.a.1 | DeprecationWarning visibility en shim `save()` | ✅ | `ff0a0e7` | `warnings.warn(DeprecationWarning, stacklevel=2)` + `filterwarnings('always')` en `settings_test.py`. Criterio de cierre del bloque siguiente: `grep -c "usando el shim" output == 0` |
| 2.A.6.b | Refactor consumers `procedure.plan.company` → `procedure.company` + simplificar WriteSerializer + plan FK nullable | ✅ | `d872336` | 13+ call sites + WriteSerializer drop `plan` + 400 estricto + drop `plan_code` + frontend payload patch. Migración 0014 `plan→nullable`. Detectados 4 seeds escapados (`get_or_create`) durante el grep — fixed en mismo commit. 3 tests nuevos |
| 2.A.6.b.1 | LOG-DEBUG anotaciones (pagination + seeds `get_or_create`) | ✅ | `3a02f27` | Documentar deudas detectadas en 2.A.6.b para resolver en 2.A.6.c: `Meta.ordering` en `MaintenanceProcedure` + lookup nuevo de seeds |
| 2.A.6.bb | Rediseño UX ProcedureBuilderPage | ✅ | `28d6b10` | Quitar `q-select` de plan + sección "Asociado a planes" read-only desde `used_in_plans` + botón disabled "Asociar a un plan" con tooltip "Disponible próximamente" + caption con N pasos · M min + i18n es/en/pt + `Procedure` interface sin `plan` (TypeScript guard). Vitest defensivo del payload diferido en LOG-DEBUG (convención: no montar páginas pesadas Quasar). Smoke visual verificado en navegador con tenant CCP |
| 2.A.6.c.1 | Migración 0015 verify PlanProcedure integrity (RunPython idempotente, no destructiva) | ✅ | `3d8e1ac` | Guard rail que aborta si encuentra procedures con FK plan pero sin PlanProcedure correspondiente. 3 tests con MigrationLoader |
| 2.A.6.c | Drop FK `MaintenanceProcedure.plan` + rename `procedures_link` → `procedures` + Meta.ordering + eliminar shim + refactor consumers + lookup seeds | ✅ | `44ff366` | Migración 0016 (backfill defensivo + RemoveField + RenameField + AlterModelOptions). Eliminado shim `save()` + filterwarning settings_test. ~25 call sites refactoreados (tests + sync + duplicate_procedure + 4 seeds + viewset filterset/select_related/serializers). Lookup seeds resuelto a `(company, name)` per-tenant + `PlanProcedure.get_or_create` explícito. 5 tests nuevos (verify+backfill MagicMock) + 4 del modelo post-rename. Cierra bloque 2.A.6 entero |
| 2.A.7 | Endpoint plan↔procedures attach + UI | ✅ | `74ad37d` | Endpoints `POST /maintenance-plans/<id>/procedures/` (idempotente vía get_or_create) + `DELETE /maintenance-plans/<id>/procedures/<procedure_id>/`. Permission `IsPlannerOrAbove` por acción. AttachToPlanDialog (lado procedure) + sección "Procedimientos asociados" + AddProcedureToPlanDialog (lado plan) con sublabel rico (`<duration>min · Usado en: <code1>, <code2>, <code3> [+N más]`). i18n es/en/pt extendido. 17 tests backend nuevos en `PlanProcedureAttachTests` + 8 vitest del módulo api maintenancePlans + 1 spec Playwright. 7 commits: `1cacc20` (endpoints+14 tests), `ed0ae4a` (procedures_attached), `5a0f3aa` (List+codes), `6ad3ac9` (AttachToPlanDialog+i18n), `54e8d59` (sección plan), `8159e71` (vitest), `74ad37d` (e2e). Total ~600 líneas backend + ~700 líneas frontend |
| 2.A.7.1 | StandardPagination (`page_size_query_param`) — fix bug preexistente expuesto por smoke 2.A.7 | ✅ | `27665ff` | **Bug preexistente expuesto durante smoke 2.A.7.** Causa raíz: `PageNumberPagination` de DRF default sin `page_size_query_param` configurado. Síntoma reportado: equipos del plan se renderizaban como UUIDs crudos en MaintenancePlanFormPage / sección "Equipos asociados" del plan PLAN-CST-003 (Castro) post-`seed_sanitaria_demo --reset --code AUS` (~116 equipos). El q-select de equipos cargaba via `equipmentApi.list({page_size: 500})` pero recibía solo 25 ítems → no podía matchear los UUIDs de equipos de Castro → renderizaba UUID crudo. **No es regresión de 2.A.7** — solo se manifestó porque AUS es el primer tenant >25 equipos validado. Fix global: `core/pagination.py` con `StandardPagination(PageNumberPagination)` (`page_size=25` default mantenido + `page_size_query_param='page_size'` + `max_page_size=500` cap defensivo) + `DEFAULT_PAGINATION_CLASS` apuntando a la clase nueva. 3 tests en `assets.tests.StandardPaginationTests` (default sin param, respeta param, cap a max). Suite global 563/563 verde — ningún test asumía silenciosamente que `?page_size=` se ignoraba |
| 2.A.7.2 | Fix selector Playwright en spec procedure-attach-detach | ✅ | `2fe6b9e` (1er intento, no funcionó) → `6455b0e` (retry definitivo) | **CI rojo descubierto post-cierre 2.A.7.** Causa: el selector original `getByTestId('attach-plan-search').locator('input')` violaba convención de propagación de `data-testid` en Quasar (q-select queda en el wrapper, no propaga al input). **1er intento `2fe6b9e` (`input.q-field__native`) FALLÓ** — verificación post-mortem en `node_modules/quasar/src/components/select/QSelect.js:1765` reveló que `q-field__native` es la class del `<div>` wrapper container, NO del input (el input visible usa `q-field__input`, línea 282). **Fix definitivo (retry):** patrón canónico del repo ya validado en `demo-automation/helpers/human.ts:humanSelectOption` (V1..V5 verde): `click()` + `page.keyboard.type(value, {delay: 30})` — agnóstico a las CSS internas de Quasar y resiliente a refactors de la librería. Convención completa actualizada en `docs/feedback_sentinel_cmms_conventions.md` con anti-patrones documentados. **Lección:** verificar el DOM real de la librería (grep node_modules) antes de afirmar selectores específicos en una convención |

### 2.B — Lubricación clean break + reseed

⏳ pendiente — no arrancado.

### 2.C — Action policy per MeasurementPoint (NORMAL/WARNING/ALERT/CRITICAL + hysteresis)

⏳ pendiente — no arrancado.

### 2.D — FailureMode ISO 14224 (Mechanism → Mode → Cause)

⏳ pendiente — no arrancado.

### 2.E — Verb catalog starter set (Structured Task Language)

⏳ pendiente — no arrancado.

## Housekeeping y deuda técnica

| Tarea | Status | Commit | Notas |
|---|---|---|---|
| Estabilización de flaky tests con freezegun | ✅ | `abf2525` | 11 tests fixed (7 originales del baseline + 4 anti-pattern adicionales descubiertos durante la sesión). Class-level `@freeze_time` en model classes (`UserDivisionMembershipModelTests`, `UserRoleMembershipModelTests`). Method-level en endpoint/JWT classes (evita side effects con `iat`/`exp`). LOG-DEBUG.md actualizado con root cause y lección |
| Auditoría documental "payload" → "snapshot_data" | ✅ verificado | `ee733d3` | Auditoría exhaustiva confirmó que no había drift en el repo (palabra usada solo como concepto, variable local o nombre histórico de función). Mejora marginal aplicada al docstring de `build_procedure_snapshot_payload` para anclar el nombre del campo |
| Audit register de `MaintenanceProcedure` | ⏳ pendiente | — | Detectado en 2.A.5: el modelo no está registrado en `register_audit_model` (a diferencia de `PlanProcedure`, `WorkOrderProcedureSnapshot`, `PlanningProposal`). Edits al procedure (cambios de torque, PPE, safety_permits) no quedan en `AuditLog`. Implicancia operacional para auditoría externa (Sernageomín / SISS). **Movido al alcance de 2.A.8** (junto a code field + dual unique_together) — se cierra ahí antes del merge a main |
| `Meta.ordering = ['name']` en `MaintenanceProcedure` | ✅ | `44ff366` | Resuelto en 2.A.6.c (migración 0016 con `AlterModelOptions`). UnorderedObjectListWarning eliminado |
| Lookup de seeds `get_or_create(plan=, name=)` | ✅ | `44ff366` | Resuelto en 2.A.6.c. Decisión: lookup por `(company, name)` per-tenant + `PlanProcedure.get_or_create` explícito para mantener la asociación M2M. Si dos plans del mismo company piden el mismo proc_name, se reusa el procedure (semántica deseada del M2M reusable post-2.A.6.c) |
| Smoke offline post-StandardPagination | ⏳ pendiente (housekeeping) | — | **Anotado durante 2.A.7.1 (`27665ff`).** El `syncEngine.ts` pasa `page_size=100..500` en varios endpoints (`/spare-parts/`, `/failure-codes/`, `/cause-codes/`, `/remedy-codes/`, `/lubrication/points/`, `/predictive/points/`, `/alerts/`) esperando descargar todo el catálogo offline. Pre-fix, esos calls silenciosamente recibían solo 25 items → cualquier tenant productivo con >25 spare-parts o >25 failure-codes tenía sync offline parcialmente roto **desde antes de Phase 2**. Post-fix StandardPagination: el sync engine debería bajar todo correctamente sin tocar código. Smoke pendiente: validar sobre tenant AUS (~25 spare-parts, varios códigos ISO 14224) que un device PWA fresh sincroniza el catálogo completo. Requiere PWA + device, no se cubre con tests unitarios. Riesgo silencioso si no se valida: comportamiento offline divergente entre tenants pequeños y grandes |

## Tests al estado actual

- **Backend total:** 563/563 verde con `--settings=sentinel_cmms.settings_test --keepdb` (543 al cierre de 2.A.6.c + 17 en 2.A.7 + 3 en 2.A.7.1 StandardPagination).
- **Frontend:** 133/133 vitest verde (125 al cierre de 2.A.6.c + 8 del nuevo módulo api `maintenancePlans` en 2.A.7.6). `vue-tsc --noEmit` sin errores.
- **Smoke E2E Playwright:** 2 specs en `frontend/tests/e2e/phase-2/`: `procedure-duplicate.spec.ts` (2.A.5) y `procedure-attach-detach.spec.ts` (2.A.7) — el segundo no se corrió localmente (requiere backend levantado + seed_phase1_e2e), CI lo correrá en chromium. Smoke visual humano de 2.A.6.bb verificado el 2026-05-05 con tenant CCP. Smoke 2.A.7 parcial sobre AUS post-reseed expuso bug paginación → resuelto en 2.A.7.1; resta re-smoke del flujo attach/detach end-to-end.
- **`grep "usando el shim" test_output == 0`** confirmado al cierre de 2.A.6.c (criterio de cierre del shim instalado en 2.A.6.a.1).

## Flaky tests del baseline — ahora estables

7 tests del baseline `1c6e56c` que rompían intermitentemente al cruzar
medianoche por uso de `date.today()` en `setUp`. Documentados en
[LOG-DEBUG.md](./LOG-DEBUG.md). Cerrados en `abf2525`. Convención
del repo a partir de Phase 2: cualquier test con fechas relativas
debe usar `@freeze_time` (freezegun ya está en `requirements.txt`).

## Próximo bloque

**2.A.8** — `code` field + dual `unique_together` + audit register
de `MaintenanceProcedure` + validación blanda. Documentado como deuda
técnica en housekeeping (audit register pendiente desde 2.A.5).
Después **2.A.9** — FK `SystemCategory` + filtrado contextual del
dialog (extiende AddProcedureToPlanDialog/AttachToPlanDialog). Una
vez cerrados 2.A.8 + 2.A.9: merge a main con tag
`phase-2.A-complete` antes de arrancar **2.B Lubricación**.

## Cómo se actualiza este archivo

- Al cierre de cada sub-bloque (2.A.5, 2.A.6, 2.B.x, ...): cambiar
  ⏳ por ✅ y agregar SHA + nota corta. Es 1 línea modificada y va
  en el MISMO commit del bloque que cierra (no commit aparte).
- Al cierre completo de un bloque mayor (ej. 2.A entero): agregar
  línea de "✅ bloque cerrado YYYY-MM-DD" en la sección.
- Cuando Phase 2 cierre todos los bloques mayores: este archivo se
  reemplaza por PHASE-2-CIERRE.md siguiendo el modelo de PHASE-1.
