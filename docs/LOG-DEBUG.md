# LOG-DEBUG — Bitácora de bugs y puntos de caída detectados

> **Propósito:** registrar cada punto donde el sistema, el script de demo o
> el backend falló durante una sesión de trabajo, con suficiente detalle
> para que una sesión futura (dedicada a revisión) pueda reproducir, entender
> y cerrar cada uno sin tener que redescubrirlo.
>
> **Regla de actualización:** cuando una sesión encuentra un bug, reacciona a
> un fallo silencioso, o aplica un workaround en vez de un fix real, **agrega
> una entrada nueva al final** (nunca edita entradas anteriores salvo para
> marcar un bug como RESUELTO con hash de commit).
>
> **Formato de cada entrada:**
> ```
> ## [fecha] — [contexto corto] — [severidad]
> **Síntoma:** lo que se vio romper.
> **Contexto:** dónde ocurrió (archivo:línea, comando, URL, user, etc.).
> **Reproducción:** pasos mínimos para reproducir.
> **Root cause:** hipótesis actual (o "desconocido" si no se investigó).
> **Workaround aplicado:** qué se hizo para seguir avanzando.
> **Fix propuesto:** qué habría que hacer para cerrarlo de verdad.
> **Estado:** ABIERTO | WORKAROUND | RESUELTO <commit>.
> ```
> **Severidades:** `blocker` (demo o CI se detiene) · `major` (flujo roto,
> workaround posible) · `minor` (cosmético o no bloqueante).

---

## 2026-04-22 — q-time mask ignora `fill()` y `triple-click+type` — major

**Síntoma:** `ShiftListPage.vue` — al crear el segundo turno "Turno B (noche)"
con start_time=19:00, end_time=07:00 vía Playwright, el registro termina en
DB con start_time=07:00, end_time=19:00 (los defaults del form).

**Contexto:**
- Script: [demo-automation/scripts/onboarding/v1-setup.ts](../demo-automation/scripts/onboarding/v1-setup.ts) → `flowShifts()`.
- Form: `frontend/src/pages/shifts/ShiftListPage.vue` — `q-input mask="time"` con slot `q-time` en prepend.
- Defaults inicializados en `openCreate()`: `start_time: '07:00', end_time: '19:00'`.

**Reproducción:**
1. Abrir el diálogo de nuevo turno.
2. Intentar setear `Hora de inicio` a `19:00` vía `locator.fill('19:00')`.
3. Guardar.
4. La fila guardada tiene `07:00` (default) en DB.

**Root cause:** el mask de Quasar intercepta el evento `input` y lo descarta
silenciosamente. Las dos variantes probadas fallan:
- `opts.direct` → `locator.fill(value)` nativo de Playwright.
- `opts.masked` → `click({clickCount: 3})` + `page.keyboard.type(value)`.

Tercera hipótesis no probada: el click con clickCount=3 abre el popover
`<q-time>` del slot prepend, y el typing después va al input del popover, no
al input principal.

**Workaround aplicado:** parche ORM post-run:
```python
from accounts.models import Shift
from datetime import time
tb = Shift.objects.filter(division__company__code='ANDINA', name='Turno B (noche)').first()
tb.start_time = time(19, 0); tb.end_time = time(7, 0); tb.save()
```

**Fix propuesto:**
- Opción A: interactuar con el popover `<q-time>`: click en el icono de reloj
  del prepend → pickear hora/minuto en el popover → click fuera para cerrar.
- Opción B: agregar `data-testid` a los inputs de tiempo en ShiftListPage.vue
  y usar `page.locator('[data-testid=shift-start]').fill(value, { force: true })`.
- Opción C: evaluar si Quasar ofrece un prop `unmasked-value` o similar que
  permita bypassear la validación en runtime.

**Estado:** WORKAROUND.

---

## 2026-04-22 — Cuadrillas: q-dialog__backdrop intercepta clicks posteriores — major

**Síntoma:** `CrewManagementPage.vue` — tras guardar un turno en la página
anterior y navegar a `/crew`, el click sobre `td.cell` de la matriz falla
con `Timeout 30000ms exceeded` y error de Playwright:
```
<div class="q-dialog__backdrop fixed-full"> subtree intercepts pointer events
```

**Contexto:**
- Script: `v1-setup.ts` → `flowCrews()` línea ~377.
- Matrix: `<table class="crew-matrix">` con `<td class="cell" @click="openAssignDialog(...)">`.
- El diálogo del shift anterior guardó OK (toast positivo, fila visible en lista), pero el backdrop quedó vivo en el DOM interceptando events en toda la viewport.

**Reproducción:**
1. Crear un turno vía diálogo en `/shifts`.
2. Guardar. Toast OK.
3. Llamar a `page.goto('/crew')`.
4. Intentar click en la primera `td.cell` de la matriz.
5. Playwright reporta el backdrop como interceptor.

**Root cause:** el cierre del diálogo de Quasar tiene una animación ~300 ms
durante la cual el backdrop sigue pintado con `pointer-events: auto`. Mi
helper `waitDialogClosed()` espera a que `.q-dialog__backdrop` esté hidden
pero parece que el elemento queda en el DOM aunque ya no visible. La SPA
navigation a `/crew` no desmonta el backdrop por alguna razón (quizás el
`transition` de q-page no corre onBeforeRouteLeave).

**Workaround aplicado:** creación de 4 CrewAssignments vía ORM directo
post-run. El video no refleja esta parte como UI pero tenant queda funcional.

**Fix propuesto:**
- Opción A: tras `waitForToast`, hacer `page.keyboard.press('Escape')` + esperar
  `.q-dialog__backdrop` con `state: 'detached'` en vez de solo `hidden`.
- Opción B: antes de navegar a `/crew`, `page.reload()` para forzar un full
  fresh DOM.
- Opción C: investigar si es bug de Quasar 2.x en navegación SPA durante el
  transition del dialog close. Si lo es, abrir issue upstream.

**Estado:** WORKAROUND.

---

## 2026-04-22 — Frontend Vite asume 5173 pero otro proceso lo ocupó — minor

**Síntoma:** `preflight` pasaba login contra `http://localhost:5173`, pero al
abrir el browser con Playwright, navegar a `/login` devolvía 404 "Oops!" con
título de página de otra aplicación.

**Contexto:** Vite detecta 5173 ocupado y sube al siguiente (5174) sin
avisar si no mirás la consola. El script asumía 5173 porque es el default.

**Reproducción:**
1. Otra aplicación corriendo en 5173.
2. `cd frontend && npm run dev` → Vite usa 5174.
3. Script con `SENTINEL_URL` default → falla el login.

**Root cause:** config.ts del demo usa `process.env.SENTINEL_URL || 'http://localhost:5173'`.
Default rígido.

**Workaround aplicado:** `SENTINEL_URL=http://localhost:5174 npx tsx ...` al
lanzar cada script de la sesión.

**Fix propuesto:**
- Opción A: preflight del onboarding podría probar 5173, 5174, 5175 en orden
  y elegir el que responda un HTML con `<title>Sentinel CMMS`.
- Opción B: documentar en el README del demo-automation que hay que verificar
  el puerto de Vite antes de correr.
- Opción C: cambiar el default del Vite del proyecto a un puerto menos
  disputado (p.ej. 9000 como ya usa el README del demo MAD).

**Estado:** WORKAROUND (recomiendo Opción B como mínimo).

---

## 2026-04-22 — `/api/v1/admin/companies/?code=ANDINA` ignora el filtro — minor

**Síntoma:** el preflight del onboarding chequeaba la existencia del tenant
con `GET /api/v1/admin/companies/?code=ANDINA` y recibía `count: 2` con
las empresas MAD y MDN. El endpoint devuelve la lista completa ignorando
el query param `?code=`.

**Contexto:** `demo-automation/scripts/onboarding/preflight.ts` →
`probeTenantExists()`.

**Root cause:** el endpoint admin no tiene `filterset_fields = ['code']` o
equivalente. Solo lee permission + scope, no query filtering.

**Workaround aplicado:** preflight ahora itera `results[]` comparando
`.code.toUpperCase() === expected.toUpperCase()` en lugar de confiar en
`count`.

**Fix propuesto:** agregar `filter_backends = [DjangoFilterBackend]` +
`filterset_fields = ['code']` en el ViewSet de `/admin/companies/` si no
existe. Es aditivo y no rompe clientes existentes.

**Estado:** WORKAROUND.

---

## 2026-04-21 — Auth throttle en LocMemCache queda colgado ~45 min — major

**Síntoma:** Etapa 9.4, tras 2 corridas del script Playwright con login de
múltiples usuarios, el backend empezó a devolver 429 a todo login:
```
{"detail":"Solicitud fue regulada (throttled). Se espera que esté disponible
en 2553 segundos."}
```
`python manage.py shell -c "cache.clear()"` **no** desbloquea.

