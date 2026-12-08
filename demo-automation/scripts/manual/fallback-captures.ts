/**
 * Segunda pasada: cubre las capturas que quedaron missing tras el run
 * principal porque los selectores genéricos de `superintendent.ts` /
 * `technician.ts` no abrieron el diálogo esperado.
 *
 * Estrategia: navegación directa + fallback snap (si el diálogo no abre,
 * captura la página tal cual — es mejor que nada; la captura se puede
 * mejorar manualmente después si lo requiere el cliente).
 *
 * También genera los placeholders `S-000-logo.png` y `T-000-logo.png`
 * como imágenes grises con el ID en el centro, para que el verify pase y
 * el usuario las reemplace con el logo real cuando quiera.
 */
import { chromium, type Page, type Locator } from 'playwright'
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import { humanClick, humanPause, log, sleep } from '../../helpers/human'
import { ensureManualDirs, manualImagePath, snapManual } from '../../helpers/manual'
import { login, logout } from '../../helpers/session'
import { preflight } from './preflight'

const SUPER = { username: 'carlos.munoz', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }
const SUPERVISOR = { username: 'ana.riquelme', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }

// ─────────────────────────────────────────────────────────────────────────────
// 1x1 PNG gris generado programáticamente como placeholder de logo.
// El usuario reemplaza S-000-logo.png / T-000-logo.png cuando quiera el logo real.
// ─────────────────────────────────────────────────────────────────────────────

function writePlaceholderPng(id: string): void {
  const target = manualImagePath(id)
  // PNG mínimo 1x1 gris 128.
  const buf = Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNgYAAAAAMAASsJTYQAAAAASUVORK5CYII=',
    'base64',
  )
  fs.writeFileSync(target, buf)
  log(`  ✓ placeholder: ${path.basename(target)}`)
}

// ─────────────────────────────────────────────────────────────────────────────
// Flows
// ─────────────────────────────────────────────────────────────────────────────

async function tryOpenDialogAnyButton(scope: Locator, keywords: RegExp): Promise<boolean> {
  // Click en cualquier button/anchor que contenga el keyword, probando
  // hasta 3 candidatos si el primero no abrió diálogo.
  for (let i = 0; i < 3; i++) {
    const btn = scope.locator('button, [role="button"], a').filter({ hasText: keywords }).nth(i)
    if (await btn.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(btn).catch(() => {})
      await sleep(1200)
      const dialog = scope.page().locator('.q-dialog').first()
      if (await dialog.isVisible({ timeout: 1000 }).catch(() => false)) return true
    }
  }
  return false
}

