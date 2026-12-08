/**
 * Captura de pantallas y video para docs/MANUAL-USUARIO-SUPERINTENDENTE.md
 *
 * Cubre:
 *   - S-01 … S-44   (Carlos Muñoz, viewport 1440x900 desktop)
 *   - SU-01 … SU-05 (Ana Riquelme, viewport 1440x900 desktop, fase 2)
 *
 * El script asume que el seed `seed_chancado_demo --reset` ya corrió. Si
 * detecta condiciones inválidas durante un flujo, captura una screenshot
 * de error en screenshots/error_super_<step>.png y continúa con el
 * siguiente flujo (no aborta; queremos un reporte completo de qué falla).
 *
 * Cada flujo está en su propia función `flowXxx(page)` para que sea fácil
 * comentar uno si está bloqueado por un cambio de UI inesperado.
 */
import { chromium, type BrowserContext, type Page } from 'playwright'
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
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR, snapManual } from '../../helpers/manual'
import { login, logout, sidebarGo } from '../../helpers/session'
import { preflight } from './preflight'

const SUPER_USER = { username: 'carlos.munoz', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }
const SUPERVISOR_USER = { username: 'ana.riquelme', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }

const VIEWPORT = { width: 1440, height: 900 }

// Marca de timestamp que se incluye en nombres de turnos / repuestos / paradas
// que el script crea, para evitar colisiones entre runs sin --reset.
const RUN_ID = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')

// ─────────────────────────────────────────────────────────────────────────────
// Utilidades comunes a todos los flows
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
        path: `${config.screenshotsDir}/error_super_${name}.png`,
        fullPage: true,
      })
      .catch(() => {})
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// FASE 1 — Carlos Muñoz (SUPERINTENDENT)
// ─────────────────────────────────────────────────────────────────────────────

async function flowLoginAndDashboard(page: Page): Promise<void> {
  // S-01 — el login screen ANTES de submit.
  await page.goto(`${config.baseUrl}/login`, { waitUntil: 'domcontentloaded' })
  await humanPause('medium')
  await fillLabeled(page, 'Usuario', SUPER_USER.username)
  await fillLabeled(page, 'Contraseña', SUPER_USER.password)
  await snapManual(page, 'S-01-login')

  // Submit y esperar al dashboard.
  await clickButton(page, 'Iniciar Sesión')
  await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 15000 })
  await humanPause('long')
  await snapManual(page, 'S-02-landing-dashboard', { fullPage: true })
}

async function flowDashboardKpis(page: Page): Promise<void> {
  // El dashboard ya está abierto desde flowLoginAndDashboard.
  // Capturas de cada bloque haciendo scroll progresivo.
  await page.evaluate(() => window.scrollTo({ top: 0 }))
  await humanPause('short')
  await snapManual(page, 'S-03-kpis-planta')

  await page.evaluate(() => window.scrollBy({ top: 220 }))
  await humanPause('short')
  await snapManual(page, 'S-04-kpis-operacionales')

  // Próximas paradas — sección con título "Próximas paradas".
  const proximas = page.getByText('Próximas paradas', { exact: false }).first()
  await proximas.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-05-proximas-paradas')

  // Tendencia de cumplimiento.
  const tendencia = page.getByText('Tendencia de cumplimiento', { exact: false }).first()
  await tendencia.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-06-tendencia-pm-12m')

  // Donut distribución.
  const distrib = page.getByText('Distribución de OTs', { exact: false }).first()
  await distrib.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-07-donut-distribucion-ot')

  // Semáforo de divisiones.
  const semaforo = page.getByText('Semáforo de divisiones', { exact: false }).first()
  await semaforo.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-08-semaforo-divisiones')

  // Top 10 equipos con fallas.
  const topEq = page.getByText('Top 10 equipos', { exact: false }).first()
  await topEq.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-09-top-equipos-fallas')

  // Órdenes críticas.
  const criticas = page.getByText('Órdenes críticas', { exact: false }).first()
  await criticas.scrollIntoViewIfNeeded().catch(() => {})
  await humanPause('short')
  await snapManual(page, 'S-10-ots-criticas-vencidas')

  // Volver al tope para los siguientes flujos.
  await page.evaluate(() => window.scrollTo({ top: 0 }))
  await humanPause('short')
}

