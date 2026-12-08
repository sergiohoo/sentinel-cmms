/**
 * Captura de pantallas y video para docs/MANUAL-USUARIO-TECNICO.md
 *
 * Cubre T-01 … T-33. Viewport 390x844 (iPhone 14, móvil portrait), con
 * `isMobile: true` y `hasTouch: true` para que Quasar entregue la versión
 * responsive correcta del MainLayout.
 *
 * Mismo principio que superintendent.ts: cada flujo en su propia función,
 * `safeFlow` captura errores sin abortar el run completo.
 */
import { chromium, type Page } from 'playwright'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import {
  clickButton,
  fillLabeled,
  humanClick,
  humanPause,
  log,
  randBetween,
  sleep,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR, snapManual } from '../../helpers/manual'
import { preflight } from './preflight'

const TECH_USER = { username: 'juan.perez', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }

// iPhone 14 viewport
const VIEWPORT = { width: 390, height: 844 }

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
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
        path: `${config.screenshotsDir}/error_tech_${name}.png`,
        fullPage: true,
      })
      .catch(() => {})
  }
}

async function openMobileSidebar(page: Page): Promise<void> {
  // En mobile, el sidebar está colapsado y se abre con el botón hamburguesa
  // (q-btn con icon "menu" en la barra superior).
  const hamburger = page.locator('button:has(.q-icon[role="img"][aria-hidden="true"])').first()
  // Más robusto: buscar por el icon explícito.
  const menuBtn = page.locator('header button').filter({ has: page.locator('i.notranslate') }).first()
  for (const candidate of [hamburger, menuBtn]) {
    if (await candidate.isVisible({ timeout: 1000 }).catch(() => false)) {
      await candidate.click().catch(() => {})
      await humanPause('short')
      return
    }
  }
  // Fallback: keyboard shortcut o link directo si el sidebar quedó visible.
}

async function mobileSidebarGo(page: Page, label: string): Promise<void> {
  await openMobileSidebar(page)
  const item = page.locator('.q-drawer').getByText(label, { exact: true }).first()
  await item.waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})
  await item.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await item.click().catch(() => {})
  await humanPause('medium')
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOWS
// ─────────────────────────────────────────────────────────────────────────────

async function flowLoginAndDashboard(page: Page): Promise<void> {
  await page.goto(`${config.baseUrl}/login`, { waitUntil: 'domcontentloaded' })
  await humanPause('medium')
  await fillLabeled(page, 'Usuario', TECH_USER.username)
  await fillLabeled(page, 'Contraseña', TECH_USER.password)
  await snapManual(page, 'T-01-login')

  await clickButton(page, 'Iniciar Sesión')
  await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 15000 })
  await humanPause('long')
  await snapManual(page, 'T-02-dashboard-tecnico', { fullPage: true })
}

