/**
 * V5 — Jornada del técnico.
 *
 * Narrativa:
 *   1. Login como técnico Diego Salas.
 *   2. Ve sus OTs del turno en el dashboard / lista.
 *   3. Abre la OT preventiva (LUBE), la inicia, avanza por el checklist.
 *   4. Abre la OT predictiva, registra mediciones básicas.
 *   5. Abre la OT correctiva, describe la reparación.
 *
 * No se intenta cerrar las OTs con codificación failure/cause/remedy (eso
 * pasa por un dialog con codes dependientes del tenant). El video muestra
 * la UX desde la perspectiva del técnico hasta el punto "Completar OT".
 *
 * Viewport 390x844 portrait (móvil iPhone). Video: ~2-10 min.
 */
import { chromium, type BrowserContext, type Page } from 'playwright'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import {
  clickButton,
  humanClick,
  humanPause,
  log,
  sleep,
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { login } from '../../helpers/session'
import { hideSubtitle, showSubtitle, subtitleBeat } from '../../helpers/subtitles'
import { PASSWORD, TEAM, WORK_ORDERS } from './data'

const VIEWPORT = {
  width: Number(process.env.VIEWPORT_WIDTH) || 390,
  height: Number(process.env.VIEWPORT_HEIGHT) || 844,
}
const TECH = TEAM.find(u => u.username === 'tec.andina.01')!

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
        path: `${config.screenshotsDir}/error_onboarding_v5_${name.replace(/\s+/g, '_')}.png`,
        fullPage: true,
      })
      .catch(() => {})
  }
}

async function getToken(page: Page): Promise<string | null> {
  return page.evaluate(() => localStorage.getItem('access_token'))
}

async function findWorkOrderIdByTitle(page: Page, title: string): Promise<string | null> {
  const token = await getToken(page)
  if (!token) return null
  const resp = await page.request.get(
    `${config.apiBaseUrl}/api/v1/work-orders/?search=${encodeURIComponent(title.slice(0, 20))}&page_size=50`,
    { headers: { Authorization: `Bearer ${token}` } },
  )
  if (!resp.ok()) return null
  const data = (await resp.json()) as { results?: Array<{ id?: string; title?: string }> }
  const found = (data.results ?? []).find(w => (w.title ?? '').startsWith(title.slice(0, 20)))
  return found?.id ?? null
}

// ─────────────────────────────────────────────────────────────────────────────
// Helper — cerrar el drawer móvil tras navegar
// ─────────────────────────────────────────────────────────────────────────────