async function flowParetoReport(page: Page): Promise<void> {
  // S-11 — desde el dashboard, click en el botón "Abrir reporte" del card Pareto.
  // Si el botón no existe (instancia sin Pareto), navegamos directo.
  const paretoCard = page.getByText('Modos de falla', { exact: false }).first()
  if (await paretoCard.isVisible({ timeout: 2000 }).catch(() => false)) {
    await paretoCard.scrollIntoViewIfNeeded()
    await humanPause('short')
    await snapManual(page, 'S-11-pareto-acceso')

    // Click en "Abrir reporte" cerca del card.
    const abrir = page.getByRole('button', { name: 'Abrir reporte', exact: false }).first()
    if (await abrir.isVisible({ timeout: 2000 }).catch(() => false)) {
      await humanClick(abrir)
    } else {
      await page.goto(`${config.baseUrl}/reports/failure-modes`, { waitUntil: 'domcontentloaded' })
    }
  } else {
    // Fallback: link directo
    await page.goto(`${config.baseUrl}/reports/failure-modes`, { waitUntil: 'domcontentloaded' })
    await humanPause('medium')
    await snapManual(page, 'S-11-pareto-acceso')
  }

  await page.waitForLoadState('networkidle').catch(() => {})
  await humanPause('long')
  await snapManual(page, 'S-12-pareto-30d', { fullPage: true })

  // Cambiar período a 90 días.
  // El control de período suele ser un q-select o un q-btn-toggle.
  const periodo90 = page
    .getByRole('button', { name: '90', exact: false })
    .or(page.getByText('90 días', { exact: false }).first())
    .first()
  if (await periodo90.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(periodo90)
    await humanPause('long')
  }
  await snapManual(page, 'S-13-pareto-90d', { fullPage: true })

  // Drilldown por equipo: scroll hasta la tabla "Por equipo".
  const porEquipo = page.getByText('Por Equipo', { exact: false }).first()
  if (await porEquipo.isVisible({ timeout: 2000 }).catch(() => false)) {
    await porEquipo.scrollIntoViewIfNeeded()
    await humanPause('short')
  }
  await snapManual(page, 'S-14-pareto-por-equipo')

  // Donut categorías.
  const categorias = page.getByText('Categorías', { exact: false }).first()
  if (await categorias.isVisible({ timeout: 2000 }).catch(() => false)) {
    await categorias.scrollIntoViewIfNeeded()
    await humanPause('short')
  }
  await snapManual(page, 'S-15-pareto-categorias')

  // Botón "Exportar CSV" — click + captura, sin esperar el download real.
  const exportBtn = page.getByRole('button', { name: 'Exportar CSV', exact: false }).first()
  if (await exportBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await exportBtn.scrollIntoViewIfNeeded()
    await humanPause('short')
  }
  await snapManual(page, 'S-16-pareto-export-csv')
}

