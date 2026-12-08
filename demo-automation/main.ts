import { chromium, type BrowserContext, type Page } from 'playwright'

import { config } from './config'
import { log } from './helpers/human'
import { logout } from './helpers/session'
import { runWizardTenant } from './scripts/01-wizard-tenant'
import { runEquipment } from './scripts/02-equipment'
import { runPlans } from './scripts/03-plans'
import { runProcedure } from './scripts/04-procedure'
import { runLubrication } from './scripts/05-lubrication'
import { runDashboardTour } from './scripts/06-dashboard-tour'

/**
 * Orquestador del demo completo.
 *
 * Fases:
 *   1. Admin wizard (crea empresa + división + áreas + superintendente)
 *   2. [logout → login superintendente] Equipos (flota MAD)
 *   3. Planes de mantenimiento (5)
 *   4. Procedimiento "Cambio de Revestimientos"
 *   5. Lubricación (catálogo + puntos)
 *   6. Tour final por dashboard
 *
 * Puedes saltar fases con env var PHASES (coma-separada):
 *   PHASES=wizard,equipment,plans   tsx main.ts
 */
const ALL_PHASES = ['wizard', 'equipment', 'plans', 'procedure', 'lubrication', 'tour'] as const
type PhaseName = (typeof ALL_PHASES)[number]

function parsePhases(): PhaseName[] {
  const raw = process.env.PHASES
  if (!raw) return [...ALL_PHASES]
  const wanted = raw.split(',').map(s => s.trim().toLowerCase())
  return ALL_PHASES.filter(p => wanted.includes(p))
}

async function main() {
  const phases = parsePhases()
  log(`═══ Sentinel CMMS — Demo MAD ═══`)
  log(`Target: ${config.baseUrl}`)
  log(`Fases: ${phases.join(', ')}`)
  log(`Headless: ${config.headless ? 'sí' : 'no (visible — modo grabación)'}`)
  log(`Navegador: ${config.browserChannel ?? 'chromium (bundled)'}`)
  log('')

  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
    args: ['--start-maximized'],
  })

  const context: BrowserContext = await browser.newContext({
    viewport: config.viewport,
    recordVideo: {
      dir: config.video.dir,
      size: config.video.size,
    },
    locale: config.locale,
    // deviceScaleFactor sólo es válido cuando viewport NO es null.
    ...(config.viewport ? { deviceScaleFactor: 1 } : {}),
  })

  const page: Page = await context.newPage()

  // Maximizar explícitamente vía CDP. El arg --start-maximized a veces es
  // ignorado cuando Playwright controla el navegador; setWindowBounds con
  // windowState=maximized funciona de manera fiable en Edge/Chrome/Chromium.
  try {
    const session = await context.newCDPSession(page)
    const { windowId } = await session.send('Browser.getWindowForTarget')
    await session.send('Browser.setWindowBounds', {
      windowId,
      bounds: { windowState: 'maximized' },
    })
    await session.detach()
  } catch (e) {
    log(`(aviso) no se pudo maximizar vía CDP: ${(e as Error).message}`)
  }

  const runPhase = async (name: PhaseName, fn: (p: Page) => Promise<void>) => {
    if (!phases.includes(name)) {
      log(`(saltando fase "${name}")`)
      return
    }
    const started = Date.now()
    try {
      await fn(page)
      const elapsed = ((Date.now() - started) / 1000).toFixed(1)
      log(`✓ Fase "${name}" completada en ${elapsed}s\n`)
    } catch (err) {
      const elapsed = ((Date.now() - started) / 1000).toFixed(1)
      log(`✗ Fase "${name}" falló tras ${elapsed}s`)
      await page
        .screenshot({ path: `${config.screenshotsDir}/error_${name}.png`, fullPage: true })
        .catch(() => {})
      throw err
    }
  }

  try {
    await runPhase('wizard', runWizardTenant)

    // Cambio de usuario: admin → superintendente
    if (phases.some(p => p !== 'wizard')) {
      log('→ Cambiando a usuario superintendente')
      await logout(page, context)
    }

    await runPhase('equipment', runEquipment)
    await runPhase('plans', runPlans)
    await runPhase('procedure', runProcedure)
    await runPhase('lubrication', runLubrication)
    await runPhase('tour', runDashboardTour)

    log('')
    log('═══ DEMO COMPLETADO ═══')
    log(`Video guardado en: ${config.video.dir}/`)
  } finally {
    await context.close()
    await browser.close()
  }
}

main().catch(err => {
  console.error('\n❌ Error fatal:', err)
  process.exit(1)
})
