import type { Page } from 'playwright'

import { config } from '../config'
import { equipment, type EquipmentInput } from '../data/andina-data'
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
 * Fase 2: login como superintendente y cargar la flota de 10 equipos.
 *
 * Flujo por equipo:
 *   1. /equipment → click "Nuevo equipo"
 *   2. Rellenar form (código, nombre, área, criticidad, marca, modelo, etc.)
 *   3. Click "Guardar" → Sentinel redirige al detail page
 *   4. Volver a /equipment para el siguiente
 */
export async function runEquipment(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 2 — Equipos de la flota MAD')
  log('══════════════════════════════════════════════════════')

  await login(page, config.superintendent.username, config.superintendent.password)
  await humanPause('long')
  await snap(page, '10_super_dashboard')

  await sidebarGo(page, 'Equipos')
  await humanPause('long')
  await snap(page, '11_equipment_list')

  for (let i = 0; i < equipment.length; i++) {
    const eq = equipment[i]!
    log(`[${i + 1}/${equipment.length}] Creando ${eq.code} — ${eq.name}`)

    // Navegar a formulario de nuevo equipo. Usamos URL directa para no
    // depender del botón si ya estamos navegando.
    if (i === 0) {
      await clickButton(page, 'Nuevo equipo')
    } else {
      await page.goto(`${config.baseUrl}/equipment/new`, { waitUntil: 'domcontentloaded' })
    }
    await page.waitForURL(/\/equipment\/new/, { timeout: 10000 })
    await humanPause('medium')

    await fillEquipmentForm(page, eq)

    await clickButton(page, 'Guardar')
    await waitForToast(page, 'positive')
    // El form redirige al detail tras guardar; esperamos salida de /new
    await page.waitForURL(url => !url.pathname.endsWith('/equipment/new'), { timeout: 10000 }).catch(() => {})
    await humanPause('medium')
    await snap(page, `12_equipment_${eq.code}`)
  }

  log(`✓ ${equipment.length} equipos creados`)
  await sidebarGo(page, 'Equipos')
  await humanPause('medium')
}

async function fillEquipmentForm(page: Page, eq: EquipmentInput): Promise<void> {
  // Información básica — orden visual del formulario
  await fillLabeled(page, 'Código', eq.code)
  await humanPause('short')
  await fillLabeled(page, 'Nombre', eq.name)
  await humanPause('short')

  // Área — el label de la opción es "CHP — Chancado Primario (División)"
  // Buscamos por el prefijo "CHP —" que es inequívoco.
  await humanSelectOption(page, 'Área', `${eq.areaCode} —`)
  await humanPause('short')

  await humanSelectOption(page, 'Criticidad', eq.criticality)
  await humanPause('short')

  await humanSelectOption(page, 'Estado', eq.status)
  await humanPause('short')

  await fillLabeled(page, 'Marca', eq.brand)
  await sleep(200)
  await fillLabeled(page, 'Modelo', eq.model)
  await sleep(200)
  await fillLabeled(page, 'Fabricante', eq.manufacturer)
  await humanPause('short')

  await fillLabeled(page, 'Descripción', eq.description)
  await humanPause('short')

  // Sección "Especificaciones técnicas"
  await fillLabeled(page, 'Potencia nominal', eq.ratedPower)
  await sleep(200)
  await fillLabeled(page, 'Capacidad nominal', eq.ratedCapacity)
  await humanPause('medium')
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runEquipment, 'equipment'))
}