async function flowShifts(page: Page): Promise<void> {
  await sidebarGo(page, 'Turnos')
  await humanPause('medium')
  await snapManual(page, 'S-17-shifts-listado', { fullPage: true })

  // Crear turno con nombre único.
  const nuevo = page.getByRole('button', { name: 'Nuevo turno', exact: false }).first()
  await humanClick(nuevo)
  await humanPause('medium')

  const dialog = page.locator('.q-dialog').first()
  await dialog.waitFor({ state: 'visible', timeout: 5000 })
  await fillLabeled(page, 'Nombre', `Turno Captura ${RUN_ID}`, { scope: dialog })

  // División: click en el q-select y elegir la primera opción visible.
  const divField = dialog.getByLabel('División', { exact: false }).first()
  await humanClick(divField)
  await humanPause('short')
  const divMenu = page.locator('.q-menu:visible').first()
  await divMenu.waitFor({ state: 'visible', timeout: 3000 }).catch(() => {})
  const firstOption = divMenu.locator('.q-item').first()
  if (await firstOption.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstOption)
  }

  await fillLabeled(page, 'Hora de inicio', '07:00', { scope: dialog }).catch(() => {})
  await fillLabeled(page, 'Hora de fin', '19:00', { scope: dialog }).catch(() => {})
  await fillLabeled(page, 'Días on', '7', { scope: dialog }).catch(() => {})
  await fillLabeled(page, 'Días off', '7', { scope: dialog }).catch(() => {})

  await humanPause('short')
  await snapManual(page, 'S-18-shifts-dialog-nuevo')

  await clickButton(page, 'Guardar', { scope: dialog })
  await waitForToast(page, 'any')
  await humanPause('medium')
  await snapManual(page, 'S-19-shifts-creado', { fullPage: true })
}

async function flowCrew(page: Page): Promise<void> {
  await sidebarGo(page, 'Cuadrillas')
  await humanPause('medium')
  await snapManual(page, 'S-20-crew-matriz-inicial', { fullPage: true })

  // Buscar una celda vacía clickeable (".crew-cell" o similar). El layout
  // exacto depende de la implementación; intentamos abrir el diálogo
  // genéricamente buscando un botón "+" en alguna celda.
  const addCell = page
    .locator('button')
    .filter({ hasText: /agregar|añadir|\+/i })
    .first()
  if (await addCell.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(addCell)
    await humanPause('medium')
  }

  const dialog = page.locator('.q-dialog').first()
  if (await dialog.isVisible({ timeout: 2000 }).catch(() => false)) {
    await snapManual(page, 'S-21-crew-dialog-asignar')
    // Cerramos el diálogo sin asignar para no contaminar el seed.
    await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
  } else {
    // Si no se abrió el diálogo, capturamos la matriz tal cual como S-21.
    await snapManual(page, 'S-21-crew-dialog-asignar')
  }

  await humanPause('short')
  await snapManual(page, 'S-22-crew-matriz-asignada', { fullPage: true })
}

