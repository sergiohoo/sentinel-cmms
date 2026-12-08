/**
 * V3 — Planes de mantenimiento + Procedimiento detallado.
 *
 * Narrativa:
 *   1. Login como Planner Patricio Vidal (rol PLANNER ya creado en V1).
 *   2. Crea 5 planes de mantenimiento (diario, semanal, mensual, semestral,
 *      anual), vinculando equipos y agregando un trigger CALENDAR a cada uno.
 *   3. Abre el constructor de procedimientos y crea el procedimiento
 *      "Cambio de Revestimientos" con 8 pasos tipados.
 *
 * Viewport 1440x900. Video: ~12-15 min.
 */
import { chromium, type BrowserContext, type Page } from 'playwright'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import {
  clickButton,
  expandLastExpansionItem,
  expectToastPositive,
  fillLabeled,
  humanClick,
  humanPause,
  humanSelectOption,
  log,
  sleep,
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { login } from '../../helpers/session'
import { hideSubtitle, showSubtitle, subtitleBeat } from '../../helpers/subtitles'
import { PASSWORD, PLANS, PROCEDURE, TEAM, type PlanSpec } from './data'

const VIEWPORT = { width: 1440, height: 900 }

// Planner del equipo Andina (creado en V1).
const PLANNER = TEAM.find(u => u.role === 'PLANNER')!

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
        path: `${config.screenshotsDir}/error_onboarding_v3_${name.replace(/\s+/g, '_')}.png`,
        fullPage: true,
      })
      .catch(() => {})
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 1 — Planes de mantenimiento
// ─────────────────────────────────────────────────────────────────────────────

async function flowPlans(page: Page): Promise<void> {
  await subtitleBeat(page, '1/2 · Planes de mantenimiento — 5 ciclos PM', 2500)

  for (const [idx, plan] of PLANS.entries()) {
    await showSubtitle(page, `Plan ${idx + 1}/${PLANS.length} — ${plan.code} · ${plan.name}`)
    await page.goto(`${config.baseUrl}/maintenance/plans/new`, { waitUntil: 'domcontentloaded' })
    // El form pide /api/v1/equipment/ para poblar el q-select de Equipos.
    // Sin esperar networkidle, el primer fillLabeled('Código') a veces
    // encuentra el input pero scrollIntoViewIfNeeded reporta "not stable"
    // mientras la página termina de re-render con la lista de equipos.
    await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {})
    await humanPause('long')

    await fillPlanForm(page, plan)
    // force: el FAB del AI Agent (q-btn--fab ai-fab) tapa el área inferior
    // derecha y intercepta clicks sobre "Guardar". El force salta el
    // hit-test de Playwright.
    await clickButton(page, 'Guardar', { force: true })
    // Fail-fast (mismo patrón que V2): si backend devuelve 400 (campo
    // required no llenado, code duplicado, etc.), expectToastPositive lanza
    // con el mensaje exacto. Antes los .catch silenciaban y los planes
    // nunca se persistían sin que el log lo evidenciara.
    await expectToastPositive(page)
    await page.waitForURL(url => !url.pathname.endsWith('/plans/new'), { timeout: 10000 })
    await humanPause('medium')
  }
  await subtitleBeat(page, `✓ ${PLANS.length} planes creados`, 2000)
}