async function flowSync(page: Page): Promise<void> {
  // T-03: tooltip del indicador de sync. Hover sobre el icon de nube.
  const cloudIcon = page
    .locator('header button:has(i.notranslate)')
    .filter({ hasText: '' })
    .first()
  // Mejor: buscar por el icon name (Quasar renderiza i con texto del icon).
  const cloudByText = page.locator('header i').filter({ hasText: /cloud/ }).first()
  for (const candidate of [cloudByText, cloudIcon]) {
    if (await candidate.isVisible({ timeout: 1500 }).catch(() => false)) {
      await candidate.hover().catch(() => {})
      await humanPause('short')
      break
    }
  }
  await snapManual(page, 'T-03-sync-indicator-estados')

  // T-04: forzar sync manual. Click en el menu de la nube → Sincronizar ahora.
  // Algunas variantes muestran el botón "Sincronizar ahora" como un menu item.
  const syncBtn = page.getByRole('button', { name: 'Sincronizar', exact: false }).first()
  if (await syncBtn.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(syncBtn).catch(() => {})
    await humanPause('medium')
  }
  await snapManual(page, 'T-04-sync-manual')

  // T-05: settings → sync log.
  await page.goto(`${config.baseUrl}/settings`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await snapManual(page, 'T-05-settings-sync-log', { fullPage: true })

  // T-06: "Borrar datos offline" + confirmación. En mobile el botón puede
  // quedar bien abajo en la lista; hacemos scroll con JS antes del hover
  // porque scrollIntoViewIfNeeded a veces no alcanza en q-page scroll area.
  const clearBtn = page.getByRole('button', { name: 'Borrar datos offline', exact: false }).first()
  if (await clearBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await clearBtn.evaluate(el => el.scrollIntoView({ block: 'center' })).catch(() => {})
    await humanPause('short')
    await clearBtn.click({ force: true }).catch(() => {})
    await humanPause('medium')
    await snapManual(page, 'T-06-force-full-resync')
    // Cancelar.
    const dialog = page.locator('.q-dialog').first()
    if (await dialog.isVisible({ timeout: 1500 }).catch(() => false)) {
      await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
    }
  } else {
    await snapManual(page, 'T-06-force-full-resync', { fullPage: true })
  }

  // T-07: conflicto de sync — generar uno es complejo y depende del store
  // interno (riesgo flagged en el plan). Capturamos el estado actual de la
  // sección de incidencias. Si no hay conflicto activo, queda como aviso
  // visual; el manual menciona que sólo aparece cuando hay un conflicto real.
  const incidencias = page.getByText('Estado de incidencias', { exact: false }).first()
  if (await incidencias.isVisible({ timeout: 2000 }).catch(() => false)) {
    await incidencias.scrollIntoViewIfNeeded().catch(() => {})
    await humanPause('short')
  }
  await snapManual(page, 'T-07-conflicto-dialogo', { fullPage: true })
}

async function flowOpenWorkOrder(page: Page): Promise<void> {
  // Volver al dashboard del técnico.
  await page.goto(`${config.baseUrl}/`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // T-08: capturar la lista "Mis Tareas de Hoy" antes del tap.
  await snapManual(page, 'T-08-mis-tareas-tap', { fullPage: true })

  // Abrir la primera tarea visible.
  const firstTask = page.locator('a[href*="/work-orders/"]').first()
  if (await firstTask.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(firstTask)
    await humanPause('long')
  }

  // T-09: detalle con sección de seguridad (EPP). Asumimos tab "Detalles"
  // ya activo por defecto.
  await snapManual(page, 'T-09-wo-detalle-seguridad', { fullPage: true })

  // T-10: tab Checklist.
  const checklistTab = page.getByRole('tab', { name: 'Checklist', exact: false }).first()
  if (await checklistTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(checklistTab)
    await humanPause('medium')
  }
  await snapManual(page, 'T-10-wo-checklist-tab', { fullPage: true })
}

async function flowExecuteChecklist(page: Page): Promise<void> {
  // T-11: tocar Iniciar.
  const iniciar = page.getByRole('button', { name: 'Iniciar', exact: false }).first()
  if (await iniciar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(iniciar)
    await humanPause('medium')
  }
  await snapManual(page, 'T-11-wo-iniciar', { fullPage: true })

  // T-12: navegar a la página de ejecución (botón "Ejecutar" visible cuando
  // la OT tiene procedimiento).
  const ejecutar = page.getByRole('button', { name: 'Ejecutar', exact: false }).first()
  if (await ejecutar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(ejecutar)
    await humanPause('long')
  }
  await snapManual(page, 'T-12-execute-navegacion-pasos', { fullPage: true })

  // T-13/14/15/16: capturar diferentes tipos de pasos. La estrategia es
  // recorrer los primeros pasos y capturar según el tipo visible.
  // Como no sabemos el orden exacto del seed, hacemos un best-effort: cada
  // captura corresponde al estado actual de la página; si el seed tiene un
  // CHECK como primer paso, T-13 sale correcto; si no, será otro tipo y
  // tendremos que ajustar el seed o el manual.
  await snapManual(page, 'T-13-step-check', { fullPage: true })

  // Avanzar al siguiente paso si hay botón "Siguiente" o el segundo botón
  // numerado.
  const stepBtn2 = page.locator('button').filter({ hasText: /^\s*2\s*$/ }).first()
  if (await stepBtn2.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(stepBtn2).catch(() => {})
    await humanPause('medium')
  }
  await snapManual(page, 'T-14-step-measurement-rango', { fullPage: true })

  const stepBtn3 = page.locator('button').filter({ hasText: /^\s*3\s*$/ }).first()
  if (await stepBtn3.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(stepBtn3).catch(() => {})
    await humanPause('medium')
  }
  await snapManual(page, 'T-15-step-text', { fullPage: true })

  const stepBtn4 = page.locator('button').filter({ hasText: /^\s*4\s*$/ }).first()
  if (await stepBtn4.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(stepBtn4).catch(() => {})
    await humanPause('medium')
  }
  await snapManual(page, 'T-16-step-photo', { fullPage: true })

  // T-17: hallazgo — buscar el diálogo "Hallazgo Detectado" si aparece.
  const hallazgo = page.getByText('Hallazgo Detectado', { exact: false }).first()
  if (await hallazgo.isVisible({ timeout: 1500 }).catch(() => false)) {
    await snapManual(page, 'T-17-hallazgo-generar-ot')
    // Cancelar para no crear OT residual.
    const dialog = page.locator('.q-dialog').first()
    if (await dialog.isVisible({ timeout: 1500 }).catch(() => false)) {
      await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
    }
  } else {
    // Fallback: capturamos lo que esté en pantalla (aviso visible para 9.4).
    await snapManual(page, 'T-17-hallazgo-generar-ot', { fullPage: true })
  }

  // T-18: botón "Enviar Checklist Completo" al final.
  const enviar = page
    .getByRole('button', { name: 'Enviar Checklist Completo', exact: false })
    .first()
  if (await enviar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await enviar.scrollIntoViewIfNeeded().catch(() => {})
    await humanPause('short')
  }
  await snapManual(page, 'T-18-checklist-enviar', { fullPage: true })
}

async function flowMeterReading(page: Page): Promise<void> {
  // T-19: ficha del equipo → tab Medidores.
  // Volver al detalle de la OT y desde ahí al equipo.
  await page.goBack().catch(() => {})
  await humanPause('medium')

  // Click en el código del equipo en el detalle (link al /equipment/:id).
  const equipLink = page.locator('a[href*="/equipment/"]').first()
  if (await equipLink.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(equipLink)
    await humanPause('long')
  }

  const medidoresTab = page.getByRole('tab', { name: 'Medidores', exact: false }).first()
  if (await medidoresTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(medidoresTab)
    await humanPause('medium')
  }
  await snapManual(page, 'T-19-medidor-abrir', { fullPage: true })

  // T-20: registrar lectura — el manual indica que esto pasa vía paso
  // MEASUREMENT del checklist. Capturamos el tab Medidores con caption distinto.
  await snapManual(page, 'T-20-medidor-registrar', { fullPage: true })
}

async function flowPredictiveReading(page: Page): Promise<void> {
  await mobileSidebarGo(page, 'Predictivo')

  // Buscar la primera ruta visible.
  const firstRoute = page.locator('a').filter({ hasText: /RD-/ }).first()
  if (await firstRoute.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(firstRoute)
    await humanPause('long')
  } else {
    // Fallback genérico.
    const anyLink = page.locator('a[href*="/predictive/"]').first()
    if (await anyLink.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(anyLink)
      await humanPause('long')
    }
  }
  await snapManual(page, 'T-21-ruta-predictiva-abrir', { fullPage: true })

  // T-22: lectura normal — capturar la primera tarjeta de punto.
  const firstPoint = page.locator('.q-card').first()
  if (await firstPoint.isVisible({ timeout: 2000 }).catch(() => false)) {
    await firstPoint.scrollIntoViewIfNeeded().catch(() => {})
    await humanPause('short')
  }
  await snapManual(page, 'T-22-predictiva-lectura-normal', { fullPage: true })

  // T-23: punto RANGE — buscar uno cuyo texto contenga "≤" (signo de RANGE).
  const rangePoint = page.locator('.q-card').filter({ hasText: /≤/ }).first()
  if (await rangePoint.isVisible({ timeout: 2000 }).catch(() => false)) {
    await rangePoint.scrollIntoViewIfNeeded().catch(() => {})
    await humanPause('short')
  }
  await snapManual(page, 'T-23-predictiva-range', { fullPage: true })

  // T-24: lectura fuera de banda — capturamos el estado actual; un valor
  // rojo/naranja en la última lectura sirve como ilustración.
  await snapManual(page, 'T-24-predictiva-fuera-banda', { fullPage: true })
}

async function flowCloseCorrective(page: Page): Promise<void> {
  // Volver al listado de OTs y abrir una correctiva en estado IN_PROGRESS o
  // COMPLETED para llegar al diálogo de clasificación.
  await mobileSidebarGo(page, 'Órdenes de Trabajo')
  await humanPause('medium')

  const firstWO = page.locator('a[href*="/work-orders/"]').first()
  if (await firstWO.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstWO)
    await humanPause('long')
  }

  // T-25: botón Completar visible en el detalle.
  const completar = page.getByRole('button', { name: 'Completar', exact: false }).first()
  if (await completar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await completar.scrollIntoViewIfNeeded().catch(() => {})
  }
  await snapManual(page, 'T-25-wo-completar-btn', { fullPage: true })

  // T-26: abrir el diálogo y capturar.
  if (await completar.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(completar)
    await humanPause('medium')
  }
  await snapManual(page, 'T-26-dialogo-clasificar')

  // T-27: intento de cerrar sin clasificar.
  const dialog = page.locator('.q-dialog').first()
  if (await dialog.isVisible({ timeout: 1500 }).catch(() => false)) {
    const submit = dialog.getByRole('button', { name: 'Completar', exact: false }).first()
    if (await submit.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(submit).catch(() => {})
      await humanPause('medium')
    }
    await snapManual(page, 'T-27-cierre-bloqueado')
    await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
  } else {
    await snapManual(page, 'T-27-cierre-bloqueado', { fullPage: true })
  }

  // T-28: vista de OT cerrada — buscamos una OT con status CLOSED.
  await mobileSidebarGo(page, 'Órdenes de Trabajo')
  await humanPause('medium')
  // Aquí asumimos que una OT cerrada del seed es la primera o segunda.
  const cerrada = page.locator('a[href*="/work-orders/"]').nth(1)
  if (await cerrada.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(cerrada)
    await humanPause('long')
  }
  await snapManual(page, 'T-28-wo-cerrada-correctiva', { fullPage: true })
}

async function flowClosePreventive(page: Page): Promise<void> {
  // T-29: una OT preventiva cerrada — capturamos el detalle de cualquier
  // OT visible (best-effort).
  await mobileSidebarGo(page, 'Órdenes de Trabajo')
  await humanPause('medium')
  const wo = page.locator('a[href*="/work-orders/"]').nth(2)
  if (await wo.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(wo)
    await humanPause('long')
  }
  await snapManual(page, 'T-29-wo-cerrada-preventiva', { fullPage: true })
}

async function flowScada(page: Page): Promise<void> {
  // T-30: banner de alerta SCADA en el detalle del equipo.
  // Volvemos a equipos y abrimos el primero.
  await mobileSidebarGo(page, 'Equipos')
  await humanPause('medium')
  const firstEq = page.locator('a[href*="/equipment/"]').first()
  if (await firstEq.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstEq)
    await humanPause('long')
  }
  await snapManual(page, 'T-30-scada-banner-alerta', { fullPage: true })

  // T-31: tab SCADA con últimas lecturas.
  const scadaTab = page.getByRole('tab', { name: 'SCADA', exact: false }).first()
  if (await scadaTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(scadaTab)
    await humanPause('medium')
  }
  await snapManual(page, 'T-31-scada-lecturas-tecnico', { fullPage: true })
}