async function flowWorkOrderCreate(page: Page): Promise<void> {
  // Vamos a Planes para mostrar generación desde plan.
  await sidebarGo(page, 'Planes')
  await humanPause('medium')
  await snapManual(page, 'S-23-wo-generar-desde-plan', { fullPage: true })

  // Para S-24 a S-26 navegamos al formulario de OT directamente.
  await page.goto(`${config.baseUrl}/work-orders/new`, { waitUntil: 'domcontentloaded' }).catch(() => {})
  await humanPause('long')
  await snapManual(page, 'S-24-wo-form-equipo', { fullPage: true })

  // Avanzar al paso 2 ("Programación") si hay un stepper "Siguiente".
  const next = page.getByRole('button', { name: 'Siguiente', exact: false }).first()
  if (await next.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(next).catch(() => {})
    await humanPause('medium')
  }
  await snapManual(page, 'S-25-wo-form-cuadrilla', { fullPage: true })

  // No creamos la OT (cancelar) — el listado se captura directo.
  await page.goto(`${config.baseUrl}/work-orders`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await snapManual(page, 'S-26-wo-creada-listado', { fullPage: true })
}

async function flowPredictiveThresholds(page: Page): Promise<void> {
  await sidebarGo(page, 'Equipos')
  await humanPause('medium')

  // Abrir el primer equipo crítico de la lista.
  const firstEquip = page.locator('a[href*="/equipment/"]').first()
  if (await firstEquip.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(firstEquip)
    await humanPause('long')
  }

  // Cambiar a tab "Predictivo".
  const predTab = page.getByRole('tab', { name: 'Predictivo', exact: false }).first()
  if (await predTab.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(predTab)
    await humanPause('medium')
  }
  await snapManual(page, 'S-27-equipment-predictivo-tab', { fullPage: true })

  // Capturar S-28/29/30 (UPPER/LOWER/RANGE) — abriendo el primer punto de
  // medición para edición. El botón "Editar" del header del equipo matchea
  // antes que los de las filas de measurement points, así que restringimos
  // la búsqueda al panel del tab Predictivo (q-tab-panel activo).
  const predPanel = page.locator('.q-tab-panel').filter({ hasText: /medición|measurement|vibración|temperatura/i }).first()
  const editBtn = predPanel
    .getByRole('button', { name: 'Editar', exact: false })
    .first()
    .or(predPanel.locator('button[aria-label*="editar" i]').first())
    .first()
  if (await editBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(editBtn)
    await humanPause('medium')
    const dialog = page.locator('.q-dialog').first()
    if (await dialog.isVisible({ timeout: 2000 }).catch(() => false)) {
      // Capturamos el modo del primer punto (suele ser UPPER por seed).
      await snapManual(page, 'S-28-mp-edit-upper')
      // Cambiar tipo de alarma a LOWER si el selector existe.
      const alarmField = dialog.getByLabel('Tipo de alarma', { exact: false }).first()
      if (await alarmField.isVisible({ timeout: 2000 }).catch(() => false)) {
        await humanClick(alarmField)
        await humanPause('short')
        const lowerOpt = page.locator('.q-menu:visible').getByText('LOWER', { exact: false }).first()
        if (await lowerOpt.isVisible({ timeout: 2000 }).catch(() => false)) {
          await humanClick(lowerOpt)
          await humanPause('short')
          await snapManual(page, 'S-29-mp-edit-lower')
        }
        // Cambiar a RANGE.
        await humanClick(alarmField)
        await humanPause('short')
        const rangeOpt = page.locator('.q-menu:visible').getByText('RANGE', { exact: false }).first()
        if (await rangeOpt.isVisible({ timeout: 2000 }).catch(() => false)) {
          await humanClick(rangeOpt)
          await humanPause('short')
          await snapManual(page, 'S-30-mp-edit-range')
        }
      }
      // Cancelar para no guardar cambios destructivos.
      await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
    }
  }

  // Tab SCADA.
  const scadaTab = page.getByRole('tab', { name: 'SCADA', exact: false }).first()
  if (await scadaTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(scadaTab)
    await humanPause('medium')
  }
  await snapManual(page, 'S-31-equipment-scada-tab', { fullPage: true })
}

async function flowInventory(page: Page): Promise<void> {
  await sidebarGo(page, 'Inventario')
  await humanPause('medium')

  // Tab "Niveles de stock".
  const nivelesTab = page.getByRole('tab', { name: 'Niveles de stock', exact: false }).first()
  if (await nivelesTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(nivelesTab)
    await humanPause('medium')
  }
  await snapManual(page, 'S-32-inventory-listado', { fullPage: true })

  // Click "Editar" en la primera fila — scoped al tab activo para no
  // matchear un "Editar" genérico del header.
  const invPanel = page.locator('.q-tab-panel').first()
  const editBtn = invPanel
    .getByRole('button', { name: 'Editar', exact: false })
    .first()
    .or(invPanel.locator('tbody tr').first().locator('button').last())
    .first()
  if (await editBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(editBtn)
    await humanPause('medium')
    const dialog = page.locator('.q-dialog').first()
    await dialog.waitFor({ state: 'visible', timeout: 3000 }).catch(() => {})
    await snapManual(page, 'S-33-inventory-reorder-dialog')

    // Forzar validación inválida: poner min > max → captura error inline.
    await fillLabeled(page, 'Stock mínimo', '999', { scope: dialog, clearFirst: true }).catch(() => {})
    await fillLabeled(page, 'Stock máximo', '10', { scope: dialog, clearFirst: true }).catch(() => {})
    await humanPause('short')
    await snapManual(page, 'S-34-inventory-reorder-validacion')

    // Corregir y capturar el "guardado" sin realmente hacer submit destructivo.
    await fillLabeled(page, 'Stock mínimo', '5', { scope: dialog, clearFirst: true }).catch(() => {})
    await fillLabeled(page, 'Stock máximo', '50', { scope: dialog, clearFirst: true }).catch(() => {})
    await fillLabeled(page, 'Punto de reorden', '15', { scope: dialog, clearFirst: true }).catch(() => {})
    await humanPause('short')
    await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
  }
  await humanPause('short')
  await snapManual(page, 'S-35-inventory-reorder-guardado', { fullPage: true })
}

async function flowShutdowns(page: Page): Promise<void> {
  await sidebarGo(page, 'Paradas')
  await humanPause('medium')
  await snapManual(page, 'S-36-shutdowns-listado', { fullPage: true })

  // Nueva parada — abrir y capturar el formulario.
  const nueva = page.getByRole('button', { name: 'Nueva parada', exact: false }).first()
  if (await nueva.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(nueva)
    await humanPause('long')
  }
  await snapManual(page, 'S-37-shutdown-nueva', { fullPage: true })

  // Forzar validación de deadline: ingresar deadline > start.
  // Como los date pickers de Quasar son complejos, dejamos el form vacío
  // y disparamos el submit para que muestre los errores requeridos.
  const submit = page.getByRole('button', { name: 'Guardar', exact: false }).first()
  if (await submit.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(submit).catch(() => {})
    await humanPause('short')
  }
  await snapManual(page, 'S-38-shutdown-validacion-deadline', { fullPage: true })

  // Volver al listado y abrir un shutdown existente para mostrar el Gantt.
  await sidebarGo(page, 'Paradas')
  await humanPause('medium')
  const firstShutdown = page.locator('a[href*="/shutdowns/"]').first()
  if (await firstShutdown.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstShutdown)
    await humanPause('long')
  }
  await snapManual(page, 'S-39-shutdown-planner', { fullPage: true })
}