**Contexto:** `accounts.views.AuthBurstThrottle` + Django `LOCMEM` backend.

**Reproducción:**
1. Ejecutar N logins rápidos del mismo usuario vía API.
2. Hitar el rate limit.
3. Limpiar cache desde otro proceso Python → throttle sigue vivo.

**Root cause:** `LocMemCache` es per-process. El shell de management corre
en proceso distinto al `runserver`, así que `cache.clear()` del shell no
toca la memoria del runserver.

**Workaround aplicado:** reiniciar el `runserver` o esperar la ventana del
throttle (~45 min).

**Fix propuesto:**
- Opción A: agregar management command `clear_auth_throttle` que borre solo
  los keys del throttle vía el mismo backend de cache; el comando debería
  hacer un POST a un endpoint interno del runserver (no vía `cache.clear()`
  del shell separado).
- Opción B: cambiar el backend de cache a Redis en dev también. Una línea
  en settings.py.
- Opción C: documentar el workaround en `docs/sync-troubleshoot.md` y en
  el README del demo-automation.

**Estado:** WORKAROUND.

---

## 2026-04-22 — SU-04 captura imposible sin reiniciar backend — minor

**Síntoma:** Etapa 9.4, captura `SU-04-wo-cierre-bloqueado.png` no pudo
generarse vía Playwright porque los logins encadenados de Carlos + Ana +
Juan saturaron el throttle del runserver antes del diálogo a capturar.

**Contexto:** `demo-automation/scripts/manual/fallback-captures.ts` → fase
Ana. Depende del bug de LocMemCache throttle (entrada arriba).

**Root cause:** mismo del bug del throttle.

**Workaround aplicado:** placeholder 1×1 PNG gris en lugar de la captura
real; nota en el reporte de Etapa 9.

**Fix propuesto:** resolver el throttle (entrada anterior) antes; después
re-correr `npm run demo:manual:super` para generar la captura correcta.

**Estado:** WORKAROUND.

---

## 2026-04-22 — Selectores Playwright por texto "Editar" matchean header no fila — minor

**Síntoma:** `manual/superintendent.ts` capturaba S-28/S-29/S-30 y S-33/S-34
en blanco porque `page.getByRole('button', { name: 'Editar' }).first()`
matcheaba el botón **Editar** del header del equipo, no el botón **Editar**
de la fila de measurement point o niveles de stock.

**Contexto:**
- `EquipmentDetailPage.vue` — header con "Imprimir QR" y "Editar".
- `EquipmentPredictiveTab.vue` — tabla de MPs con action button "editar" por
  fila.
- `InventoryPage.vue` tab Niveles — similar.

**Root cause:** `getByRole('button', { name: 'Editar' })` es ambiguo y `.first()`
prioriza el primer matcheo en DOM order, que resulta ser el del header.

**Workaround aplicado:** scope al `.q-tab-panel` activo:
```ts
const panel = page.locator('.q-tab-panel').first()
const editBtn = panel.getByRole('button', { name: 'Editar' }).first()
  .or(panel.locator('tbody tr').first().locator('button').last())
```

**Fix propuesto:** agregar `data-testid` a los botones de acción de fila en
los componentes afectados (`data-testid="mp-row-edit"`, `data-testid="stock-row-edit"`).
Los selectores Playwright usan el testid y quedan inequívocos.

**Estado:** WORKAROUND.

---

## 2026-04-22 — FIX APLICADO: q-time mask via data-testid + fillMaskedTime — pendiente E2E

**Síntoma:** candidato de fix para la entrada "q-time mask ignora fill()"
de más arriba. Este entry no es un bug nuevo — documenta la intervención y
qué hay que verificar en la próxima corrida real.

**Contexto:**
- `frontend/src/pages/shifts/ShiftListPage.vue:226` — agregado `data-testid="shift-start-time"`.
- `frontend/src/pages/shifts/ShiftListPage.vue:241` — agregado `data-testid="shift-end-time"`.
- `demo-automation/helpers/human.ts` — agregada función `fillMaskedTime(page, testid, value, opts)`
  que hace focus → Ctrl+A → Delete → keyboard.type (delay 80ms) → Tab para forzar blur.
- `demo-automation/scripts/onboarding/v1-setup.ts:flowShifts()` — reemplazado
  `fillLabeled(... { masked: true })` por `fillMaskedTime(...)`.

**Reproducción para verificar:**
1. Resetear tenant: `python manage.py reset_demo_andina_tenant`.
2. Correr V1: `npm run onboarding:v1`.
3. Verificar en DB: `Shift.objects.filter(name='Turno B (noche)').first().start_time`
   debe devolver `time(19, 0)`, no `time(7, 0)`.