async function fillPlanForm(page: Page, plan: PlanSpec): Promise<void> {
  await fillLabeled(page, 'Código', plan.code, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Nombre', plan.name, { fast: true })
  await humanPause('short')
  // Tipo de mantenimiento — label "Preventivo - Tiempo" / "Preventivo - Uso" /
  // "Preventivo - Condición".
  const typeLabel =
    plan.maintenanceType === 'PM_TIME' ? 'Preventivo - Tiempo'
      : plan.maintenanceType === 'PM_USAGE' ? 'Preventivo - Uso'
        : 'Preventivo - Condición'
  await humanSelectOption(page, 'Tipo de mantenimiento', typeLabel).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'Descripción', plan.description, { fast: true })
  await humanPause('short')

  // Equipos asociados — q-select multiple con use-input. Escribimos el
  // código de cada equipo y seleccionamos la opción.
  const eqField = page.getByLabel('Equipos', { exact: false }).first()
  for (const eqCode of plan.equipmentCodes) {
    await humanClick(eqField)
    await sleep(250)
    await page.keyboard.type(eqCode, { delay: 30 })
    await sleep(350)
    const menuOption = page
      .locator('.q-menu:visible .q-item')
      .filter({ hasText: eqCode })
      .first()
    if (await menuOption.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(menuOption)
    }
    await sleep(200)
    // Borrar filtro para el siguiente.
    await page.keyboard.press('Escape').catch(() => {})
    await sleep(150)
  }
  await humanPause('short')

  // Agregar trigger CALENDAR.
  await clickButton(page, 'Agregar trigger')
  await humanPause('short')
  // Quasar agrega el q-expansion-item COLAPSADO. Hay que abrirlo antes de
  // tocar el input "Intervalo (días)" — sin esto, fillLabeled timeoutea
  // con "locator resolved to hidden <input>".
  await expandLastExpansionItem(page)
  await humanPause('short')
  // Llenamos el intervalo (default del form = 30, lo sobrescribimos).
  await fillLabeled(page, 'Intervalo', String(plan.intervalDays), {
    direct: true,
    clearFirst: true,
  }).catch(async () => {
    // Fallback: sin clearFirst.
    await fillLabeled(page, 'Intervalo', String(plan.intervalDays), { direct: true })
  })
  await humanPause('medium')
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 2 — Procedimiento detallado
// ─────────────────────────────────────────────────────────────────────────────

async function flowProcedure(page: Page): Promise<void> {
  await subtitleBeat(page, '2/2 · Procedimiento: Cambio de Revestimientos (8 pasos)', 3000)
  await page.goto(`${config.baseUrl}/maintenance/procedures`, { waitUntil: 'domcontentloaded' })
  // Esperamos a que termine de cargar el listado de planes (q-select del form
  // depende del fetch). Mismo patrón que flowPlans.
  await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {})
  await humanPause('long')

  // Click "Nuevo" en la lista de la izquierda.
  await clickButton(page, 'Nuevo')
  await humanPause('medium')

  // Plan de mantenimiento — vinculamos con PM-SEM-REV (cambio semestral).
  const linkedPlanCode = 'PM-SEM-REV'
  await humanSelectOption(page, 'Plan de mantenimiento', linkedPlanCode, {
    typeToSearch: linkedPlanCode.slice(0, 6),
  }).catch(() => {})
  await humanPause('short')

  await fillLabeled(page, 'Nombre del procedimiento', PROCEDURE.name, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Duración (min)', '480', { direct: true, clearFirst: true }).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'N° personas', '3', { direct: true, clearFirst: true }).catch(() => {})
  await humanPause('short')
  await fillLabeled(
    page,
    'Herramientas requeridas',
    'Llaves dinamométricas, plumas de izaje, calibrador.',
    { fast: true },
  ).catch(() => {})
  await humanPause('short')

  // EPP multi-select — usamos el field "EPP requerido".
  const eppField = page.getByLabel('EPP requerido', { exact: false }).first()
  for (const ppe of PROCEDURE.requiredPPE) {
    // Mapear a los labels del dropdown del componente.
    const label =
      /casco/i.test(ppe) ? 'Casco'
        : /lentes/i.test(ppe) ? 'Lentes'
          : /guantes/i.test(ppe) ? 'Guantes'
            : /arnés|arnes/i.test(ppe) ? 'Arnés'
              : /botas|zapatos/i.test(ppe) ? 'Zapatos seguridad'
                : /respirador/i.test(ppe) ? 'Respirador'
                  : /auditiva/i.test(ppe) ? 'Protección auditiva'
                    : ppe
    await humanClick(eppField)
    await sleep(200)
    const option = page
      .locator('.q-menu:visible .q-item')
      .filter({ hasText: label })
      .first()
    if (await option.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(option)
    }
    await page.keyboard.press('Escape').catch(() => {})
    await sleep(150)
  }
  await humanPause('short')

  // Permisos de seguridad.
  const permField = page.getByLabel('Permisos de seguridad', { exact: false }).first()
  for (const permit of PROCEDURE.safetyPermits) {
    const label =
      /bloqueo|loto/i.test(permit) ? 'Bloqueo y etiquetado'
        : /caliente/i.test(permit) ? 'Trabajo en caliente'
          : /altura/i.test(permit) ? 'Trabajo en altura'
            : /eléctrico|electrico/i.test(permit) ? 'Trabajo eléctrico'
              : /izaje/i.test(permit) ? 'Izaje'
                : permit
    await humanClick(permField)
    await sleep(200)
    const option = page
      .locator('.q-menu:visible .q-item')
      .filter({ hasText: label })
      .first()
    if (await option.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(option)
    }
    await page.keyboard.press('Escape').catch(() => {})
    await sleep(150)
  }
  await humanPause('medium')

  // Agregar pasos uno por uno.
  for (const step of PROCEDURE.steps) {
    await showSubtitle(page, `Paso ${step.order} · ${step.type}`)
    await clickButton(page, 'Agregar paso')
    await humanPause('short')

    // Quasar agrega el q-expansion-item COLAPSADO; el comment original
    // ("se expande al agregarlo") era erróneo. Lo abrimos explícitamente.
    await expandLastExpansionItem(page)
    const panel = page.locator('.q-expansion-item').last()
    await panel.waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})

    // Descripción
    await fillLabeled(page, 'Descripción', step.description, {
      scope: panel,
      fast: true,
      clearFirst: true,
    }).catch(async () => {
      await fillLabeled(page, 'Descripción', step.description, { scope: panel, fast: true })
    })
    await humanPause('short')

    // Tipo de paso
    const typeLabel =
      step.type === 'CHECK' ? 'Verificación (sí/no)'
        : step.type === 'MEASUREMENT' ? 'Medición'
          : step.type === 'PHOTO' ? 'Foto'
            : step.type === 'TEXT' ? 'Texto libre'
              : step.type === 'TORQUE' ? 'Torque'
                : 'Selección'
    await humanSelectOption(page, 'Tipo de paso', typeLabel, { scope: panel }).catch(() => {})
    await humanPause('short')

    // Campos específicos (MEASUREMENT / TORQUE)
    if (step.type === 'MEASUREMENT' || step.type === 'TORQUE') {
      const s = step as typeof step & { unit?: string; normalMin?: number; normalMax?: number }
      if (s.normalMin != null) {
        await fillLabeled(page, 'Mín.', String(s.normalMin), { scope: panel, direct: true }).catch(() => {})
        await humanPause('short')
      }
      if (s.normalMax != null) {
        await fillLabeled(page, 'Máx.', String(s.normalMax), { scope: panel, direct: true }).catch(() => {})
        await humanPause('short')
      }
      if (s.unit) {
        await fillLabeled(page, 'Unidad', s.unit, { scope: panel, fast: true }).catch(() => {})
        await humanPause('short')
      }
    }
    await humanPause('short')
  }

  await humanPause('medium')
  await clickButton(page, 'Guardar', { force: true })
  await expectToastPositive(page)
  await humanPause('long')
  await subtitleBeat(page, `✓ Procedimiento con ${PROCEDURE.steps.length} pasos guardado`, 2500)
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runV3Plans(): Promise<void> {
  ensureManualDirs()
  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })
  const context: BrowserContext = await browser.newContext({
    viewport: VIEWPORT,
    locale: config.locale,
    deviceScaleFactor: 1,
    recordVideo: { dir: MANUAL_VIDEO_DIR, size: VIEWPORT },
  })
  const page = await context.newPage()

  try {
    log('══════════════════════════════════════════════════════')
    log('V3 · Planes de mantenimiento + procedimiento')
    log('══════════════════════════════════════════════════════')

    // Patricio Vidal (Planner) asume este trabajo en la narrativa.
    await login(page, PLANNER.username, PASSWORD)
    await showSubtitle(page, `El planner ${PLANNER.firstName} ${PLANNER.lastName} configura planes`)

    await safeFlow('Planes (5)', page, () => flowPlans(page))
    await safeFlow('Procedimiento detallado', page, () => flowProcedure(page))

    await subtitleBeat(
      page,
      '✓ V3 completo — planes y procedimiento listos. Siguiente: órdenes de trabajo.',
      4000,
    )
    log('✓ V3 terminado')
  } finally {
    await hideSubtitle(page).catch(() => {})
    await sleep(1500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runV3Plans().catch(err => {
    console.error('V3 run failed:', err)
    process.exit(1)
  })
}