async function flowApprovals(page: Page): Promise<void> {
  // S-40 — backlog. Listado de OTs filtrado por estado SOLICITADA.
  await sidebarGo(page, 'Órdenes de Trabajo')
  await humanPause('medium')
  await snapManual(page, 'S-40-backlog-aprobar-ot', { fullPage: true })

  // S-41 — abrir una OT con proveedor externo (la primera del listado).
  const firstWO = page.locator('a[href*="/work-orders/"]').first()
  if (await firstWO.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstWO)
    await humanPause('long')
  }
  await snapManual(page, 'S-41-ot-aprobar-oem', { fullPage: true })
}

async function flowAudit(page: Page): Promise<void> {
  // El audit log vive bajo /admin/audit-log (ruta de admin tenant).
  await page.goto(`${config.baseUrl}/admin/audit-log`, { waitUntil: 'domcontentloaded' }).catch(() => {})
  await humanPause('long')
  await snapManual(page, 'S-42-audit-log-abrir', { fullPage: true })

  // Filtros — abrimos el selector "Acción".
  const accion = page.getByLabel('Acción', { exact: false }).first()
  if (await accion.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(accion)
    await humanPause('short')
  }
  await snapManual(page, 'S-43-audit-log-filtros', { fullPage: true })
  // Cerrar el menú.
  await page.keyboard.press('Escape').catch(() => {})

  // Detalle: click en la primera fila para expandir.
  const firstRow = page.locator('tbody tr').first()
  if (await firstRow.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(firstRow)
    await humanPause('medium')
  }
  await snapManual(page, 'S-44-audit-log-detalle', { fullPage: true })
}

// ─────────────────────────────────────────────────────────────────────────────
// FASE 2 — Ana Riquelme (SUPERVISOR), opcional
// ─────────────────────────────────────────────────────────────────────────────

