import type { Page } from 'playwright'

import { config } from '../config'
import {
  procedureCambioRevestimientos,
  type ProcedureStepInput,
} from '../data/andina-data'
import {
  clickButton,
  fillLabeled,
  humanClick,
  humanPause,
  humanSelectOption,
  log,
  sleep,
  waitForToast,
} from '../helpers/human'
import { login, sidebarGo, snap } from '../helpers/session'

/**
 * Fase 4: crea el procedimiento "Cambio de Revestimientos" con 8 pasos
 * tipados, asociado al plan semestral (PLAN-MAD-SEMESTRAL).
 *
 * El ProcedureBuilderPage es una SPA con lista a la izquierda y editor
 * a la derecha. Flujo:
 *   1. Sidebar → Procedimientos
 *   2. Click "Nuevo" (editor en blanco)
 *   3. Seleccionar plan, llenar nombre/duración/personal/tools
 *   4. Marcar EPP y permisos (multi-select)
 *   5. Por cada paso: "Agregar paso" → expandir → llenar → ajustar tipo
 *   6. Click "Guardar" (card-actions abajo)
 */
export async function runProcedure(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 4 — Procedimiento: Cambio de Revestimientos')
  log('══════════════════════════════════════════════════════')

  if (!page.url().includes(config.baseUrl)) {
    await login(page, config.superintendent.username, config.superintendent.password)
  }

  await sidebarGo(page, 'Procedimientos')
  await humanPause('long')
  await snap(page, '30_procedures_list')

  // Click "Nuevo" en la lista de la izquierda
  await clickButton(page, 'Nuevo')
  await humanPause('medium')

  const proc = procedureCambioRevestimientos

  // Plan de mantenimiento (buscar por código)
  log(`  → plan: ${proc.linkedPlanCode}`)
  await humanSelectOption(page, 'Plan de mantenimiento', proc.linkedPlanCode)
  await humanPause('short')

  await fillLabeled(page, 'Nombre del procedimiento', proc.name)
  await humanPause('short')

  await fillLabeled(page, 'Duración (min)', String(proc.estimatedDurationMinutes), { clearFirst: true })
  await sleep(200)
  await fillLabeled(page, 'N° personas', String(proc.requiredPersonnelCount), { clearFirst: true })
  await humanPause('short')

  await fillLabeled(page, 'Herramientas requeridas', proc.requiredTools)
  await humanPause('short')

  // EPP — multi-select con chips. Filtramos a `.q-menu:visible` para no
  // caer en un popup ya cerrado que quedó en el DOM.
  log(`  → EPP: ${proc.ppe.join(', ')}`)
  await pickMultiSelect(page, 'EPP requerido', proc.ppe)
  await humanPause('short')

  // Permisos de seguridad
  log(`  → Permisos: ${proc.safetyPermits.join(', ')}`)
  await pickMultiSelect(page, 'Permisos de seguridad', proc.safetyPermits)
  await humanPause('medium')

  // ── Pasos del checklist
  for (let i = 0; i < proc.steps.length; i++) {
    const step = proc.steps[i]!
    log(`  → Paso ${i + 1}/${proc.steps.length}: ${step.stepType}`)
    await addStep(page, step, i)
  }

  await humanPause('medium')
  await clickButton(page, 'Guardar')
  await waitForToast(page, 'positive')
  await humanPause('long')
  await snap(page, '31_procedure_saved')

  log('✓ Procedimiento "Cambio de Revestimientos" creado')
}

async function addStep(
  page: Page,
  step: ProcedureStepInput,
  idx: number,
): Promise<void> {
  await clickButton(page, 'Agregar paso')
  await humanPause('short')

  // La nueva expansion-item aparece colapsada al final de la lista.
  // Esperamos a que renderice antes de intentar expandirla.
  const expansions = page.locator('.q-expansion-item')
  await expansions.nth(idx).waitFor({ state: 'visible', timeout: 5000 })
  const target = expansions.nth(idx)
  await target.scrollIntoViewIfNeeded()

  // El header de q-expansion-item tiene role="button" — más preciso que
  // `.q-item.first()`, que puede ser un item interior.
  const header = target.getByRole('button').first()
  await humanClick(header)
  // Esperamos a que el panel expanda (aria-expanded=true)
  await target
    .locator('[aria-expanded="true"]')
    .waitFor({ state: 'visible', timeout: 3000 })
    .catch(() => {})
  await humanPause('short')

  // Todos los inputs del paso se buscan DENTRO del q-expansion-item actual.
  // Así no dependemos de `.last()` global ni nos confundimos con otros
  // pasos también en DOM (Quasar mantiene montados los colapsados).
  await fillLabeled(page, 'Descripción', step.description, { scope: target })
  await humanPause('short')

  if (step.stepType !== 'Verificación (sí/no)') {
    await humanSelectOption(page, 'Tipo de paso', step.stepType, { scope: target })
    await humanPause('short')
  }

  if (step.stepType === 'Medición' || step.stepType === 'Torque') {
    if (step.min !== undefined) {
      await fillLabeled(page, 'Mín.', String(step.min), { scope: target })
      await sleep(200)
    }
    if (step.max !== undefined) {
      await fillLabeled(page, 'Máx.', String(step.max), { scope: target })
      await sleep(200)
    }
    if (step.unit) {
      await fillLabeled(page, 'Unidad', step.unit, { scope: target })
      await sleep(200)
    }
  }

  if (step.safetyNote) {
    await fillLabeled(page, 'Nota de seguridad', step.safetyNote, { scope: target })
    await sleep(200)
  }

  await humanPause('short')

  // Colapsar el paso actual (click en el header)
  await humanClick(header)
  await sleep(400)
}

/**
 * Multi-select Quasar: abre el popup, clickea cada opción por texto,
 * cierra con Escape. Filtramos a `.q-menu:visible` para no caer en
 * popups residuales de otros selects.
 */
async function pickMultiSelect(
  page: Page,
  fieldLabel: string,
  items: readonly string[],
): Promise<void> {
  const field = page.getByLabel(fieldLabel, { exact: false }).first()
  await humanClick(field)
  await humanPause('short')
  const menu = page.locator('.q-menu:visible').last()
  await menu.waitFor({ state: 'visible', timeout: 5000 })
  for (const item of items) {
    const opt = menu.getByText(item, { exact: true }).first()
    await opt.waitFor({ state: 'visible', timeout: 4000 })
    await humanClick(opt)
    await sleep(250)
  }
  await page.keyboard.press('Escape')
  await menu.waitFor({ state: 'hidden', timeout: 2000 }).catch(() => {})
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runProcedure, 'procedure'))
}
