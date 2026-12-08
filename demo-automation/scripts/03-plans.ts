import type { Page } from 'playwright'

import { config } from '../config'
import { plans, type PlanInput } from '../data/andina-data'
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
 * Fase 3: crea los 5 planes de mantenimiento preventivo de la pauta MAD.
 *
 * Para cada plan:
 *   1. Sidebar → Planes → "Nuevo plan"
 *   2. Rellenar código, nombre, tipo, descripción
 *   3. Asociar equipos en el multi-select (use-input, chips)
 *   4. "Agregar trigger" → ajustar intervalo (default CALENDAR 30 días)
 *   5. "Guardar" → redirige a lista
 */
export async function runPlans(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 3 — Planes de mantenimiento (5 planes MAD)')
  log('══════════════════════════════════════════════════════')

  // Si no hay sesión activa, login
  if (!page.url().includes(config.baseUrl)) {
    await login(page, config.superintendent.username, config.superintendent.password)
  }

  await sidebarGo(page, 'Planes')
  await humanPause('long')
  await snap(page, '20_plans_list')

  for (let i = 0; i < plans.length; i++) {
    const p = plans[i]!
    log(`[${i + 1}/${plans.length}] Creando plan ${p.code}`)

    if (i === 0) {
      await clickButton(page, 'Nuevo plan')
    } else {
      await page.goto(`${config.baseUrl}/maintenance/plans/new`, { waitUntil: 'domcontentloaded' })
    }
    await page.waitForURL(/\/maintenance\/plans\/new/, { timeout: 10000 })
    await humanPause('medium')

    await fillPlanForm(page, p)

    await clickButton(page, 'Guardar')
    await waitForToast(page, 'positive')
    await page.waitForURL(/\/maintenance\/plans(?!\/new)/, { timeout: 10000 }).catch(() => {})
    await humanPause('medium')
    await snap(page, `21_plan_${p.code}`)
  }

  log(`✓ ${plans.length} planes creados`)
}

async function fillPlanForm(page: Page, p: PlanInput): Promise<void> {
  // Información general
  await fillLabeled(page, 'Código', p.code)
  await humanPause('short')
  await fillLabeled(page, 'Nombre', p.name)
  await humanPause('short')

  await humanSelectOption(page, 'Tipo de mantenimiento', p.maintenanceType)
  await humanPause('short')

  await fillLabeled(page, 'Descripción', p.description)
  await humanPause('medium')

  // ── Equipos asociados (multi-select con use-input)
  log(`  → asociando ${p.equipmentCodes.length} equipos`)
  const equipField = page.getByLabel('Equipos', { exact: false }).first()
  await humanClick(equipField)
  await humanPause('short')

  for (const code of p.equipmentCodes) {
    // Escribimos el código; el q-select con input-debounce=300 filtrará
    await page.keyboard.type(code, { delay: 60 })
    await sleep(500)
    // Scope a `.q-menu:visible` para no caer en popups residuales.
    const opt = page
      .locator('.q-menu:visible')
      .getByText(`${code} —`, { exact: false })
      .first()
    await opt.waitFor({ state: 'visible', timeout: 4000 })
    await humanClick(opt)
    await sleep(300)
    // Limpiar el input para el próximo código
    await page.keyboard.press('Control+A')
    await page.keyboard.press('Backspace')
    await sleep(200)
  }
  // Cerrar el dropdown con Escape (clicar fuera no funciona cuando el
  // q-menu teletransportado se superpone al subtítulo).
  await page.keyboard.press('Escape')
  await page
    .locator('.q-menu:visible')
    .waitFor({ state: 'hidden', timeout: 3000 })
    .catch(() => {})
  await humanPause('medium')

  // ── Trigger (Calendario)
  log(`  → agregando trigger CALENDAR cada ${p.trigger.intervalDays} días`)
  await clickButton(page, 'Agregar trigger')
  await humanPause('short')

  // La expansion-item recién creada aparece al final. Esperamos a que
  // renderice y usamos su role="button" para expandirla (más preciso
  // que seleccionar el primer `.q-item` o `.q-expansion-item__toggle-icon`).
  const expansion = page.locator('.q-expansion-item').last()
  await expansion.waitFor({ state: 'visible', timeout: 5000 })
  const header = expansion.getByRole('button').first()
  await humanClick(header)
  await expansion
    .locator('[aria-expanded="true"]')
    .waitFor({ state: 'visible', timeout: 3000 })
    .catch(() => {})
  await humanPause('short')

  // Cambiar intervalo de días (default 30). Scope al panel expandido
  // para no matchear un input homónimo de otro trigger abierto.
  await fillLabeled(page, 'Intervalo (días)', String(p.trigger.intervalDays), {
    scope: expansion,
    clearFirst: true,
  })
  await humanPause('short')

  if (p.trigger.toleranceBefore !== undefined) {
    await fillLabeled(page, 'Tolerancia antes', String(p.trigger.toleranceBefore), {
      scope: expansion,
      clearFirst: true,
    })
    await sleep(200)
  }
  if (p.trigger.toleranceAfter !== undefined) {
    await fillLabeled(page, 'Tolerancia después', String(p.trigger.toleranceAfter), {
      scope: expansion,
      clearFirst: true,
    })
    await sleep(200)
  }

  await humanPause('medium')
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runPlans, 'plans'))
}