async function flowHistory(page: Page): Promise<void> {
  // T-32: timeline de la OT — abrimos una OT y vamos al tab Timeline.
  await mobileSidebarGo(page, 'Órdenes de Trabajo')
  await humanPause('medium')
  const wo = page.locator('a[href*="/work-orders/"]').first()
  if (await wo.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(wo)
    await humanPause('long')
  }
  const timelineTab = page.getByRole('tab', { name: 'Timeline', exact: false }).first()
  if (await timelineTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(timelineTab)
    await humanPause('medium')
  }
  await snapManual(page, 'T-32-timeline-ot', { fullPage: true })

  // T-33: historial de OTs del equipo.
  const equipLink = page.locator('a[href*="/equipment/"]').first()
  if (await equipLink.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(equipLink)
    await humanPause('long')
  }
  const histTab = page.getByRole('tab', { name: 'Historial', exact: false }).first()
  if (await histTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(histTab)
    await humanPause('medium')
  }
  await snapManual(page, 'T-33-equipment-historial-ot', { fullPage: true })
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runTechnicianManual(): Promise<void> {
  ensureManualDirs()

  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })

  const context = await browser.newContext({
    viewport: VIEWPORT,
    isMobile: true,
    hasTouch: true,
    locale: config.locale,
    deviceScaleFactor: 2,
    recordVideo: { dir: MANUAL_VIDEO_DIR, size: VIEWPORT },
    userAgent:
      'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1',
  })

  const page = await context.newPage()

  try {
    log('═══ Manual TÉCNICO — Juan Pérez (mobile 390x844) ═══')
    await safeFlow('login + dashboard móvil', page, () => flowLoginAndDashboard(page))
    await safeFlow('Sincronización offline', page, () => flowSync(page))
    await safeFlow('Abrir OT asignada', page, () => flowOpenWorkOrder(page))
    await safeFlow('Ejecutar checklist', page, () => flowExecuteChecklist(page))
    await safeFlow('Lectura de medidor', page, () => flowMeterReading(page))
    await safeFlow('Lectura predictiva', page, () => flowPredictiveReading(page))
    await safeFlow('Cerrar OT correctiva', page, () => flowCloseCorrective(page))
    await safeFlow('Cerrar OT preventiva', page, () => flowClosePreventive(page))
    await safeFlow('Alertas SCADA', page, () => flowScada(page))
    await safeFlow('Histórico navegable', page, () => flowHistory(page))
    log('✓ Capturas del manual del técnico generadas')
  } finally {
    await sleep(randBetween(500, 1500))
    await context.close()
    await browser.close()
  }
}

// CLI: tsx scripts/manual/technician.ts
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  ;(async () => {
    await preflight()
    await runTechnicianManual()
  })().catch(err => {
    console.error('technician run failed:', err)
    process.exit(1)
  })
}