async function flowSupervisorAna(page: Page, context: BrowserContext): Promise<void> {
  await logout(page, context)
  await login(page, SUPERVISOR_USER.username, SUPERVISOR_USER.password)
  await snapManual(page, 'SU-01-login-ana')
  await snapManual(page, 'SU-02-dashboard-supervisor', { fullPage: true })

  // Abrir una OT correctiva en estado COMPLETED para ver el diálogo de cierre.
  // Usamos la URL con filtros para garantizar que caemos en el tipo correcto;
  // si falla, caemos al listado genérico.
  await page
    .goto(
      `${config.baseUrl}/work-orders?maintenance_type=CM_PLANNED&status=COMPLETED`,
      { waitUntil: 'domcontentloaded' },
    )
    .catch(async () => {
      await sidebarGo(page, 'Órdenes de Trabajo')
    })
  await humanPause('medium')
  // Buscamos el primer link a una OT del listado filtrado.
  const firstWO = page.locator('a[href*="/work-orders/"]').filter({ hasText: /WO-/ }).first()
  if (await firstWO.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(firstWO)
    await humanPause('long')
  } else {
    // Fallback: primer link cualquiera.
    const anyWO = page.locator('a[href*="/work-orders/"]').first()
    if (await anyWO.isVisible({ timeout: 2000 }).catch(() => false)) {
      await humanClick(anyWO)
      await humanPause('long')
    }
  }

  // Click "Completar" para abrir diálogo de clasificación.
  const completar = page.getByRole('button', { name: 'Completar', exact: false }).first()
  if (await completar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(completar)
    await humanPause('medium')
  }
  await snapManual(page, 'SU-03-wo-dialog-clasificar')

  // Intentar cerrar sin llenar → captura del bloqueo.
  const dialog = page.locator('.q-dialog').first()
  if (await dialog.isVisible({ timeout: 2000 }).catch(() => false)) {
    const submit = dialog.getByRole('button', { name: 'Completar', exact: false }).first()
    if (await submit.isVisible({ timeout: 2000 }).catch(() => false)) {
      await humanClick(submit).catch(() => {})
      await humanPause('medium')
    }
    await snapManual(page, 'SU-04-wo-cierre-bloqueado')
    await clickButton(page, 'Cancelar', { scope: dialog }).catch(() => {})
  }

  // SU-05: aprobar ejecución — vista del detalle con la OT en estado COMPLETED.
  await snapManual(page, 'SU-05-aprobar-ejecucion-tecnico', { fullPage: true })
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runSuperintendentManual(): Promise<void> {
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
    log('═══ Manual SUPERINTENDENTE — Fase 1: Carlos Muñoz ═══')
    await safeFlow('login + dashboard', page, () => flowLoginAndDashboard(page))
    await safeFlow('dashboard KPIs', page, () => flowDashboardKpis(page))
    await safeFlow('Pareto modos de falla', page, () => flowParetoReport(page))
    await safeFlow('Turnos', page, () => flowShifts(page))
    await safeFlow('Cuadrillas', page, () => flowCrew(page))
    await safeFlow('Crear OT', page, () => flowWorkOrderCreate(page))
    await safeFlow('Umbrales predictivos + SCADA', page, () => flowPredictiveThresholds(page))
    await safeFlow('Inventario reorden', page, () => flowInventory(page))
    await safeFlow('Paradas', page, () => flowShutdowns(page))
    await safeFlow('Aprobaciones', page, () => flowApprovals(page))
    await safeFlow('Auditoría', page, () => flowAudit(page))

    log('═══ Manual SUPERINTENDENTE — Fase 2: Ana Riquelme ═══')
    await safeFlow('Supervisor (Ana)', page, () => flowSupervisorAna(page, context))

    log('✓ Capturas del manual del superintendente generadas')
  } finally {
    // Pausa breve para que recordVideo flushee el último frame.
    await sleep(randBetween(500, 1500))
    await context.close()
    await browser.close()
  }
}

// CLI: tsx scripts/manual/superintendent.ts
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  ;(async () => {
    await preflight()
    await runSuperintendentManual()
  })().catch(err => {
    console.error('superintendent run failed:', err)
    process.exit(1)
  })
}
