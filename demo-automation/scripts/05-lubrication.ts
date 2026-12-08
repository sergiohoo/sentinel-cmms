import type { Page } from 'playwright'

import { config } from '../config'
import {
  lubricantCatalog,
  lubricationPoints,
  type LubricantCatalogInput,
  type LubricationPointInput,
} from '../data/andina-data'
import {
  clickButton,
  fillLabeled,
  humanClick,
  humanPause,
  humanSelectOption,
  humanType,
  log,
  sleep,
  waitForToast,
} from '../helpers/human'
import { login, sidebarGo, snap } from '../helpers/session'

/**
 * Fase 5: cargar catálogo de lubricantes y crear los puntos de lubricación.
 *
 * Sentinel requiere que el lubricante exista en el catálogo del tenant
 * antes de poder crear un punto — por eso primero poblamos el catálogo.
 */
export async function runLubrication(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 5 — Lubricación (catálogo + puntos)')
  log('══════════════════════════════════════════════════════')

  if (!page.url().includes(config.baseUrl)) {
    await login(page, config.superintendent.username, config.superintendent.password)
  }

  // ── Subfase 5a: catálogo de lubricantes
  log('Subfase 5a — Catálogo de lubricantes')
  await page.goto(`${config.baseUrl}/lubrication/lubricants`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')
  await snap(page, '40_lubricants_empty')

  for (let i = 0; i < lubricantCatalog.length; i++) {
    const lub = lubricantCatalog[i]!
    log(`  [${i + 1}/${lubricantCatalog.length}] ${lub.brand} – ${lub.name}`)
    await createLubricant(page, lub)
    await snap(page, `41_lubricant_${lub.brand}`)
  }

  await humanPause('medium')

  // ── Subfase 5b: puntos de lubricación
  log('Subfase 5b — Puntos de lubricación')
  for (let i = 0; i < lubricationPoints.length; i++) {
    const pt = lubricationPoints[i]!
    log(`  [${i + 1}/${lubricationPoints.length}] ${pt.code} — ${pt.name}`)
    await page.goto(`${config.baseUrl}/lubrication/points/new`, { waitUntil: 'domcontentloaded' })
    await humanPause('medium')
    await fillPointForm(page, pt)
    await clickButton(page, 'Guardar')
    await waitForToast(page, 'positive')
    await page.waitForURL(/\/lubrication(?!\/points\/new)/, { timeout: 10000 }).catch(() => {})
    await humanPause('medium')
    await snap(page, `42_point_${pt.code}`)
  }

  log(`✓ ${lubricantCatalog.length} lubricantes y ${lubricationPoints.length} puntos creados`)
}

async function createLubricant(page: Page, lub: LubricantCatalogInput): Promise<void> {
  await clickButton(page, 'Nuevo lubricante')
  // Nos quedamos con el ÚLTIMO q-dialog visible (si hubiera varios por
  // animación de cierre). :visible filtra a los realmente mostrados.
  const dialog = page.locator('.q-dialog:visible').last()
  await dialog.waitFor({ state: 'visible', timeout: 5000 })
  await humanPause('short')

  // Usamos `scope: dialog` en todos los fills/selects para NO matchear
  // labels homónimos del listado detrás del diálogo.
  await fillLabeled(page, 'Marca', lub.brand, { scope: dialog })
  await sleep(200)
  await fillLabeled(page, 'Nombre', lub.name, { scope: dialog })
  await sleep(200)
  await fillLabeled(page, 'Especificación', lub.specification, { scope: dialog })
  await humanPause('short')

  await humanSelectOption(page, 'Tipo', lub.type, { scope: dialog })
  await sleep(200)
  await humanSelectOption(page, 'Base', lub.base, { scope: dialog })
  await sleep(200)

  await fillLabeled(page, 'Grado de viscosidad', lub.viscosityGrade, { scope: dialog })
  await sleep(200)
  await fillLabeled(page, 'Aplicación', lub.application, { scope: dialog })
  await humanPause('short')

  // El botón Guardar también lo buscamos dentro del dialog — si no,
  // podríamos pegarle al Guardar del form subyacente.
  await clickButton(page, 'Guardar', { scope: dialog })
  await waitForToast(page, 'positive')
  await dialog.waitFor({ state: 'hidden', timeout: 5000 }).catch(() => {})
  await humanPause('short')
}

async function fillPointForm(page: Page, pt: LubricationPointInput): Promise<void> {
  // Identificación
  await fillLabeled(page, 'Código', pt.code)
  await sleep(200)
  await fillLabeled(page, 'Nombre', pt.name)
  await humanPause('short')

  // Equipo — use-input search por código. Filtramos a `.q-menu:visible`
  // por si quedó un popup residual de un select anterior.
  const eqField = page.getByLabel('Equipo', { exact: false }).first()
  await humanClick(eqField)
  await page.keyboard.type(pt.equipmentCode, { delay: 60 })
  await sleep(500)
  const eqOpt = page
    .locator('.q-menu:visible')
    .getByText(`${pt.equipmentCode} —`, { exact: false })
    .first()
  await eqOpt.waitFor({ state: 'visible', timeout: 5000 })
  await humanClick(eqOpt)
  await humanPause('short')

  // Lubricante — use-input search por hint (e.g. "ISO VG 220", "NLGI 2").
  // Buscamos la opción que contenga el hint dentro del menú visible para no
  // caer sobre un separador o un item vacío.
  const lubField = page.getByLabel('Lubricante', { exact: false }).first()
  await humanClick(lubField)
  await page.keyboard.type(pt.lubricantHint, { delay: 60 })
  await sleep(500)
  const lubOpt = page
    .locator('.q-menu:visible [role="option"], .q-menu:visible .q-item')
    .filter({ hasText: pt.lubricantHint })
    .first()
  await lubOpt.waitFor({ state: 'visible', timeout: 5000 })
  await humanClick(lubOpt)
  await humanPause('short')

  // Aplicación
  await humanSelectOption(page, 'Método', pt.method)
  await sleep(200)
  await fillLabeled(page, 'Cantidad', String(pt.quantity), { clearFirst: true })
  await sleep(200)
  await fillLabeled(page, 'Unidad', pt.quantityUnit, { clearFirst: true })
  await humanPause('short')

  // Frecuencia
  await humanSelectOption(page, 'Tipo de frecuencia', pt.frequencyType)
  await sleep(200)
  if (pt.frequencyDays !== undefined) {
    await fillLabeled(page, 'Días entre aplicaciones', String(pt.frequencyDays), { clearFirst: true })
  }
  await humanPause('short')

  // Acceso y seguridad
  await fillLabeled(page, 'Instrucciones de acceso', pt.accessInstructions)
  await sleep(200)
  await fillLabeled(page, 'Notas de seguridad', pt.safetyNotes)
  await humanPause('short')

  if (pt.requiresStopped) {
    // q-toggle no siempre linkea label→input con `for`. Clickear el texto
    // del label es lo más confiable: Quasar propaga el click al toggle.
    const toggleLabel = page
      .getByText('Requiere equipo detenido', { exact: false })
      .first()
    await humanClick(toggleLabel)
    await sleep(200)
  }

  await humanPause('medium')
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runLubrication, 'lubrication'))
}
