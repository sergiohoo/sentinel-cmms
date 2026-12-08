import type { Page } from 'playwright'

import { config } from '../config'
import { humanPause, log, sleep } from '../helpers/human'
import { sidebarGo, snap } from '../helpers/session'

/**
 * Fase 6: recorrido final por los módulos para mostrar los datos cargados.
 * Sin click en acciones — sólo navegación y scroll lento por cada sección.
 */
export async function runDashboardTour(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 6 — Recorrido final de dashboard')
  log('══════════════════════════════════════════════════════')

  const stops: Array<{ nav: string; label: string }> = [
    { nav: 'Panel de Control', label: '50_tour_dashboard' },
    { nav: 'Equipos', label: '51_tour_equipment' },
    { nav: 'Planes', label: '52_tour_plans' },
    { nav: 'Procedimientos', label: '53_tour_procedures' },
    { nav: 'Lubricación', label: '54_tour_lubrication' },
  ]

  for (const stop of stops) {
    await sidebarGo(page, stop.nav)
    await humanPause('long')
    await smoothScroll(page)
    await humanPause('medium')
    await snap(page, stop.label)
  }

  // Volver al dashboard como cierre
  await sidebarGo(page, 'Panel de Control')
  await humanPause('long')
  log('✓ Recorrido completo — demo terminado')
}

async function smoothScroll(page: Page): Promise<void> {
  for (let i = 0; i < 4; i++) {
    await page.mouse.wheel(0, 260)
    await sleep(450 + Math.random() * 350)
  }
  // Scroll back to top
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
  await sleep(800)
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runDashboardTour, 'tour'))
}