async function closeMobileDrawer(page: Page): Promise<void> {
  // En mobile/portrait Quasar monta el drawer en overlay y queda abierto al
  // navegar. Tap en el backdrop lo cierra (mismo gesto que haría un técnico).
  const backdrop = page.locator('.q-drawer__backdrop').first()
  if (await backdrop.isVisible({ timeout: 1000 }).catch(() => false)) {
    await backdrop.click({ force: true }).catch(() => {})
    await humanPause('short')
    return
  }
  // Fallback: si el drawer está visible sin backdrop (modo persistent),
  // tap en el área central del contenido.
  const drawer = page.locator('aside.q-drawer:visible').first()
  if (await drawer.isVisible({ timeout: 500 }).catch(() => false)) {
    const viewport = page.viewportSize()
    if (viewport) {
      await page.mouse.click(viewport.width - 20, Math.floor(viewport.height / 2)).catch(() => {})
      await humanPause('short')
    }
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 1 — Dashboard y lista de OTs del técnico
// ─────────────────────────────────────────────────────────────────────────────

async function flowDashboardTour(page: Page): Promise<void> {
  await subtitleBeat(
    page,
    `${TECH.firstName} ${TECH.lastName} entra a turno y revisa sus OTs del día`,
    3000,
  )
  await page.goto(`${config.baseUrl}/dashboard`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await closeMobileDrawer(page)
  await subtitleBeat(page, 'Dashboard del técnico — OTs asignadas para el turno', 3000)

  await page.goto(`${config.baseUrl}/work-orders`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await closeMobileDrawer(page)
  await subtitleBeat(page, 'Lista completa de OTs — filtradas por el técnico', 2500)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 2 — Ejecutar cada OT del técnico
// ─────────────────────────────────────────────────────────────────────────────

async function openAndStartWorkOrder(page: Page, title: string, label: string): Promise<void> {
  const woId = await findWorkOrderIdByTitle(page, title)
  if (!woId) {
    log(`  (aviso) no se encontró WO "${title}", saltando`)
    return
  }
  await showSubtitle(page, label)
  await page.goto(`${config.baseUrl}/work-orders/${woId}`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // En portrait/mobile el q-drawer queda overlay sobre el contenido al
  // navegar. Cerramos con tap en el backdrop antes de tocar tabs internos.
  await closeMobileDrawer(page)

  // Pulsa "Iniciar" si está disponible. Si ya está IN_PROGRESS, el botón
  // se convierte en "Pausar"/"Completar" y el click debería saltar.
  const startBtn = page
    .getByRole('button', { name: /Iniciar$|Iniciar\s*$/i })
    .first()
  if (await startBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(startBtn)
    await waitForToast(page, 'any').catch(() => {})
    await humanPause('medium')
  }

  // Navegar al tab "Checklist" si existe.
  const checklistTab = page
    .getByRole('tab', { name: /Checklist/i })
    .first()
  if (await checklistTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(checklistTab)
    await humanPause('medium')
    await subtitleBeat(page, 'Checklist del procedimiento — paso a paso', 3000)
  }

  // Navegar al modo "Ejecutar" (más inmersivo) si el botón está.
  const executeBtn = page.getByRole('button', { name: /Ejecutar/i }).first()
  if (await executeBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(executeBtn)
    await humanPause('long')
  }
}

async function flowTechWorkOrders(page: Page): Promise<void> {
  const techWOs = WORK_ORDERS.filter(w => w.forTechDemo)

  for (const [idx, wo] of techWOs.entries()) {
    const typeLabel =
      wo.forTechDemo === 'preventive' ? 'Preventiva (lubricación)'
        : wo.forTechDemo === 'predictive' ? 'Predictiva (vibración)'
          : 'Correctiva (fuga hidráulica)'
    await openAndStartWorkOrder(
      page,
      wo.title,
      `OT ${idx + 1}/${techWOs.length} — ${typeLabel}`,
    )

    // Registro de actividad: el técnico revisa el contenido pero no cierra
    // (el cierre requiere failure/cause/remedy codes del taxonomy). Volvemos
    // al listado tras mostrar la OT.
    await humanPause('long')
    await page.goto(`${config.baseUrl}/work-orders`, { waitUntil: 'domcontentloaded' })
    await humanPause('medium')
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runV5TechDaily(): Promise<void> {
  ensureManualDirs()
  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })
  const context: BrowserContext = await browser.newContext({
    viewport: VIEWPORT,
    isMobile: true,
    hasTouch: true,
    locale: config.locale,
    deviceScaleFactor: 2,
    recordVideo: { dir: MANUAL_VIDEO_DIR, size: VIEWPORT },
    userAgent:
      'Mozilla/5.0 (Linux; Android 13; SM-T636B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
  })
  const page = await context.newPage()

  try {
    log('══════════════════════════════════════════════════════')
    log('V5 · Jornada del técnico')
    log('══════════════════════════════════════════════════════')

    await login(page, TECH.username, PASSWORD)

    await safeFlow('Dashboard / lista OTs', page, () => flowDashboardTour(page))
    await safeFlow('Ejecutar OTs del turno', page, () => flowTechWorkOrders(page))

    await subtitleBeat(
      page,
      '✓ Fin del ciclo de onboarding — tenant ANDINA listo para producción',
      5000,
    )
    log('✓ V5 terminado')
  } finally {
    await hideSubtitle(page).catch(() => {})
    await sleep(1500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runV5TechDaily().catch(err => {
    console.error('V5 run failed:', err)
    process.exit(1)
  })
}
