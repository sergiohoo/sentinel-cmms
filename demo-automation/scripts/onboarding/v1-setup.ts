/**
 * V1 — Setup organizacional de "Minera Demo Andina S.A."
 *
 * Narrativa:
 *   1. Admin se loguea y abre el wizard de nuevo cliente.
 *   2. Crea empresa + división + áreas + superintendente.
 *   3. Antes de ceder el control al super, el admin configura 3 fuentes
 *      SCADA en la tab SCADA del tenant view (Etapa F).
 *   4. Logout admin → login superintendente.
 *   5. Super invita al resto del equipo (supervisor + planner + 4 técnicos).
 *   6. Super define 2 turnos (A día, B noche).
 *   7. Super arma cuadrillas (asigna técnicos a Ana en ambos turnos).
 *
 * Viewport 1440x900. Video: ~10-12 min.
 */
import { chromium, type BrowserContext, type Page } from 'playwright'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import {
  clickButton,
  fillLabeled,
  fillMaskedTime,
  forceClearAllBackdrops,
  humanClick,
  humanPause,
  humanSelectOption,
  humanType,
  log,
  sleep,
  waitDialogClosed,
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { login, logout } from '../../helpers/session'
import { hideSubtitle, showSubtitle, subtitleBeat } from '../../helpers/subtitles'
import { AREAS, CREWS, PASSWORD, SCADA_SOURCES, SHIFTS, SUPER_USER, TEAM, TENANT } from './data'
import { preflight } from './preflight'

const VIEWPORT = { width: 1440, height: 900 }

// ─────────────────────────────────────────────────────────────────────────────
// Utilidades
// ─────────────────────────────────────────────────────────────────────────────

async function safeFlow(name: string, page: Page, fn: () => Promise<void>): Promise<void> {
  const started = Date.now()
  try {
    log(`▶ ${name}`)
    await fn()
    const dt = ((Date.now() - started) / 1000).toFixed(1)
    log(`  ✓ ${name} (${dt}s)`)
  } catch (err) {
    const dt = ((Date.now() - started) / 1000).toFixed(1)
    log(`  ✗ ${name} (${dt}s): ${(err as Error).message}`)
    await page
      .screenshot({
        path: `${config.screenshotsDir}/error_onboarding_v1_${name.replace(/\s+/g, '_')}.png`,
        fullPage: true,
      })
      .catch(() => {})
    // Para V1 un error es crítico porque las fases siguientes dependen
    // del tenant. Re-lanzamos.
    throw err
  }
}

async function apiAdminToken(page: Page): Promise<string | null> {
  return page.evaluate(() => localStorage.getItem('access_token'))
}

async function findTenantId(page: Page, code: string): Promise<string | null> {
  const token = await apiAdminToken(page)
  if (!token) return null
  const resp = await page.request.get(`${config.apiBaseUrl}/api/v1/admin/companies/?page_size=200`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!resp.ok()) return null
  const data = (await resp.json()) as { results?: Array<{ id?: string; code?: string }> }
  const found = (data.results ?? []).find(
    c => (c.code ?? '').toUpperCase() === code.toUpperCase(),
  )
  return found?.id ?? null
}

/**
 * Verifica vía API que todos los usuarios de TEAM fueron creados con el
 * rol esperado. Imprime un reporte de discrepancias. Usado como post-check
 * de flowTeam para detectar drift silencioso antes de llegar a flowCrews.
 */
async function auditTeamRoles(page: Page): Promise<void> {
  const token = await apiAdminToken(page)
  if (!token) {
    log('  (audit) sin token — saltando verificación de roles')
    return
  }
  // Incluimos inactivos para ver usuarios creados incluso si quedaron
  // desactivados por algún error de form.
  const resp = await page.request.get(
    `${config.apiBaseUrl}/api/v1/auth/users/?page_size=200&include_inactive=true`,
    { headers: { Authorization: `Bearer ${token}` } },
  )
  if (!resp.ok()) {
    log(`  (audit) GET /auth/users/ devolvió ${resp.status()}`)
    return
  }
  const data = (await resp.json()) as {
    results?: Array<{ id?: string; username?: string; role?: string; is_active?: boolean }>
  }
  const byUsername = new Map(
    (data.results ?? [])
      .filter(u => u.username)
      .map(u => [u.username!, u]),
  )
  let okCount = 0
  const issues: string[] = []
  for (const expected of TEAM) {
    const actual = byUsername.get(expected.username)
    if (!actual) {
      issues.push(`  ✗ ${expected.username}: NO EXISTE (esperado ${expected.role})`)
      continue
    }
    // Si el serializer de lista no expone is_active (bug conocido de backend
    // si el fix del serializer no está aplicado), hacemos una consulta al
    // detail endpoint para confirmar.
    let isActive = actual.is_active
    if (isActive === undefined && actual.id) {
      const detail = await page.request
        .get(`${config.apiBaseUrl}/api/v1/auth/users/${actual.id}/`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        .catch(() => null)
      if (detail?.ok()) {
        const d = (await detail.json()) as { is_active?: boolean }
        isActive = d.is_active ?? true
      } else {
        isActive = true // asumimos activo si no podemos confirmar
      }
    }
    if (!isActive) {
      issues.push(`  ✗ ${expected.username}: is_active=false`)
      continue
    }
    if (actual.role !== expected.role) {
      issues.push(`  ✗ ${expected.username}: rol=${actual.role} (esperado ${expected.role})`)
      continue
    }
    okCount++
  }
  log(`  (audit) ${okCount}/${TEAM.length} usuarios OK`)
  for (const issue of issues) log(issue)
  if (issues.length) {
    // No throw — queremos que el video siga grabando aunque haya drift.
    // Pero el log deja evidencia para la post-mortem.
    log('  (audit) DRIFT DETECTADO — flowCrews probablemente fallará con pool vacío / sin supervisores')
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 1 — Wizard de tenant
// ─────────────────────────────────────────────────────────────────────────────

async function flowWizard(page: Page): Promise<void> {
  // El subtítulo no se puede inyectar antes de navegar (about:blank no tiene
  // un body estable). Primero login, después overlay.
  await login(page, config.admin.username, config.admin.password)
  await showSubtitle(page, '1/5 · El administrador crea la empresa "Minera Demo Andina S.A."')

  // Ir al wizard
  await page.goto(`${config.baseUrl}/admin/tenants/new`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await showSubtitle(page, 'Paso 1 — Datos de la empresa')

  // Paso 1: Empresa
  await fillLabeled(page, 'Código', TENANT.companyCode, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Nombre', TENANT.companyName, { fast: true })
  await humanPause('short')
  await humanSelectOption(page, 'Industria', 'Minería')
  await humanPause('short')
  await humanSelectOption(page, 'Perfil', 'Chancado')
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('long')

  // Paso 2: División
  await showSubtitle(page, 'Paso 2 — División: Faena Demo Andina')
  await fillLabeled(page, 'Código', TENANT.divisionCode, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Nombre', TENANT.divisionName, { fast: true })
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('long')

  // Paso 3: Áreas — plantilla + HCC
  await showSubtitle(page, 'Paso 3 — Áreas: aplicamos plantilla "Chancado"')
  await clickButton(page, 'Plantilla Chancado')
  await humanPause('medium')
  // Agregar área HCC (Harneros Centro Chancado) si no está en la plantilla.
  await showSubtitle(page, 'Agregamos área extra: Harneros Centro Chancado (HCC)')
  await clickButton(page, 'Agregar')
  await humanPause('short')
  const codeInput = page.getByLabel('Código', { exact: false }).last()
  const nameInput = page.getByLabel('Nombre', { exact: false }).last()
  await humanType(codeInput, 'HCC', { fast: true })
  await humanPause('short')
  await humanType(nameInput, 'Harneros Centro Chancado', { fast: true })
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('long')

  // Paso 4: Superintendente
  await showSubtitle(page, 'Paso 4 — Primer usuario: el Superintendente')
  await fillLabeled(page, 'Usuario', SUPER_USER.username, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Email', SUPER_USER.email, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Nombre', SUPER_USER.firstName, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Apellido', SUPER_USER.lastName, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Contraseña temporal', PASSWORD, { fast: true })
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('long')

  // Paso 5: Revisión
  await showSubtitle(page, 'Paso 5 — Revisión y confirmación')
  await sleep(1500)
  await page.mouse.wheel(0, 400)
  await sleep(800)
  await humanPause('medium')
  await clickButton(page, 'Crear empresa')
  await waitForToast(page, 'positive')
  await humanPause('long')
  await subtitleBeat(page, '✓ Empresa creada con éxito', 2500)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 2 — Admin configura SCADA sources en tenant view
// ─────────────────────────────────────────────────────────────────────────────

async function flowAdminScadaSources(page: Page): Promise<void> {
  await subtitleBeat(
    page,
    'El administrador configura las conexiones SCADA del cliente',
    2500,
  )

  // Localizar tenant id y navegar al tenant view
  const tenantId = await findTenantId(page, TENANT.companyCode)
  if (!tenantId) {
    throw new Error('No se pudo localizar el tenant recién creado para abrir tenant view')
  }
  await page.goto(`${config.baseUrl}/admin/tenants/${tenantId}`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // Click en el tab SCADA
  await showSubtitle(page, 'Abrimos la configuración SCADA del tenant')
  const scadaTab = page.getByRole('tab', { name: /SCADA/i }).first()
  await scadaTab.waitFor({ state: 'visible', timeout: 10000 })
  await humanClick(scadaTab)
  await humanPause('medium')

  // Asegurar sub-tab "Sources" activa
  const sourcesTab = page
    .getByRole('tab', { name: /Fuentes|Sources/i })
    .first()
  if (await sourcesTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(sourcesTab).catch(() => {})
    await humanPause('short')
  }

  // Crear las 3 fuentes una por una
  for (const [idx, src] of SCADA_SOURCES.entries()) {
    await showSubtitle(page, `Fuente SCADA ${idx + 1}/3 — ${src.name}`)
    const newBtn = page
      .getByRole('button', { name: /Nueva fuente|Nuevo|Agregar/i })
      .first()
    await newBtn.waitFor({ state: 'visible', timeout: 5000 })
    await humanClick(newBtn)
    await humanPause('medium')

    const dialog = page.locator('.q-dialog').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    await fillLabeled(page, 'Código', src.code, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Nombre', src.name, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Proveedor', src.vendor, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    // Protocolo — q-select
    await humanSelectOption(page, 'Protocolo', src.protocol, { scope: dialog }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Host', src.host, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    // Labels reales del form: 'Puerto entrada' / 'Puerto salida' (sin "de").
    // Ver i18n/es.json:settings.scadaSource.inputPort/outputPort.
    await fillLabeled(page, 'Puerto entrada', String(src.inputPort), { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Puerto salida', String(src.outputPort), { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Descripción', src.description, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')

    await clickButton(page, 'Guardar', { scope: dialog })
    await waitForToast(page, 'any').catch(() => {})
    await waitDialogClosed(page)
  }
  await subtitleBeat(page, '✓ 3 fuentes SCADA configuradas', 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 3 — Logout admin → Login superintendente
// ─────────────────────────────────────────────────────────────────────────────

async function flowSwitchToSuper(page: Page, context: BrowserContext): Promise<void> {
  await subtitleBeat(page, 'Ahora entra el superintendente para armar su equipo', 2500)
  await hideSubtitle(page)
  await logout(page, context)
  await login(page, SUPER_USER.username, PASSWORD)
  await humanPause('long')
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 4 — Super crea el equipo (5 usuarios)
// ─────────────────────────────────────────────────────────────────────────────

async function flowTeam(page: Page): Promise<void> {
  await showSubtitle(page, 'El superintendente invita al resto del equipo')
  await page.goto(`${config.baseUrl}/team`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  for (const [idx, user] of TEAM.entries()) {
    // El q-select de rol NO usa labels traducidos — itera sobre el enum
    // UserRole crudo. Las opciones del menu muestran literalmente
    // 'SUPERINTENDENT', 'PLANNER', 'SUPERVISOR', 'TECHNICIAN', 'VIEWER'.
    // Ver TeamManagementPage.vue:26-32.
    const roleLabel = user.role
    await showSubtitle(page, `Usuario ${idx + 1}/${TEAM.length} — ${user.firstName} ${user.lastName} (${roleLabel})`)

    const newBtn = page
      .getByRole('button', { name: /Invitar|Nuevo|Agregar/i })
      .first()
    await newBtn.waitFor({ state: 'visible', timeout: 5000 })
    await humanClick(newBtn)
    await humanPause('medium')

    const dialog = page.locator('.q-dialog:visible').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    await fillLabeled(page, 'Usuario', user.username, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Email', user.email, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Nombre', user.firstName, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Apellido', user.lastName, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    // Rol — enum crudo. Dejamos que humanSelectOption lance excepción si
    // no matchea, en vez de tragarla silenciosamente. Un usuario sin rol
    // correcto rompe la lógica de supervisors/technicians en /crew.
    await humanSelectOption(page, 'Rol', roleLabel, { scope: dialog })
    await humanPause('short')
    // División — el form no marca required con asterisco visual, pero el
    // backend a veces exige que el usuario pertenezca a una división del
    // tenant. Seleccionamos la primera disponible (solo existe FDA en
    // ANDINA).
    // División — el q-select muestra "FDA - Faena Demo Andina" como label
    // de la única división del tenant. Matchea por prefijo del código.
    await humanSelectOption(page, 'División', TENANT.divisionCode, { scope: dialog }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Contraseña', PASSWORD, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')

    await clickButton(page, 'Guardar', { scope: dialog })
    // Detección explícita de toast positivo vs negativo. Si aparece negativo,
    // logueamos el texto concreto (username taken / rol required / etc) y
    // forzamos el cierre del dialog para no bloquear la siguiente iteración.
    const positive = page
      .locator('.q-notification--positive, .q-notification.bg-positive')
      .first()
    const negative = page
      .locator('.q-notification--negative, .q-notification.bg-negative')
      .first()
    const outcome = await Promise.race([
      positive.waitFor({ state: 'visible', timeout: 7000 }).then(() => 'positive' as const),
      negative.waitFor({ state: 'visible', timeout: 7000 }).then(() => 'negative' as const),
    ]).catch(() => 'timeout' as const)
    if (outcome === 'negative') {
      const msg = await negative.innerText().catch(() => '<sin texto>')
      log(`  ✗ ${user.username} falló al guardar: ${msg.replace(/\s+/g, ' ').trim().slice(0, 200)}`)
      await page.keyboard.press('Escape').catch(() => {})
    } else if (outcome === 'timeout') {
      log(`  ? ${user.username} — sin toast en 7s (posible 500 / red)`)
    }
    // Espera a que se cierre el dialog (puede quedar abierto si hubo error).
    await page.locator('.q-dialog:visible').first().waitFor({
      state: 'hidden',
      timeout: 4000,
    }).catch(() => {})
    await waitDialogClosed(page)
  }
  await subtitleBeat(page, `✓ Equipo de ${TEAM.length + 1} personas creado`, 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 5 — Turnos
// ─────────────────────────────────────────────────────────────────────────────

async function flowShifts(page: Page): Promise<void> {
  await subtitleBeat(page, 'Definimos los turnos de operación', 2000)
  await page.goto(`${config.baseUrl}/shifts`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  for (const [idx, shift] of SHIFTS.entries()) {
    await showSubtitle(page, `Turno ${idx + 1}/${SHIFTS.length} — ${shift.name}`)
    await clickButton(page, 'Nuevo turno')
    await humanPause('medium')

    const dialog = page.locator('.q-dialog').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    await fillLabeled(page, 'Nombre', shift.name, { scope: dialog, fast: true })
    await humanPause('short')
    // División — asume única div en el tenant
    const divField = dialog.getByLabel('División', { exact: false }).first()
    if (await divField.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(divField)
      await humanPause('short')
      const firstOption = page.locator('.q-menu:visible .q-item').first()
      if (await firstOption.isVisible({ timeout: 1500 }).catch(() => false)) {
        await humanClick(firstOption)
      }
    }
    // Time fields usan mask="time". El helper fillMaskedTime apunta por
    // data-testid (shift-start-time / shift-end-time) y hace focus → select →
    // type → Tab para forzar el commit del v-model aun con la directiva mask.
    // Sin .catch: si el helper no commitea, queremos saberlo (los .catch viejos
    // enmascararon una regresión del FIX_APLICADO en una corrida anterior).
    await fillMaskedTime(page, 'shift-start-time', shift.startTime, { scope: dialog })
    await humanPause('short')
    await fillMaskedTime(page, 'shift-end-time', shift.endTime, { scope: dialog })
    await humanPause('short')
    await fillLabeled(page, 'Días on', String(shift.daysOn), { scope: dialog, direct: true })
    await humanPause('short')
    await fillLabeled(page, 'Días off', String(shift.daysOff), { scope: dialog, direct: true })
    await humanPause('medium')

    await clickButton(page, 'Guardar', { scope: dialog })
    await waitForToast(page, 'any').catch(() => {})
    await waitDialogClosed(page)
  }
  await subtitleBeat(page, `✓ ${SHIFTS.length} turnos definidos`, 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 6 — Cuadrillas
// ─────────────────────────────────────────────────────────────────────────────

async function flowCrews(page: Page): Promise<void> {
  await subtitleBeat(page, 'Armamos las cuadrillas asignando técnicos a la supervisora Ana Lagos', 3000)
  await page.goto(`${config.baseUrl}/crew`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // Backdrops fantasma que el shift dialog del flow anterior dejó vivos en
  // el portal q-portal--dialog--*. Antes de tocar la matriz los neutralizamos
  // brutamente — no hay ningún dialog real abierto en /crew al entrar.
  // Ver LOG-DEBUG 2026-04-22 "q-dialog__backdrop intercepts pointer events".
  await forceClearAllBackdrops(page)

  // Pre-check: si el pool de técnicos está vacío (p.ej. porque los usuarios
  // se crearon inactivos o los roles quedaron mal), abortamos el flow de
  // inmediato en vez de gastar 30s/iteración en humanSelectOption timeouts.
  // El text del hint del <q-select :hint="..."> aparece en el DOM aunque el
  // select no esté abierto. Si está, no hay nada que asignar.
  const poolEmptyHint = page.getByText(/No hay técnicos disponibles en el pool/i).first()
  const poolText = page
    .locator('.col-12.col-md-3')
    .getByText(/técnicos? sin cuadrilla|\d+ técnicos?/i)
    .first()
  if (
    await poolEmptyHint.isVisible({ timeout: 500 }).catch(() => false) ||
    (await poolText.innerText().catch(() => '')).match(/^\s*0\s/)
  ) {
    throw new Error(
      'flowCrews: el pool de técnicos está vacío en /crew — probablemente ' +
        'los usuarios de flowTeam no tienen role=TECHNICIAN o is_active=true. ' +
        'Revisa la "Auditoría post-equipo" antes que este flow y verifica el ' +
        'serializer de /auth/users/.',
    )
  }

  // Espera a que la matriz aparezca.
  const matrix = page.locator('table.crew-matrix')
  await matrix.waitFor({ state: 'visible', timeout: 8000 }).catch(() => {})

  const today = new Date().toISOString().slice(0, 10)

  for (const crew of CREWS) {
    for (const techUsername of crew.technicians) {
      const tech = TEAM.find(u => u.username === techUsername)
      const techName = tech ? `${tech.firstName} ${tech.lastName}` : techUsername
      await showSubtitle(page, `Asignando ${techName} al ${crew.shiftName}`)

      // El click target es la celda <td class="cell"> en el cruce
      // (fila = shift.name, columna = primer supervisor). Como Ana es la
      // única SUPERVISOR, td.cell:nth-of-type(1) la referencia.
      const row = matrix.locator('tbody tr').filter({ hasText: crew.shiftName }).first()
      const cell = row.locator('td.cell').first()

      if (!(await cell.isVisible({ timeout: 2000 }).catch(() => false))) {
        log(`  (aviso) no se encontró la celda para ${crew.shiftName} × supervisor`)
        continue
      }
      await cell.scrollIntoViewIfNeeded().catch(() => {})
      await humanPause('short')
      await cell.click()
      await humanPause('medium')

      const dialog = page.locator('.q-dialog').first()
      if (!(await dialog.isVisible({ timeout: 3000 }).catch(() => false))) {
        log(`  (aviso) el diálogo no apareció para ${techName}`)
        continue
      }

      // Fail-fast: si el pool se vació a mitad del flow (p.ej. backend
      // devolvió 400 y un tech anterior no se asignó), queremos abortar
      // rápido en vez de gastar 30s por timeout de humanSelectOption.
      await humanSelectOption(page, 'Técnico', techName, { scope: dialog })
      await humanPause('short')
      // Fecha de inicio (type="date") — formato YYYY-MM-DD con direct fill.
      await fillLabeled(page, 'Fecha de inicio', today, { scope: dialog, direct: true }).catch(() => {})
      await humanPause('short')

      // El botón es "Asignar" (crew.dialog.assignButton).
      await clickButton(page, 'Asignar', { scope: dialog })
      await waitForToast(page, 'any').catch(() => {})
      await waitDialogClosed(page)
    }
  }
  await subtitleBeat(page, '✓ Cuadrillas armadas', 2500)
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runV1Setup(): Promise<void> {
  ensureManualDirs()
  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })
  const context = await browser.newContext({
    viewport: VIEWPORT,
    locale: config.locale,
    deviceScaleFactor: 1,
    recordVideo: { dir: MANUAL_VIDEO_DIR, size: VIEWPORT },
  })
  const page = await context.newPage()

  try {
    log('══════════════════════════════════════════════════════')
    log('V1 · Setup organizacional — Minera Demo Andina S.A.')
    log('══════════════════════════════════════════════════════')

    await safeFlow('Wizard tenant', page, () => flowWizard(page))
    await safeFlow('Admin configura SCADA sources', page, () => flowAdminScadaSources(page))
    await safeFlow('Switch a superintendente', page, () => flowSwitchToSuper(page, context))
    await safeFlow('Equipo (usuarios)', page, () => flowTeam(page))
    await safeFlow('Auditoría post-equipo', page, () => auditTeamRoles(page))
    await safeFlow('Turnos', page, () => flowShifts(page))
    await safeFlow('Cuadrillas', page, () => flowCrews(page))

    await subtitleBeat(
      page,
      '✓ V1 completo — la estructura organizacional está lista. Siguiente: equipos y predictivo.',
      4000,
    )

    log('✓ V1 terminado')
  } finally {
    await hideSubtitle(page).catch(() => {})
    await sleep(1500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  ;(async () => {
    await preflight()
    await runV1Setup()
  })().catch(err => {
    console.error('V1 run failed:', err)
    process.exit(1)
  })
}