**Estado:** RESUELTO 2026-04-25 a870a42. La verificación E2E inicial
falló (los 3 turnos seguían en defaults 07:00-19:00) porque el helper
buscaba `[data-testid] input` con descendant inexistente — Quasar 2 pone
el data-testid directamente en el `<input>` nativo. Fix definitivo en
[helpers/human.ts:301](../demo-automation/helpers/human.ts#L301): apuntar al
elemento mismo. Ver entrada del 2026-04-25 más abajo.

---

## 2026-04-22 — FIX APLICADO: backdrop fantasma neutralizado con pointer-events:none — pendiente E2E

**Síntoma:** candidato de fix para la entrada "Cuadrillas: q-dialog__backdrop
intercepta clicks" de más arriba.

**Contexto:**
- `demo-automation/helpers/human.ts:waitDialogClosed()` reescrita para:
  1. Esperar vía `waitForFunction` a que TODOS los `.q-dialog__backdrop`
     tengan `opacity:0` o `display:none` o `visibility:hidden`.
  2. Pasar por TODOS los backdrops restantes en el DOM y setearles
     `pointer-events:none` (sin removerlos para no confundir a Vue).
- Esto evita que Quasar deje un backdrop "fantasma" post-animación
  interceptando clicks en la página siguiente.

**Reproducción para verificar:**
1. Resetear + correr V1 completo.
2. Al llegar a `flowCrews()`, el click sobre `td.cell` debe funcionar sin
   `TimeoutError`. Antes del fix, el click fallaba con el mensaje
   `<div class="q-dialog__backdrop fixed-full"> subtree intercepts pointer events`.

**Estado:** RESUELTO 2026-04-25 — verificado E2E con V1 verde
(flowCrews completó 222.9s sin TimeoutError de backdrop).

---

## 2026-04-22 — Riesgo: labels ambiguos en forms no scope-ados — minor

**Síntoma:** varios forms del onboarding V2/V3/V4 tienen labels repetidos
entre secciones (p.ej. "Código" aparece en Equipment, Lubricant, Plan,
Procedure, Work Order — cada uno en su propia página/dialog). Si el
`fillLabeled(page, 'Código', x)` se ejecuta cuando hay múltiples "Código"
visibles en el DOM, `getByLabel` matchea el primero por orden DOM.

**Contexto:**
- En V2 y V3, los forms son página completa (no dialog), así que `fillLabeled`
  sin scope va al label visible del form principal — funciona.
- En V2 alarmas SCADA hay 2 dialogs apilados (alarm + new tag). El new tag
  dialog se localiza con `page.locator('.q-dialog:visible').last()` (LIFO en
  z-index, el último visible es el de arriba).

**Reproducción para verificar:**
- V2 paso 3 (alarmas SCADA inline-create): si el helper escribe el `tag_name`
  en el campo "Descripción" del alarm dialog en vez del campo "Nombre del tag"
  del new-tag dialog, el match scope falló.

**Root cause hipotético:** `humanSelectOption` y `fillLabeled` resuelven el
label cada vez con `getByLabel`. Para dialogs apilados, el orden DOM puede no
coincidir con el orden visual / z-index.

**Workaround pre-aplicado:** scope explícito al `Locator` del dialog correcto
(`.q-dialog:visible.last()`).

**Fix propuesto:** agregar `data-testid` a los q-dialogs de SCADA
inline-create-tag y alarm-config (testids: `scada-alarm-dialog`,
`scada-new-tag-dialog`). El helper apunta al testid en vez de heurísticas
de orden DOM.

**Estado:** ABIERTO (no observado todavía; preventivo).

---

## 2026-04-22 — Riesgo: V5 no completa OTs (no hay failure/cause/remedy codes) — minor

**Síntoma:** `v5-tech-daily.ts` solo abre las OTs del técnico y las inicia.
No las cierra porque el dialog de "Completar" pide failure_code, cause_code,
remedy_code obligatorios (códigos de la taxonomía de fallas que no estamos
sembrando en el onboarding).

**Contexto:**
- `WorkOrderDetailPage.vue:529-558` — el complete dialog pide los 3 códigos.
- `v5-tech-daily.ts` deliberadamente termina antes de "Completar OT" para
  no chocar con campos vacíos.

**Workaround aplicado:** narrativa del video V5 muestra "el técnico
ejecuta su jornada" y termina con la OT en progreso, no completada. Las
OTs cerradas + métricas en el dashboard del super quedan para una fase
posterior (V6 hipotética: super revisa cierre semanal).

**Fix propuesto:**
- Opción A: V3 (planes) sembrar también la `FailureTaxonomy` con 3 códigos
  básicos (FAIL-LUB, CAUSE-WEAR, REMEDY-CHANGE). Después V5 puede cerrar
  las OTs de verdad.
- Opción B: management command `seed_demo_andina_taxonomy` invocado por
  preflight del onboarding antes de V1. Mismo efecto, más limpio.

**Estado:** ABIERTO (intencional para V1; revisitar si V5 necesita cerrar OTs).

---

## 2026-04-22 — V1 SCADA sources: labels "Puerto entrada/salida" sin "de" — minor

**Síntoma:** durante `flowAdminScadaSources()`, los campos `Puerto entrada` y
`Puerto salida` quedaron vacíos en el form (visible en screenshot del usuario:
ambos `q-input` aparecen sin valor mientras Host / IP sí está). El script no
devolvió error porque cada `fillLabeled` está envuelto en `.catch(() => {})`.

**Contexto:**
- `demo-automation/scripts/onboarding/v1-setup.ts:flowAdminScadaSources()` usaba
  `'Puerto de entrada'` y `'Puerto de salida'`.
- Labels reales (i18n/es.json:scadaSource.inputPort/outputPort) son
  `'Puerto entrada'` y `'Puerto salida'`, sin "de".
- `getByLabel(label, { exact: false })` matchea por substring; `'Puerto de entrada'`
  NO es substring de `'Puerto entrada'` (es más largo), así que el match falla.

**Reproducción:** correr V1 antes del fix → ver screenshot del dialog "Nuevo
sistema" con puertos vacíos pero el resto lleno.

**Root cause:** typo en las strings del script. El `.catch(() => {})` enmascaró
el error.

**Workaround aplicado:** fix directo a las strings.

**Fix propuesto:** usar SIEMPRE constantes derivadas de los archivos de i18n
para evitar drift, o agregar `data-testid` a los inputs del scada source form.

**Estado:** RESUELTO en este mismo commit.

---

## 2026-04-22 — V1 backdrop fantasma con aria-hidden no neutralizado por waitDialogClosed — major

**Síntoma:** segunda corrida de V1 falló en `flowCrews()` con el MISMO error
de backdrop interceptando clicks que la entrada original "Cuadrillas:
q-dialog__backdrop intercepta clicks", a pesar de que aplicamos un fix.

**Contexto:**
- El backdrop reportado por Playwright es `<div tabindex="-1" aria-hidden="true"
  class="q-dialog__backdrop fixed-full">` dentro de `<div id="q-portal--dialog--1">`.
- Mi fix anterior (commit 4a663ea) sólo neutralizaba backdrops con opacity:0,
  display:none o visibility:hidden — pero este backdrop estaba "visible" en CSS
  computado (sin style overrides), solo aria-hidden.
- Playwright lo veía como "element is visible, enabled and stable" y reintentaba
  60 veces hasta el timeout de 30s.

**Reproducción:** correr V1 hasta `flowCrews()`. El click sobre `td.cell` falla
con timeout 30000ms y "subtree intercepts pointer events".

**Root cause:** Quasar deja el backdrop del último q-dialog cerrado en el portal
con `aria-hidden="true"` pero sin tocar styles. El backdrop tiene
`pointer-events: auto` por default del CSS de la clase `.q-dialog__backdrop`.

**Workaround aplicado:**
1. `waitDialogClosed()` ahora también considera "cerrado" un backdrop con
   `aria-hidden="true"` en él o en su `.q-dialog` padre.
2. Nuevo helper `neutralizeStaleBackdrops()` exportado para uso preventivo.
3. Nuevo helper `forceClearAllBackdrops()` (versión nuclear) para usar en
   navegaciones críticas. Se llama explícitamente al entrar a `/crew` justo
   después de `page.goto('/crew')`.

**Fix propuesto upstream:** abrir issue en Quasar 2.x sobre backdrop residual
en portal después de dialog hide cuando el route cambia mid-transición.

**Estado:** RESUELTO 2026-04-25 — verificado E2E con V1 verde
(forceClearAllBackdrops al entrar a /crew evita TimeoutError).

---

## 2026-04-22 — V1 flowTeam: q-select de Rol usa enum crudo, no labels — major

**Síntoma:** en `flowCrews()` el diálogo "Asignar técnico a cuadrilla" muestra
"No hay técnicos disponibles en el pool." y el selector queda `:disable`. Los
6 usuarios de TEAM fueron creados en `flowTeam()` pero ninguno aparece como
TECHNICIAN (o ni siquiera se crearon).

**Contexto:**
- `frontend/src/pages/team/TeamManagementPage.vue:26-32` — `ROLE_OPTIONS` es
  un array de enum strings crudos: `['SUPERINTENDENT', 'PLANNER', 'SUPERVISOR',
  'TECHNICIAN', 'VIEWER']`.
- El `q-select` NO usa `emit-value` / `map-options`; el menu muestra los enum
  values LITERALES como labels visibles.
- Mi script usaba `humanSelectOption(page, 'Rol', 'Técnico')` — "Técnico" no
  es substring de "TECHNICIAN", así que el match contra `.q-menu .q-item`
  fallaba. El `.catch(() => {})` lo silenciaba.

**Reproducción:**
1. Correr V1 pre-fix. Observar que `flowTeam` tarda ~200s para 6 usuarios
   (~33s/u) por los timeouts de 5s de humanSelectOption.
2. Ir a /crew — matrix sin columna de supervisor (Ana quedó con role default
   TECHNICIAN del openCreate(), no SUPERVISOR).
3. Click en celda → dialog con pool vacío (posiblemente los usuarios ni se
   crearon por 400 de división required).

**Root cause:** typo semántico (labels traducidos vs enum crudo) + error
silencioso por `.catch(() => {})`.

**Workaround aplicado:**
1. flowTeam usa `user.role` directo como label (SUPERVISOR, PLANNER, TECHNICIAN).
2. Quitamos `.catch()` del humanSelectOption del Rol — si falla ahora lanza,
   safeFlow aborta la fase, y el error queda visible.
3. Agregamos selección de División (por código FDA) porque el backend puede
   exigirla.
4. Tras Guardar detectamos si el toast es negativo y logueamos el motivo
   (username taken, 400 etc.) en vez de avanzar ciegamente.

**Fix propuesto upstream:**
- En TeamManagementPage.vue, cambiar `ROLE_OPTIONS` por un array de objetos
  `{ label, value }` con traducciones — así cualquier consumidor (demo,
  tests) usa labels consistentes.
- Agregar `data-testid="team-role-select"` para disambiguación.

**Estado:** RESUELTO 2026-04-25 — verificado E2E con V1 verde (audit
6/6 usuarios OK con role + is_active correctos).

---

## 2026-04-23 — UserListSerializer no expone `is_active` — blocker para crew + audit — blocker

**Síntoma:** `flowTeam` crea los 6 usuarios correctamente y el role se setea
bien en DB (confirmado con admin shell). Pero `/crew` muestra "No hay técnicos
disponibles en el pool." y la auditoría del script reporta `is_active=false`
para todos, a pesar de que los usuarios están activos.

**Contexto:**
- `accounts/serializers.py:22-31` — `UserListSerializer.Meta.fields` NO
  incluye `is_active`. Solo lo incluyen `UserCreateUpdateSerializer` y la
  detail view.
- El endpoint `GET /api/v1/auth/users/` usa `UserListSerializer` (via
  `get_serializer_class()` en la viewset cuando `self.action == 'list'`).
- Frontend: `CrewManagementPage.vue:52-56` filtra
  `u.role === 'TECHNICIAN' && u.is_active && ...`. Como `is_active` viene
  `undefined`, el filtro es `undefined && ...` → falsy → pool vacío para
  TODOS los usuarios, incluso los técnicos activos.
- Adicionalmente, el script de onboarding usa el mismo endpoint en
  `auditTeamRoles`; como `u.is_active` es `undefined` y `!undefined === true`,
  el audit loguea "is_active=false" (false positive) y oculta el problema real.

**Reproducción:**
1. `POST /auth/users/` con `is_active: true` → backend guarda user con is_active=True.
2. `GET /auth/users/?page_size=200` → resultados sin campo `is_active`.
3. Frontend / audit consumen los resultados y fallan.

**Root cause:** campo faltante en el serializer de lista — lo omiten por
higiene de payload pero rompe consumidores que dependen del flag.

**Fix aplicado:** agregar `is_active` al fields de `UserListSerializer`.
Adicionalmente, `auditTeamRoles` ahora hace fallback al endpoint detail
(`/auth/users/:id/`) cuando `is_active` no viene en la lista — así el audit
es robusto si alguien revierte accidentalmente el fix del serializer.

**Estado:** RESUELTO en este commit.

---

## 2026-04-23 — UserDetailSerializer + EquipmentListSerializer omiten is_active — minor preventivo

**Síntoma:** auditoría derivada del bug blocker de `UserListSerializer`:
otros serializers de la misma app y de `assets` siguen el mismo anti-patrón
(modelo tiene `is_active`, serializer de read no lo expone). No hay
consumidores frontend que bloqueen por este hoy, pero:
- `UserDetailSerializer` (+ `UserMeSerializer` que hereda de él) lo omiten.
  Si algún día `/auth/me/` se usa para checks de `is_active` en el cliente,
  fallará silenciosamente con undefined.
- `EquipmentListSerializer` lo omite. `EquipmentListPage.vue` filtra por
  `status` (no `is_active`) hoy, así que no rompe; pero si se agrega un
  filtro "mostrar inactivos" del lado cliente, rompería.

**Contexto:**
- `accounts/serializers.py:45-50` — UserDetailSerializer fields.
- `assets/serializers.py:147-152` — EquipmentListSerializer fields.
- Otros (lubrication, maintenance, predictive, shifts, shutdowns, core)
  revisados: todos incluyen `is_active` en sus serializers de lista.

**Fix aplicado:** agregar `is_active` a los dos serializers. Cambio aditivo,
sin breaking changes para consumidores existentes.

**Fix propuesto upstream:** convención del repo: cualquier ModelSerializer
cuyo modelo tenga `is_active` debe incluirlo en `fields`. Idealmente
capturar con un test de meta-consistencia
(`accounts/tests.py:test_list_serializers_expose_is_active`) que itere
los serializers y verifique.

**Estado:** RESUELTO en este commit (preventivo, sin bug activo).

---

## 2026-04-23 — flowCrews gastaba 300s en timeouts cuando el pool estaba vacío — minor

**Síntoma:** con el bug del `UserListSerializer` sin fix, flowCrews tomaba
~300s porque cada iteración (4 asignaciones) gastaba 30s en
humanSelectOption del Técnico (pool vacío → menú nunca matchea → timeout)
× 4 + buffers. Una corrida fallida tardaba 5 min antes de reportar problema.

**Contexto:**
- `demo-automation/scripts/onboarding/v1-setup.ts:flowCrews()`.
- humanSelectOption timeout = 5s para el menu, pero cada iteración
  acumulaba tech select + button + toast + dialog-close waits.

**Fix aplicado:**
1. Pre-check al inicio de flowCrews: si el hint "No hay técnicos disponibles
   en el pool" es visible, aborta la fase con un error explícito. Ahorra
   ~300s.
2. Removí `.catch(() => {})` de las llamadas críticas (humanSelectOption
   del Técnico + clickButton del Asignar). Si fallan, safeFlow re-lanza,
   el run aborta y el log muestra la causa real.

**Estado:** RESUELTO.

---

## 2026-04-23 — humanSelectOption brittle con devtools abiertas / viewport reducido — minor

**Síntoma:** `locator.click: Timeout 30000ms exceeded` en
`humanSelectOption → humanClick(option)` al intentar seleccionar
'TECHNICIAN' en la tercera iteración de `flowTeam` (primer técnico). Las
dos iteraciones previas (SUPERVISOR, PLANNER) habían funcionado, lo que
confirma que el fix del rol (f727825) sí quedó aplicado.

**Contexto:**
- El usuario tenía abiertas las herramientas de desarrollador del navegador
  mientras el script corría.
- DevTools comprime el viewport útil; el portal `.q-menu` (`position: fixed`)
  queda parcial o totalmente off-screen.
- `getByText(optionText).first()` en un q-menu apunta al `.q-item__label`,
  que en Quasar tiene `pointer-events: none` por default — el click intenta
  pasarse al elemento debajo y falla con timeout de estabilidad.

**Reproducción:**
1. `npm run onboarding:v1` con Chrome devtools abiertas (F12) en la ventana
   del browser lanzada por Playwright.
2. Al llegar a la iteración TECHNICIAN del flowTeam, el click timeoutea.

**Root cause:** combinación de viewport reducido por devtools + target de
click sobre un elemento no-clickable (pointer-events:none).

**Workaround aplicado:**
1. `humanSelectOption` ahora apunta al `.q-item` wrapper directamente (que
   sí es clickable) cuando encuentra match; fallback al `getByText` previo.
2. Cadena de fallbacks para el click:
   - `click()` normal con timeout 5s.
   - `click({ force: true })` saltando checks de estabilidad/visibilidad.
   - `ArrowDown + Enter` como último recurso (teclado funciona aunque el
     elemento esté off-screen).

**Fix propuesto:** documentar en el README que devtools abiertas comprometen
la grabación (no solo por geometría — tooltips de devtools disparan hovers
espurios que pueden fallar clicks de Playwright).

**Estado:** RESUELTO 2026-04-25 — fallback chain verificado E2E con
V1+V2+V3+V4+V5 verde (sin devtools abiertas).

---

## 2026-04-25 — fillMaskedTime: selector buscaba descendant `<input>` inexistente — blocker

**Síntoma:** V1 corría "verde" (✓ Turnos 100s) pero los 3 turnos quedaban
en DB con defaults `07:00-19:00` del `openCreate()`. El `fillMaskedTime`
con `data-testid` (FIX_APLICADO previo del 2026-04-22) NO commiteaba
nada. Cuando saqué los `.catch(() => {})` envolventes, V1 falló con
`locator.waitFor: Timeout 5000ms exceeded — waiting for locator(...
[data-testid="shift-start-time"] input).first() to be visible`.

**Contexto:**
- [helpers/human.ts:301](../demo-automation/helpers/human.ts#L301) usaba
  `root.locator('[data-testid="${testid}"] input').first()` (descendant).
- Quasar 2 propaga el `data-testid` directamente al `<input>` nativo
  (clase `q-field__native`), NO al wrapper. Confirmado con dump del
  DOM: `tag: INPUT, testid: shift-start-time, hasInputDescendant: no`.
- El selector buscaba un input HIJO de un input — siempre 0 matches.

**Reproducción:**
1. `npm run onboarding:v1` con el helper viejo.
2. `Shift "Turno Día".start_time` queda en `07:00:00` end `19:00:00`
   (defaults del form), no `07:00-15:00` que pide data.ts.

**Root cause:** asumimos sin verificar que Quasar pondría el data-testid
en un wrapper. La verdad: Quasar lo pasa al input nativo.

**Fix aplicado:**
- [helpers/human.ts:301](../demo-automation/helpers/human.ts#L301) →
  `root.locator('[data-testid="${testid}"]').first()` (sin descendant).
- [v1-setup.ts:441-447](../demo-automation/scripts/onboarding/v1-setup.ts#L441-L447)
  removidos los `.catch(() => {})` envolventes para fail-fast.

**Estado:** RESUELTO a870a42. V1 verde E2E confirmado: Turno Día
07:00-15:00, Tarde 15:00-23:00, Noche 23:00-07:00.

**Convención derivada (memoria):** en Quasar 2, `data-testid` puesto en
un `<q-input>` se propaga al `<input>` nativo. Selectores Playwright
deben ser `[data-testid="x"]` directo, NO `[data-testid="x"] input`.

---

## 2026-04-25 — Equipment.code y qr_code unique=True global rompe multi-tenant — blocker

**Síntoma:** V2 flowEquipment falló al crear el primer equipo CHP-001
con `code: Ya existe un equipo con este código`. Pero ANDINA tenía 0
equipos. La row "duplicada" estaba en MDN (otro tenant) — Equipment.code
es unique GLOBAL, no per-tenant.

**Contexto:**
- [assets/models.py:45](../assets/models.py#L45) — `code = CharField(unique=True)` global.
- [assets/models.py:63](../assets/models.py#L63) — `qr_code` también unique global.
- El `validate_code` del [EquipmentWriteSerializer](../assets/serializers.py) tampoco scope-aba per-tenant
  (filtraba `Equipment.objects.filter(code=...)` sin company).
- Con `seed_chancado_demo` poblado en MDN, los 16 codes que data.ts
  pedía para ANDINA ya existían en MDN → 16/16 conflicts.

**Reproducción:**
1. `python manage.py shell -c "from assets.models import Equipment; print(Equipment._meta.get_field('code').unique)"` → True.
2. POST a `/api/v1/equipment/` con `code='CHP-001'` desde un tenant
   distinto al que ya tiene CHP-001 → 400 "Ya existe".

**Root cause:** anti-patrón cross-app — el repo tiene FK indirecta a
Company vía area.division.company, pero el field `code` se trata como
identificador global.

**Fix aplicado:**
- [assets/models.py](../assets/models.py): removido `unique=True` de `code` y `qr_code`.
- [assets/serializers.py:212-238](../assets/serializers.py#L212-L238): nuevo helper `_exists_in_company` y
  `validate_code` / `validate_qr_code` per-tenant via
  `area__division__company_id == request.user.company_id`.
- Migración aditiva [assets/migrations/0005_remove_equipment_code_qr_unique_global.py](../assets/migrations/0005_remove_equipment_code_qr_unique_global.py).
- 26 tests de assets verdes (incluyendo `test_duplicate_code_fails`
  que valida unique-in-same-company sigue rechazando).

**Estado:** RESUELTO c724b97.

**Convención derivada (memoria):** modelos multi-tenant NUNCA llevan
`code unique=True` global. Usar `unique_together` con company directo
o validación per-tenant en el serializer cuando la FK es indirecta.

---

## 2026-04-25 — MeasurementPoint.code unique global + location_description required pero no en form — blocker

**Síntoma:** Después de fixear Equipment.code, V2 flowMeasurementPoints
falló con `400: technique: required, location_description: required`.
El form Vue de MP NO tiene campo "location_description" pero el backend
lo exige.

**Contexto:**
- [predictive/models.py:201](../predictive/models.py#L201): `code = CharField(max_length=30, unique=True)`
  — mismo anti-patrón que Equipment.
- [predictive/models.py:202](../predictive/models.py#L202): `location_description = TextField()` sin
  null=True/blank=True/default → required.
- [frontend/src/pages/equipment/EquipmentPredictiveTab.vue](../frontend/src/pages/equipment/EquipmentPredictiveTab.vue)
  expone code/name/technique/parameter/unit/alarm_type pero NO
  location_description. Cualquier usuario que crea un MP desde la UI
  recibe 400 silente.

**Root cause:** el frontend del form quedó desincronizado del modelo
backend (probablemente el field se agregó en algún refactor sin
actualizar el form Vue).

**Fix aplicado:**
- [predictive/models.py:201](../predictive/models.py#L201): quitar `unique=True` del code.
- [predictive/models.py:202](../predictive/models.py#L202): `location_description = TextField(blank=True, default='')`.
- [predictive/serializers.py:246-256](../predictive/serializers.py#L246-L256): `validate_code` per-tenant via
  `equipment__area__division__company_id == self._company_id()`.
- Migración [predictive/migrations/0009_mp_code_per_tenant_and_optional_location.py](../predictive/migrations/0009_mp_code_per_tenant_and_optional_location.py).
- 72 tests de predictive verdes.

**Estado:** RESUELTO 398d292. **Pendiente (TODO-POST-VIDEO):** agregar
el field `location_description` al form Vue cuando se quiera capturarlo
del usuario (UX completa).

---

## 2026-04-25 — LubricantCatalog.application required pero el frontend no marca con `*` — major

**Síntoma:** V2 flowLubricants corría "verde" (✓ Catálogo de lubricantes
91s) pero 0 lubricantes en DB de ANDINA. El `.catch(() => {})` post-Save
silenciaba el toast negativo `application: Este campo no puede estar en
blanco`.

**Contexto:**
- [lubrication/models.py:28](../lubrication/models.py#L28): `application = CharField(max_length=200)` sin blank=True
  → required.
- El form Vue del catálogo de lubricantes expone "Aplicación" pero NO la
  marca con asterisco `*` (no tiene `:rules` cliente-side).
- Quien llena el form sin Aplicación recibe 400 silente.

**Root cause:** validación cliente del form fuera de sync con required
del backend.

**Fix aplicado:**
- [demo-automation/scripts/onboarding/data.ts](../demo-automation/scripts/onboarding/data.ts):
  agregado `application` a LubricantSpec con valores apropiados para los 3 lubricantes.
- [demo-automation/scripts/onboarding/v2-assets.ts](../demo-automation/scripts/onboarding/v2-assets.ts):
  fillLabeled('Aplicación', ...) en flowLubricants.
- Reemplazo masivo `waitForToast(any).catch()` → `expectToastPositive`
  en V2 + V3 + V4 para no silenciar más este tipo de bug.

**Estado:** RESUELTO en script (commit 43836e9). **Pendiente
(TODO-POST-VIDEO):** marcar "Aplicación" como `*` en el form Vue +
agregar `:rules="[required]"` para que el validador cliente lo capture
antes del POST.

---

## 2026-04-25 — PredictiveTechnique catalog sin seed automático bloquea creación de MPs — major

**Síntoma:** V2 flowMeasurementPoints fallaba en `humanSelectOption('Técnica',
'Vibración')` — el q-select del Técnica estaba vacío porque ANDINA tenía
0 PredictiveTechnique en catálogo. Sin esto el FK technique era null y
los MPs no se creaban.

**Contexto:**
- `PredictiveTechnique` es un catálogo per-tenant (ver
  [predictive/models.py](../predictive/models.py)). El management command `seed_chancado_demo`
  los crea para MAD/MDN, pero el `reset_demo_andina_tenant` no lo
  invoca para ANDINA.
- El form de MP requiere FK technique (lo confirma OPTIONS del endpoint
  POST `/api/v1/predictive/points/`).

**Root cause:** falta de seed o de UI guidance para crear el catálogo
antes de los MPs.

**Workaround aplicado:** nuevo `flowPredictiveTechniques` en V2 que
crea las 4 técnicas (VIB, TERM, OIL, ULT) via UI antes de los MPs.
Idempotente: skip si la técnica ya existe (probe API antes de crear).

**Estado:** WORKAROUND (43836e9). **Pendiente (TODO-POST-VIDEO):**
management command `seed_predictive_techniques --company ANDINA` (o
agregar a `reset_demo_andina_tenant` la creación de técnicas básicas)
para no depender del flow Playwright.

---

## 2026-04-25 — q-expansion-item de Quasar agregado COLAPSADO por default — major

**Síntoma:** V3 flowPlans falló con `locator.waitFor: ... Intervalo
resolved to hidden <input>`. El campo "Intervalo (días)" estaba en el
DOM pero hidden. Idem flowProcedure con "Descripción" del step recién
agregado.

**Contexto:**
- [MaintenancePlanFormPage.vue:263](../frontend/src/pages/maintenance/MaintenancePlanFormPage.vue#L263) usa `<q-expansion-item>` para
  cada trigger. El inicial del trigger viene COLAPSADO.
- Idem el procedure builder con steps.
- El comment del script viejo decía "el trigger viene expandido por
  defecto" — falso.

**Reproducción:**
1. `npm run onboarding:v3` pre-fix.
2. Falla en `fillLabeled(page, 'Intervalo', ...)` con timeout 10s.

**Root cause:** asunción incorrecta sobre comportamiento default de
Quasar.

**Fix aplicado:** nuevo helper [`expandLastExpansionItem`](../demo-automation/helpers/human.ts)
que clickea el header del último `.q-expansion-item` si no tiene la
clase `q-expansion-item--expanded`, y espera a que la animación termine.
Llamado en V3 después de cada `Agregar trigger` y `Agregar paso`.

**Estado:** RESUELTO 43836e9 — verificado E2E con V3 verde (5/5 plans
+ 1 procedure con 8 steps).

**Convención derivada (memoria):** en Quasar 2, el `<q-expansion-item>`
recién agregado a una lista NUNCA viene expandido. Hay que abrirlo
explícitamente antes de tocar inputs internos.

---

## 2026-04-25 — FAB del Asistente IA tapa botones del card inferior derecho — major

**Síntoma:** V3 flowPlans falló con `<button class="...q-btn--fab ai-fab">…</button>
intercepts pointer events` al intentar clickear "Guardar". Mi primer
intento fue `clickButton({force: true})` — pero ESO clickea el FAB
(mayor z-index) en lugar del Guardar real, abriendo el diálogo del
Asistente IA encima del form.

**Contexto:**
- El componente del Asistente IA monta un `<q-btn class="q-btn--fab ai-fab">`
  position:fixed bottom-right en CADA página del MainLayout.
- Coincide con el área del botón "Guardar" que vive en el footer del
  card de form.
- `force: true` en Playwright NO bypasea el z-index — solo skip los
  hit-test/visibility checks. El click real cae sobre el elemento
  visualmente arriba.

**Root cause:** el FAB tapa botones críticos del demo. UX cuestionable
(podría ocultarse cuando hay un form abierto).

**Fix aplicado:** [`clickButton({force: true})`](../demo-automation/helpers/human.ts) ahora
oculta temporalmente el FAB con `display: none` antes del click forzado
y lo restaura después. Aplicado en V3 + V4 para los Guardar críticos.

**Estado:** RESUELTO 43836e9 — V3 verde (5 planes guardados).
**Pendiente (TODO-POST-VIDEO):** UX improvement frontend — esconder el
FAB del Asistente IA automáticamente cuando hay un form/dialog activo
en pantalla.

---

## 2026-04-25 — OilThresholdSpec.parameter strings ambiguos causaban duplicates — minor

**Síntoma:** V2 flowOilThresholds creó solo 2 de 4 umbrales. El 3ro
falló con `non_field_errors: Los campos lubricant, parameter deben formar
un conjunto único`.

**Contexto:**
- data.ts tenía `parameter: 'Viscosidad 40°C'` con
  `typeToSearch: param.slice(0, 3) = 'Vis'`.
- En el menú había "VISCOSITY_40" y "VISCOSITY_100" — ambos matchean "Vis".
- humanSelectOption clickeaba el primero (orden alfabético: VISCOSITY_100),
  el catch fallback intentaba mapear a 'VISCOSITY_40' que ya estaba
  seleccionado el _100 → mismo lubricant + parameter ya existente → 400.

**Fix aplicado:** [data.ts](../demo-automation/scripts/onboarding/data.ts) ahora usa los codes exactos del enum backend
(TAN, WATER, VISCOSITY_40) en vez de descripciones libres. El flow
elimina el typeToSearch y el mapeo fallback.

**Estado:** RESUELTO 43836e9.

---

## 2026-04-25 — fillLabeled timeoutea cuando un loader/skeleton tapa el input — minor

**Síntoma:** V3 flowPlans tomó 30s en `scrollIntoViewIfNeeded` del
primer `fillLabeled('Código')`. El input existía y era visible al probe
posterior, pero al primer intento estaba tapado por el loader que
mostraba mientras la página fetchaba la lista de equipos.

**Fix aplicado:**
1. [helpers/human.ts](../demo-automation/helpers/human.ts) `fillLabeled` ahora hace
   `await field.waitFor({ state: 'visible', timeout: 10000 })` ANTES
   del scrollIntoViewIfNeeded.
2. [v3-plans.ts](../demo-automation/scripts/onboarding/v3-plans.ts) flowPlans/flowProcedure agregan
   `await page.waitForLoadState('networkidle', { timeout: 8000 })` después
   del page.goto para esperar que los selects pueblen sus opciones antes
   del primer fillLabeled.

**Estado:** RESUELTO 43836e9.

---

## 2026-04-25 — vue-i18n compilation error: `Viscosidad @40°C` interpreta `@` como link — minor

**Síntoma:** consola del browser muestra repetidamente:
```
Message compilation error: Invalid linked format
1  |  Viscosidad @40°C
   |              ^
Message compilation error: Unexpected lexical analysis in token: '40°C'
```
No bloquea funcionalmente (las strings se renderizan literalmente en
algunos sitios), pero ensucia la consola y vue-i18n puede fallar al
interpolar esa key en otros contextos.

**Contexto:**
- vue-i18n usa `@:` y `@.` para "linked messages". Cualquier `@` no
  escapado en una key es interpretado como sintaxis de link.
- Las keys afectadas viven en algún `i18n/es.json` del lubricantes/oil
  analysis (no localizadas todavía).

**Fix propuesto:** escapar `@` con backslash (`Viscosidad \@40°C`) o
cambiar el texto a `Viscosidad a 40°C`/`Viscosidad 40 °C` para evitar
el carácter problemático.

**Estado:** ABIERTO menor (no bloquea el video).

---

## 2026-04-25 — V5 flow no transiciona OTs a IN_PROGRESS — minor

**Síntoma:** V5 corre 53s sin error, dashboard y lista de OTs se
muestran correctamente, pero las 5 OTs quedan en `status=PLANNED` en
DB. El `clickButton('Iniciar')` o no encuentra el botón o el botón
está deshabilitado.

**Contexto:**
- [v5-tech-daily.ts](../demo-automation/scripts/onboarding/v5-tech-daily.ts) `openAndStartWorkOrder` usa
  `findWorkOrderIdByTitle` para localizar la OT y después intenta
  `getByRole('button', { name: /Iniciar$/ }).first()` con
  `isVisible({ timeout: 2000 })` — silencioso si no aparece.

**Hipótesis:** el botón puede estar deshabilitado para PM_TIME hasta
que la fecha "Inicio ventana" sea pasada (V4 setea ventana `now()` para
las OTs forTechDemo). O el role no permite "Iniciar" en algún estado
intermedio.

**Workaround:** ninguno — el video V5 muestra dashboard + apertura de
detalle de OT, lo que cumple narrativamente para demo. Las
transiciones reales se pueden disparar via API o desde la UI manual.

**Root cause confirmado (2026-04-25):** `WorkOrderDetailPage.vue:318`
condiciona el botón "Iniciar" a `status === 'SCHEDULED'`. V4 dejaba
las OTs en PLANNED porque el `perform_create` del WorkOrderViewSet
NO dispara auto-transición — la auto-transición vive en el action
`assign` ([maintenance/views.py:259](../maintenance/views.py#L259)).

**Fix aplicado:** V4 ahora hace POST a `/work-orders/{id}/assign/`
post-create para forzar la transición a SCHEDULED. V5 entonces
encuentra el botón "Iniciar" y transiciona a IN_PROGRESS. Verificado
E2E: 3/3 OTs del técnico .01 en IN_PROGRESS post-V5 (las 2
institucionales en SCHEDULED por diseño).

**Estado:** RESUELTO commit pendiente del fix V4.

---

## 2026-05-04 — `seed_chancado_demo._reset` ProtectedError tras un reset previo fallido — major

**Síntoma:** `python manage.py seed_chancado_demo --reset`
revienta con
`django.db.models.deletion.ProtectedError: ... 'LubricationPoint.lubricant',
'LubricationExecution.lubricant_used'` y deja el seed a medio aplicar
(Company creada con 1 división, 5 áreas, pero 0 equipos / 0 planes /
etc.).

**Contexto:** [core/management/commands/seed_chancado_demo.py:178-184](../core/management/commands/seed_chancado_demo.py).
Se manifiesta cuando un seed previo falló a mitad de ejecución y dejó
LubricationExecution / LubricationPoint con su `equipment` ya borrado
(orphan), pero todavía con FK a `LubricantCatalog`.

**Reproducción:**
1. `python manage.py seed_chancado_demo --reset` (corre OK la primera vez).
2. Interrumpir o forzar un fallo a mitad (ej. Ctrl+C después de
   `Equipment: 16` pero antes de `Lubrication points: 9`).
3. Re-correr `python manage.py seed_chancado_demo --reset` →
   ProtectedError.

**Root cause:** `_reset()` filtraba LubricationExecution/Point por
`point__equipment__area__division__company`. Si un reset previo dejó
equipment borrados pero LubricationExecutions vivas con `point=None`
o `point.equipment=None`, el filtro no las captura, y al borrar
`LubricantCatalog.objects.filter(company=company)` levanta
ProtectedError porque siguen existiendo executions referenciándolo.

**Workaround aplicado:** ninguno — el bug se cerró antes de avanzar.

**Fix propuesto / aplicado:** filtrar las dos tablas por
`lubricant_used__company` y `lubricant__company` directamente (no por
chain via equipment), así un reset captura los huérfanos.

**Estado:** RESUELTO en el mismo commit que el bug siguiente.

---

## 2026-05-04 — `seed_chancado_demo._create_equipment_hierarchy` get_or_create sin scope tenant — blocker

**Síntoma:** Tras un reseed exitoso, `Equipment.objects.filter(
area__division__company__code='MDN').count()` devuelve 0, aunque el
seed imprimió `Equipment: 16`. Resultado: `carlos.munoz` (MDN
Superintendent) loguea OK pero el endpoint `/equipment/` devuelve
lista vacía → bloquea Prueba 4 del SMOKE-PHASE-1 (cross-tenant
isolation), porque sin un equipment_id MDN no se puede armar el
caso de cross-tenant.

**Contexto:** [core/management/commands/seed_chancado_demo.py:507-508](../core/management/commands/seed_chancado_demo.py).

**Reproducción:**
1. Tener al menos otro tenant con codes overlapping (ej. ANDINA,
   creado por `reset_demo_andina_tenant` o por la onboarding
   automation, con CHP-001 / CHS-201 / CHT-301... — los mismos
   prefixes que usa el chancado seed).
2. `python manage.py seed_chancado_demo --reset`.
3. Diagnóstico: `Equipment.objects.filter(code__startswith='CHP')`
   muestra los CHP en ANDINA, no en MDN.

**Root cause:** `Equipment.code` dejó de ser `unique=True` global
en sesiones previas (anti-pattern multi-tenant), pero **no** se
agregó `unique_together (area, code)` ni `(company, code)` en su
lugar — la unicidad por tenant vive solo en el serializer
(`_exists_in_company`). El seed usaba
`Equipment.objects.get_or_create(code=code, defaults=dict(area=...))`,
que filtra solo por `code` global. Si ANDINA ya tenía un Equipment
con code='CHP-001', `get_or_create` retornaba ese equipment
(ANDINA) y `defaults['area']` nunca se aplicaba — MDN quedaba
con cero equipos. La línea de log "Equipment: 16" cuenta los 16
get_or_create que ejecutaron, no que se hayan creado en MDN.

**Workaround aplicado:** ninguno.

**Fix aplicado:** scopear `get_or_create` por `area=self.areas[area]`
además de `code=code`. Pasar `area` fuera de `defaults` para que sea
parte del filtro de búsqueda. Comentario inline apunta a esta entrada
de LOG-DEBUG.

**Sigue abierto en otros seeds:** revisar
[seed_sanitaria_demo.py](../core/management/commands/seed_sanitaria_demo.py)
y [seed_airport_demo.py](../core/management/commands/seed_airport_demo.py)
por el mismo patrón. Y también `Equipment` debería recibir un
`unique_together` apropiado en una migración futura — TODO.md.

**Estado:** RESUELTO (commit pendiente — fix de los dos bugs juntos).

---

## 2026-05-05 — 7 tests flaky por `date.today()` en setUp/asserts — major

**Síntoma:** 7 tests del backend fallaban de manera intermitente al
cruzar medianoche durante una sesión larga (descubierto durante
2.A.3, cuando la sesión cruzó del 2026-05-04 al 2026-05-05). Los
tests funcionaban perfecto recién creados pero rompían sin tocar
código si la corrida atravesaba un cambio de fecha.

**Contexto:**
- [accounts/tests.py:51](../accounts/tests.py#L51) — `AuthSecurityTests.test_logout_requires_refresh_token` (JWT iat/exp).
- [accounts/tests.py:619](../accounts/tests.py#L619) — `UserDivisionMembershipModelTests.test_expired_membership_drops_from_authorized`.
- [accounts/tests.py:834](../accounts/tests.py#L834) — `MeAndLogoutPermissionTests.test_logout_view_works_for_platform_admin` (JWT iat/exp).
- [accounts/tests.py:876](../accounts/tests.py#L876) — `UserRoleMembershipModelTests.test_expired_membership_excluded_from_effective_roles`.
- [accounts/tests.py:1077](../accounts/tests.py#L1077) — `UserRoleMembershipEndpointTests.test_superintendent_revokes_active_role_membership_softly` (server escribe `valid_until=date.today()`, assert lo compara contra `date.today()` cliente).
- [core/tests.py:366](../core/tests.py#L366) — `MultiRolePermissionTests.test_expired_membership_does_not_grant_access`.
- [maintenance/tests.py:2173](../maintenance/tests.py#L2173) — `PlanningProposalsEndpointTests.test_apply_supervisor_expired_additional_membership_forbidden`.

**Reproducción:**
1. Correr la suite alrededor de medianoche local (o cambiar `date`
   del sistema mid-test).
2. Algún test instancia `valid_until = date.today() - timedelta(days=1)`
   en setUp y luego re-evalúa `date.today()` dentro del test (o el
   server lo hace y el assert lo compara contra `date.today()` del
   cliente). Si las dos invocaciones caen en días distintos, el
   semantic check falla.

**Root cause:** uso de `date.today()` / `timezone.now().date()`
distribuido en setUp + lógica de servidor + asserts del test, sin
freezing. JWT tokens (iat/exp) tienen el mismo problema en los dos
tests de logout.

**Workaround aplicado:** ninguno hasta esta sesión — los tests se
re-corrían y "magicamente" pasaban (porque ya no se cruzaba
medianoche).

**Fix aplicado:** decorador `@freeze_time('2026-05-04T12:00:00Z')`,
con dos estrategias según la clase:
- **Class-level** en `UserDivisionMembershipModelTests` y
  `UserRoleMembershipModelTests` (todas sus tests usan `date.today()`
  relativo, congelar la clase entera es lo más limpio).
- **Method-level** en los tests `APITestCase`/Endpoint y de logout
  (evita side effects con JWT iat/exp y mantiene el patrón ya
  validado para `test_superintendent_revokes_active_role_membership_softly`):
  - `AuthSecurityTests.test_logout_requires_refresh_token`
  - `MeAndLogoutPermissionTests.test_logout_view_works_for_platform_admin`
  - `UserDivisionMembershipEndpointTests.test_superintendent_adds_membership`
  - `UserDivisionMembershipEndpointTests.test_cannot_link_with_inverted_date_range`
  - `UserRoleMembershipEndpointTests.test_superintendent_adds_role_membership`
  - `UserRoleMembershipEndpointTests.test_cannot_grant_with_inverted_date_range`
  - `UserRoleMembershipEndpointTests.test_superintendent_revokes_active_role_membership_softly`
  - `UserRoleMembershipEndpointTests.test_superintendent_hard_deletes_future_membership`
  - `MultiRolePermissionTests.test_expired_membership_does_not_grant_access`
  - `PlanningProposalsEndpointTests.test_apply_supervisor_expired_additional_membership_forbidden`

Se agregó `freezegun>=1.5,<2` a `requirements.txt` (no hay
`requirements-dev.txt` separado, dev y prod comparten el archivo;
CI ya instala desde ahí).

**Lección / convención para futuro:** cualquier test que dependa de
"ayer/hoy/mañana" relativos debe usar `@freeze_time` con una fecha
fija. NO usar `date.today()` directo en setUp si el test después va
a comparar contra `date.today()` reevaluado — el invariante se
rompe al cruzar medianoche.

**Estado:** RESUELTO (commit pendiente — `fix(tests): freezegun para
evitar flakiness cross-midnight`). Suite total: 513/513 verde.

---

## 2026-05-05 — UnorderedObjectListWarning en MaintenanceProcedureViewSet — minor

**Síntoma:** los tests con paginación que pegan a
`/api/v1/maintenance-procedures/` emiten en stderr la línea:

```
UnorderedObjectListWarning: Pagination may yield inconsistent
results with an unordered object_list:
<class 'maintenance.models.MaintenanceProcedure'> QuerySet.
```

Detectado en 2.A.6.b durante la corrida de
`MaintenanceProcedureWriteSerializer26bTests.test_planner_de_otro_tenant_no_ve_el_procedure`,
que hace `client.get('/api/v1/maintenance-procedures/')` y dispara
DRF pagination sobre el queryset.

**Contexto:**
- [maintenance/models.py:174-184](../maintenance/models.py#L174-L184) — `MaintenanceProcedure.Meta` solo
  declara `db_table='maintenance_procedure'`, sin `ordering`.
- [maintenance/views.py:526-540](../maintenance/views.py#L526-L540) — `MaintenanceProcedureViewSet.get_queryset`
  no aplica `.order_by(...)` antes de devolver.
- DRF `PageNumberPagination` advierte cuando un queryset sin
  ordering se pagina porque la división en páginas puede
  reordenar filas entre llamadas (no es determinístico).

**Reproducción:**
1. Correr `python manage.py test maintenance.tests.MaintenanceProcedureWriteSerializer26bTests --keepdb --settings=sentinel_cmms.settings_test`.
2. La salida incluye la línea `UnorderedObjectListWarning`.

**Root cause:** `MaintenanceProcedure` no tiene `Meta.ordering`.
Antes de 2.A.6.b el patrón heredado del FK `plan` daba un
ordering implícito vía `select_related('plan').order_by('plan__id')`
en algunos paths; al refactorizar el queryset a `filter(company=...)`
sin reemplazar ese ordering, la pagination perdió su anchor.

**Workaround aplicado:** ninguno — es minor y no rompe tests, solo
emite una advertencia. La paginación funciona; lo único es que
"puede ser inconsistente entre páginas" en DBs grandes.

**Fix propuesto:** agregar `Meta.ordering = ['name']` al modelo
`MaintenanceProcedure` en el commit de 2.A.6.c (mismo commit del
drop FK + rename, evita un commit aislado por una línea). El
`name` es estable y semánticamente útil para el listado.

**Estado:** ABIERTO — fix scheduled para 2.A.6.c.

---

## 2026-05-05 — Test SFC defensivo del payload save() de ProcedureBuilderPage diferido — minor

**Síntoma:** no hay un test automatizado que verifique que
`ProcedureBuilderPage.vue` arme el payload del POST/PUT a
`/maintenance-procedures/` SIN incluir `plan` en el body.

**Contexto:**
- [frontend/src/pages/maintenance/ProcedureBuilderPage.vue](../frontend/src/pages/maintenance/ProcedureBuilderPage.vue)
  función `save()` — el payload se arma directamente desde
  `form.value`. En 2.A.6.bb se eliminó `plan` del tipo
  `Procedure` y del initial state, así que TypeScript ya impide
  que `plan` esté en el payload por construcción. Pero un
  refactor futuro que reintroduzca `plan: ...` en `Procedure`
  (intencional o accidentalmente) volvería a mandar el campo y
  el backend respondería 400.
- Hoy la red de seguridad es: (1) `vue-tsc` falla si `plan` se
  agrega a `Procedure` sin estar en el form; (2) backend test
  `MaintenanceProcedureWriteSerializer26bTests.test_post_con_plan_en_body_returns_400`
  garantiza el 400 desde el server.

**Reproducción:** N/A (no es un bug activo, es ausencia de un
test defensivo).

**Root cause:** la convención del repo (memoria fija de
sesiones previas) es **no montar páginas pesadas Quasar en
vitest** — los tests viven a nivel store o helper puro, no a
nivel SFC. Montar `ProcedureBuilderPage.vue` en vitest
requeriría stub de Quasar plugin + vue-i18n + vue-router +
pinia + apiClient mock, lo cual no se justifica por un test
de 1 línea. El test del backend ya cubre el contrato HTTP.

**Workaround aplicado:** ninguno — la combinación de
`vue-tsc` + backend 400 da defensa razonable.

**Fix propuesto:** si se decide cambiar la convención y agregar
infra de SFC tests, el test sería: `mount(ProcedureBuilderPage)`,
trigger `save()` con un nombre, asertar que el `apiClient.post`
mock fue llamado con un objeto que NO tiene `plan`. Alternativa
liviana: extraer la armada del payload a un helper puro (ej.
`buildProcedurePayload(form: Procedure): SaveBody`) y testear el
helper sin montar la página.

**Estado:** DEFERIDO — sin acción por convención del repo. Se
re-evalúa si en algún momento la lógica del save() se torna no
trivial (ej. transformaciones, normalización, defaults
condicionales).

---

## 2026-05-05 — Seeds usan get_or_create con lookup `(plan, name)` — minor

**Síntoma:** 4 seeds (`seed_chancado_demo`, `seed_demo_data`,
`seed_airport_demo`, `seed_sanitaria_demo`) crean procedures
vía:

```python
MaintenanceProcedure.objects.get_or_create(
    plan=plan, name=proc_name,
    defaults=dict(company=plan.company, ...),
)
```

El lookup `(plan, name)` distingue procedures que comparten name
pero pertenecen a planes distintos (ej. "Inspección visual" para
PM-1 vs OVH-1).

**Contexto:**
- [core/management/commands/seed_chancado_demo.py:968](../core/management/commands/seed_chancado_demo.py#L968)
- [core/management/commands/seed_demo_data.py:556](../core/management/commands/seed_demo_data.py#L556)
- [core/management/commands/seed_airport_demo.py:439](../core/management/commands/seed_airport_demo.py#L439)
- [core/management/commands/seed_sanitaria_demo.py:1086](../core/management/commands/seed_sanitaria_demo.py#L1086)

Detectado en 2.A.6.b durante la verificación contra el
DeprecationWarning del shim — los 4 seeds no estaban en la
auditoría inicial porque buscaba `MaintenanceProcedure.objects.create(`
y ellos usan `get_or_create(`. Fixeados en el mismo 2.A.6.b
agregando `company=plan.company` al `defaults` para silenciar el
shim.

**Reproducción:**
- Correr `python manage.py seed_chancado_demo` (o cualquier seed).
- En 2.A.6.c, cuando se dropee la FK `MaintenanceProcedure.plan`,
  el lookup `plan=plan` dejará de existir y el seed romperá con
  `TypeError: 'plan' is an invalid keyword argument`.

**Root cause:** el lookup arg de `get_or_create` se basa en la FK
`plan` que va a desaparecer en 2.A.6.c.

**Workaround aplicado:** en 2.A.6.b, `company=plan.company` va al
`defaults` para que el shim de derivación quede silencioso. El
lookup sigue siendo `(plan, name)` — funciona durante la ventana
2.A.6.b → 2.A.6.c.

**Fix propuesto:** en 2.A.6.c, cambiar el lookup según la regla de
unicidad final:
- Si `MaintenanceProcedure` gana `unique_together = ('company', 'name')`:
  `get_or_create(company=company, name=name, defaults={...})`.
- Si la unicidad sigue por nombre solo dentro del seed (ej.
  `name=name, defaults={..., company=...}`): cuidado con conflictos
  cross-company (un seed corre por tenant → impacto bajo).

Decisión a tomar en 2.A.6.c basada en si introducimos
`unique_together` o no.

**Estado:** ABIERTO — fix scheduled para 2.A.6.c.

---

## 2026-05-11 — REDIS_URL no seteada en producción → cache Django sobre LocMemCache — major

**Síntoma:** el endpoint `/api/v1/health/` reportaba `redis: "unavailable"`
en producción pese a que el container Redis estaba healthy en
`docker compose ps` y Celery funcionando contra `redis://redis:6379/0`.
Bug primario (`django_redis` no instalado) cerrado en `hotfix/redis-health`
— commits `ede3b3d` (health público) y `3f36e77` (admin_views). Esta entrada
documenta la deuda real **secundaria** descubierta durante el hotfix.

**Contexto:**
- `sentinel_cmms/settings.py:240-254` — bloque `CACHES`:
  ```python
  _REDIS_URL = env('REDIS_URL', '')
  if _REDIS_URL:
      CACHES = {'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': _REDIS_URL}}
  else:
      CACHES = {'default': {'BACKEND': '...locmem.LocMemCache', 'LOCATION': 'sentinel-default'}}
  ```
- `docker-compose.prod.yml` (y `docker-compose.yml` base) **sólo** setean
  `CELERY_BROKER_URL=redis://redis:6379/0` y `CELERY_RESULT_BACKEND=...`,
  ninguno setea `REDIS_URL`.
- Convención documentada en el comentario de `settings.py:238`:
  `0 = Celery broker/result, 1 = Django cache`.

**Reproducción:**
1. En la VM the production VM: `docker compose exec backend python -c "from django.core.cache import cache; print(cache.__class__)"`.
2. Resultado actual: `<class 'django.core.cache.backends.locmem.LocMemCache'>`.
3. Esperado según la convención: `RedisCache` apuntando a DB 1.

**Root cause:** `REDIS_URL` no fue propagado al servicio backend (ni
celery-worker / celery-beat) en `docker-compose.prod.yml`. El branch
`else` de `settings.py` deja LocMem activo en prod.

**Implicancias:**
- DRF throttling cuenta por proceso (LocMem es local al worker gunicorn).
  Con N workers, un atacante tiene N× la cuota nominal antes de ser
  rate-limited. Aceptable para piloto, no para producción real.
- Cualquier feature que use `django.core.cache` para compartir estado
  entre workers (locks, dedup de tareas, sesiones cacheadas) falla
  silenciosamente.
- Reinicio de un worker pierde su cache local. Comportamiento aceptable
  para el alcance actual, pero invisible al observador.

**Workaround aplicado (hotfix actual):** el endpoint `/api/v1/health/`
ya no consulta `CACHES['default']` — pinguea directo al broker Celery
vía `redis.from_url(settings.CELERY_BROKER_URL).ping()`. Así reporta
fielmente que Redis-el-server está vivo, sin enmascarar la deuda de
config. La deuda **del cache Django** queda intacta.

**Fix propuesto (post-demo):**
1. Agregar `REDIS_URL: redis://redis:6379/1` al bloque `environment:` de
   los servicios `backend`, `celery-worker` y `celery-beat` en
   `docker-compose.prod.yml` (DB 1 según convención).
2. Redeploy y verificar `cache.__class__` == `RedisCache`.
3. Verificar que el throttle por IP empieza a contar compartido entre
   workers (ej. ráfaga de N+1 requests desde la misma IP devuelve 429
   antes que con LocMem).
4. Considerar mover a `django-redis` (con cliente nativo + soporte para
   pub/sub y locks distribuidos) si en algún momento se necesita más
   que cache simple. Hoy no es necesario — `django.core.cache.backends.redis.RedisCache`
   built-in alcanza.

**Estado:** ABIERTO — no bloquea el demo (Celery + DB van por su cuenta).
Fix scheduled para post-demo, en la misma sesión que se revise la
config de producción end-to-end.