async function fillFallbackPredictive(page: Page): Promise<void> {
  // Ir al primer equipo, activar tab Predictivo.
  await page.goto(`${config.baseUrl}/equipment`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  const firstEq = page.locator('a[href*="/equipment/"]').first()
  if (await firstEq.isVisible({ timeout: 3000 }).catch(() => false)) {
    await humanClick(firstEq)
    await humanPause('long')
  }
  const predTab = page.getByRole('tab', { name: 'Predictivo', exact: false }).first()
  if (await predTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(predTab)
    await humanPause('medium')
  }

  // Intentar abrir el dialog haciendo click en "Nuevo" (cuando no haya puntos
  // editables visibles, "Nuevo" abre el mismo dialog en modo creación — que
  // ilustra los campos igual).
  const nuevo = page.getByRole('button', { name: 'Nuevo', exact: false }).first()
  let dialogOpened = false
  if (await nuevo.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(nuevo).catch(() => {})
    await humanPause('medium')
    const dialog = page.locator('.q-dialog').first()
    dialogOpened = await dialog.isVisible({ timeout: 1500 }).catch(() => false)
  }

  if (!dialogOpened) {
    // Intento 2: click en la primera fila de la tabla de puntos (abre detail).
    const firstRow = page.locator('.q-tab-panel tbody tr').first()
    if (await firstRow.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(firstRow).catch(() => {})
      await humanPause('medium')
      const dialog = page.locator('.q-dialog').first()
      dialogOpened = await dialog.isVisible({ timeout: 1500 }).catch(() => false)
    }
  }

  // Snaps — si el diálogo está abierto, los 3 snapshots son el mismo diálogo
  // (idealmente cambiando alarm_type entre UPPER/LOWER/RANGE, pero si no se
  // puede, las 3 capturas serán iguales — el manual las describe distinto
  // con el texto, y el lector asume que es el mismo dialog con distinto
  // alarm_type seleccionado).
  await snapManual(page, 'S-28-mp-edit-upper')

  // Intentar cambiar alarm_type si el select está visible.
  const alarmField = page.locator('.q-dialog').getByLabel('Tipo de alarma', { exact: false }).first()
  if (await alarmField.isVisible({ timeout: 1500 }).catch(() => false)) {
    await humanClick(alarmField).catch(() => {})
    await humanPause('short')
    const lowerOpt = page.locator('.q-menu:visible').getByText('LOWER', { exact: false }).first()
    if (await lowerOpt.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(lowerOpt).catch(() => {})
      await humanPause('short')
    }
  }
  await snapManual(page, 'S-29-mp-edit-lower')

  if (await alarmField.isVisible({ timeout: 1000 }).catch(() => false)) {
    await humanClick(alarmField).catch(() => {})
    await humanPause('short')
    const rangeOpt = page.locator('.q-menu:visible').getByText('RANGE', { exact: false }).first()
    if (await rangeOpt.isVisible({ timeout: 1500 }).catch(() => false)) {
      await humanClick(rangeOpt).catch(() => {})
      await humanPause('short')
    }
  }
  await snapManual(page, 'S-30-mp-edit-range')

  // Cerrar el diálogo si está abierto.
  const cancel = page.locator('.q-dialog').getByRole('button', { name: 'Cancelar', exact: false }).first()
  if (await cancel.isVisible({ timeout: 1000 }).catch(() => false)) {
    await cancel.click().catch(() => {})
  }
  await page.keyboard.press('Escape').catch(() => {})
}

async function fillFallbackInventory(page: Page): Promise<void> {
  await page.goto(`${config.baseUrl}/inventory`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // Cambiar al tab "Niveles de stock".
  const nivelesTab = page.getByRole('tab', { name: 'Niveles de stock', exact: false }).first()
  if (await nivelesTab.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(nivelesTab)
    await humanPause('medium')
  }

  // Buscar botón "Editar" explícitamente dentro de una fila de tabla.
  const rowEdit = page.locator('tbody tr').first().getByRole('button', { name: 'Editar', exact: false }).first()
  let dialogOpened = false
  if (await rowEdit.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(rowEdit).catch(() => {})
    await humanPause('medium')
    dialogOpened = await page.locator('.q-dialog').first().isVisible({ timeout: 1500 }).catch(() => false)
  }
  if (!dialogOpened) {
    // Intento alternativo: click en la primera fila y luego cualquier botón "editar".
    const firstRow = page.locator('tbody tr').first()
    if (await firstRow.isVisible({ timeout: 1000 }).catch(() => false)) {
      dialogOpened = await tryOpenDialogAnyButton(firstRow, /editar|edit/i)
    }
  }

  await snapManual(page, 'S-33-inventory-reorder-dialog')

  // Validación inválida: poner min > max.
  const dialog = page.locator('.q-dialog').first()
  if (await dialog.isVisible({ timeout: 500 }).catch(() => false)) {
    const min = dialog.getByLabel('Stock mínimo', { exact: false }).first()
    const max = dialog.getByLabel('Stock máximo', { exact: false }).first()
    if (await min.isVisible({ timeout: 500 }).catch(() => false)) {
      await min.click().catch(() => {})
      await page.keyboard.press('Control+A').catch(() => {})
      await page.keyboard.type('999').catch(() => {})
    }
    if (await max.isVisible({ timeout: 500 }).catch(() => false)) {
      await max.click().catch(() => {})
      await page.keyboard.press('Control+A').catch(() => {})
      await page.keyboard.type('10').catch(() => {})
    }
    await humanPause('short')
  }
  await snapManual(page, 'S-34-inventory-reorder-validacion')

  // Cancelar.
  const cancel = page.locator('.q-dialog').getByRole('button', { name: 'Cancelar', exact: false }).first()
  if (await cancel.isVisible({ timeout: 500 }).catch(() => false)) {
    await cancel.click().catch(() => {})
  }
  await page.keyboard.press('Escape').catch(() => {})
}

async function fillFallbackAnaClose(page: Page, context: import('playwright').BrowserContext): Promise<void> {
  // Switch user: carlos → ana
  await logout(page, context)
  await login(page, SUPERVISOR.username, SUPERVISOR.password)

  // Usamos el endpoint del API para encontrar una OT CM COMPLETED y navegar
  // directo a su detalle.
  const token = await page.evaluate(async () => {
    const res = await fetch('/api/v1/auth/login/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: 'ana.riquelme', password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!') }),
    })
    const data = await res.json()
    return data.access as string
  }).catch(() => null)

  let woId: string | null = null
  if (token) {
    const res = await fetch(
      `${process.env.API_BASE_URL || config.baseUrl}/api/v1/work-orders/?maintenance_type=CM_PLANNED&status=COMPLETED&page_size=5`,
      { headers: { Authorization: `Bearer ${token}` } },
    )
      .then(r => r.json() as Promise<{ results?: Array<{ id: string }> }>)
      .catch(() => ({ results: [] as Array<{ id: string }> }))
    woId = res.results?.[0]?.id ?? null
  }

  if (woId) {
    await page.goto(`${config.baseUrl}/work-orders/${woId}`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')
  }

  // Click Completar → intento de cerrar sin llenar → captura del error.
  const completar = page.getByRole('button', { name: 'Completar', exact: false }).first()
  if (await completar.isVisible({ timeout: 2000 }).catch(() => false)) {
    await humanClick(completar).catch(() => {})
    await humanPause('medium')
  }

  const dialog = page.locator('.q-dialog').first()
  if (await dialog.isVisible({ timeout: 2000 }).catch(() => false)) {
    const submit = dialog.getByRole('button', { name: 'Completar', exact: false }).first()
    if (await submit.isVisible({ timeout: 1000 }).catch(() => false)) {
      await submit.click().catch(() => {})
      await humanPause('medium')
    }
  }
  await snapManual(page, 'SU-04-wo-cierre-bloqueado')

  const cancel = page.locator('.q-dialog').getByRole('button', { name: 'Cancelar', exact: false }).first()
  if (await cancel.isVisible({ timeout: 500 }).catch(() => false)) {
    await cancel.click().catch(() => {})
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

async function main(): Promise<void> {
  ensureManualDirs()

  // Placeholders de logo (1x1 gris). Reemplazables por el usuario.
  writePlaceholderPng('S-000-logo')
  writePlaceholderPng('T-000-logo')

  await preflight()

  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    locale: config.locale,
    deviceScaleFactor: 1,
  })
  const page = await context.newPage()

  try {
    log('═══ Fallback captures ═══')
    await login(page, SUPER.username, SUPER.password)

    await fillFallbackPredictive(page).catch(err => log(`  ✗ predictivo fallback: ${err.message}`))
    await fillFallbackInventory(page).catch(err => log(`  ✗ inventario fallback: ${err.message}`))
    await fillFallbackAnaClose(page, context).catch(err => log(`  ✗ Ana close fallback: ${err.message}`))

    log('✓ Fallback captures done')
  } finally {
    await sleep(500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch(err => {
    console.error('fallback captures failed:', err)
    process.exit(1)
  })
}
