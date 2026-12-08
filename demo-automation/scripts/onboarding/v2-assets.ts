/**
 * V2 — Activos del tenant ANDINA.
 *
 * Narrativa:
 *   1. Login como superintendente Carlos Ibáñez.
 *   2. Crear 16 equipos (chancadores, harneros, cintas) vía formulario.
 *   3. Por equipo crítico, crear puntos de medición predictiva (vibración,
 *      presión, temperatura) con los 3 tipos de umbral (UPPER/LOWER/RANGE).
 *   4. Configurar 5 alarmas SCADA (crea los tags inline con el diálogo
 *      "Nuevo tag" del tab SCADA).
 *   5. Catálogo de lubricantes (3 entradas) + puntos de lubricación (3) +
 *      umbrales de análisis de aceite.
 *
 * Viewport 1440x900. Video: ~18-22 min.
 */
import { chromium, type BrowserContext, type Page } from 'playwright'
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import {
  clickButton,
  expectToastPositive,
  fillLabeled,
  humanClick,
  humanPause,
  humanSelectOption,
  log,
  sleep,
  waitDialogClosed,
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { login } from '../../helpers/session'
import { hideSubtitle, showSubtitle, subtitleBeat } from '../../helpers/subtitles'
import {
  EQUIPMENT,
  LUBRICANTS,
  LUBRICATION_POINTS,
  MEASUREMENT_POINTS,
  OIL_THRESHOLDS,
  PASSWORD,
  PREDICTIVE_TECHNIQUES,
  SCADA_ALARMS,
  SCADA_TAGS,
  SUPER_USER,
  type EquipmentSpec,
  type LubricantSpec,
  type LubricationPointSpec,
  type MeasurementPointSpec,
  type OilThresholdSpec,
  type ScadaAlarmSpec,
  type ScadaTagSpec,
} from './data'

const VIEWPORT = { width: 1440, height: 900 }

// ─────────────────────────────────────────────────────────────────────────────
// Utilidades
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
        path: `${config.screenshotsDir}/error_onboarding_v2_${name.replace(/\s+/g, '_')}.png`,
        fullPage: true,
      })
      .catch(() => {})
    // V2 puede continuar aunque falle un sub-flujo (los siguientes usan IDs
    // de catálogos distintos). No re-lanzamos.
  }
}

async function getToken(page: Page): Promise<string | null> {
  return page.evaluate(() => localStorage.getItem('access_token'))
}

async function findEquipmentIdByCode(page: Page, code: string): Promise<string | null> {
  const token = await getToken(page)
  if (!token) return null
  const resp = await page.request.get(
    `${config.apiBaseUrl}/api/v1/equipment/?search=${encodeURIComponent(code)}&page_size=50`,
    { headers: { Authorization: `Bearer ${token}` } },
  )
  if (!resp.ok()) return null
  const data = (await resp.json()) as { results?: Array<{ id?: string; code?: string }> }
  const found = (data.results ?? []).find(e => (e.code ?? '').toUpperCase() === code.toUpperCase())
  return found?.id ?? null
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 1 — Crear equipos
// ─────────────────────────────────────────────────────────────────────────────

async function flowEquipment(page: Page): Promise<void> {
  await subtitleBeat(page, '1/5 · Cargamos la flota: 16 equipos críticos de chancado', 2500)
  await page.goto(`${config.baseUrl}/equipment`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  for (const [idx, eq] of EQUIPMENT.entries()) {
    await showSubtitle(page, `Equipo ${idx + 1}/${EQUIPMENT.length} — ${eq.code} · ${eq.name}`)

    await page.goto(`${config.baseUrl}/equipment/new`, { waitUntil: 'domcontentloaded' })
    await humanPause('medium')
    await fillEquipmentForm(page, eq)

    await clickButton(page, 'Guardar')
    // Fail-fast: si el toast es negativo (validación 400 del backend) lanza
    // con el texto exacto. Antes los .catch silenciaban y los 16 equipos
    // terminaban en 0 creados sin que nada en el log lo evidenciara.
    await expectToastPositive(page)
    await page.waitForURL(url => !url.pathname.endsWith('/equipment/new'), { timeout: 10000 })
    await humanPause('medium')
  }
  await subtitleBeat(page, `✓ ${EQUIPMENT.length} equipos creados`, 2000)
}

async function fillEquipmentForm(page: Page, eq: EquipmentSpec): Promise<void> {
  await fillLabeled(page, 'Código', eq.code, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Nombre', eq.name, { fast: true })
  await humanPause('short')
  // Área — label es "CHP — Chancado Primario (División)". Buscamos por el
  // prefijo del code que es inequívoco dentro del tenant ANDINA.
  await humanSelectOption(page, 'Área', `${eq.area} —`)
  await humanPause('short')
  // Criticidad — el label es "A - Crítico", "B - Importante", "C - General".
  const critLabel =
    eq.criticality === 'A_CRITICAL' ? 'A - Crítico'
      : eq.criticality === 'B_IMPORTANT' ? 'B - Importante'
        : 'C - General'
  await humanSelectOption(page, 'Criticidad', critLabel)
  await humanPause('short')
  await fillLabeled(page, 'Marca', eq.brand, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Modelo', eq.model, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Potencia nominal', eq.ratedPower, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Capacidad nominal', eq.ratedCapacity, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Condiciones operacionales', eq.operating, { fast: true })
  await humanPause('medium')
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 2 — Puntos de medición predictiva por equipo
// ─────────────────────────────────────────────────────────────────────────────

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 1.5 — Catálogo de técnicas predictivas (prerequisito de los MPs)
//
// El backend exige `technique` FK al crear MeasurementPoint y no hay seed
// automático del catálogo. Este flow crea las técnicas via UI antes del flow
// de MPs. Idempotente: si la técnica ya existe (search por code), salta.
// ─────────────────────────────────────────────────────────────────────────────

async function flowPredictiveTechniques(page: Page): Promise<void> {
  await subtitleBeat(page, 'Cargamos el catálogo de técnicas predictivas', 2000)

  const token = await getToken(page)
  if (!token) throw new Error('flowPredictiveTechniques: no JWT')

  for (const tech of PREDICTIVE_TECHNIQUES) {
    // Idempotency check via API antes de tocar la UI.
    const probe = await page.request.get(
      `${config.apiBaseUrl}/api/v1/predictive/techniques/?search=${encodeURIComponent(tech.code)}&page_size=20`,
      { headers: { Authorization: `Bearer ${token}` } },
    )
    if (probe.ok()) {
      const data = (await probe.json()) as { results?: Array<{ code?: string }> }
      const exists = (data.results ?? []).some(t => (t.code ?? '').toUpperCase() === tech.code.toUpperCase())
      if (exists) {
        log(`  · técnica ${tech.code} ya existe, salto`)
        continue
      }
    }

    await showSubtitle(page, `Técnica predictiva — ${tech.code} ${tech.name}`)
    await page.goto(`${config.baseUrl}/settings/predictive-techniques`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')

    await clickButton(page, 'Nueva técnica')
    await humanPause('medium')

    const dialog = page.locator('.q-dialog:visible').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    await fillLabeled(page, 'Código', tech.code, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Nombre', tech.name, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Descripción', tech.description, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Referencia estándar', tech.standardReference, { scope: dialog, fast: true })
    await humanPause('medium')

    await clickButton(page, 'Guardar', { scope: dialog })
    await expectToastPositive(page)
    await waitDialogClosed(page)
  }

  await subtitleBeat(page, `✓ ${PREDICTIVE_TECHNIQUES.length} técnicas en catálogo`, 1500)
}

async function flowMeasurementPoints(page: Page): Promise<void> {
  await subtitleBeat(page, '2/5 · Puntos de medición predictiva', 2500)

  // Agrupamos los MPs por equipo para minimizar navegación.
  const byEquipment = new Map<string, MeasurementPointSpec[]>()
  for (const mp of MEASUREMENT_POINTS) {
    const arr = byEquipment.get(mp.equipmentCode) ?? []
    arr.push(mp)
    byEquipment.set(mp.equipmentCode, arr)
  }

  for (const [equipmentCode, mps] of byEquipment) {
    const eqId = await findEquipmentIdByCode(page, equipmentCode)
    if (!eqId) {
      log(`  (aviso) no encontré id de equipo ${equipmentCode}, saltando MPs`)
      continue
    }
    await showSubtitle(page, `Puntos de medición — ${equipmentCode}`)
    await page.goto(`${config.baseUrl}/equipment/${eqId}`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')

    const predictiveTab = page.getByRole('tab', { name: 'Predictivo' }).first()
    await predictiveTab.waitFor({ state: 'visible', timeout: 8000 })
    await humanClick(predictiveTab)
    await humanPause('medium')

    for (const mp of mps) {
      await showSubtitle(page, `${equipmentCode} · ${mp.code} (${mp.alarmType})`)
      // El panel activo es el predictivo; acotamos el "Nuevo punto" a ese panel.
      const panel = page.locator('.q-tab-panel').first()
      const newBtn = panel
        .getByRole('button', { name: /Nuevo punto/i })
        .first()
      await newBtn.waitFor({ state: 'visible', timeout: 5000 })
      await humanClick(newBtn)
      await humanPause('medium')

      const dialog = page.locator('.q-dialog').first()
      await dialog.waitFor({ state: 'visible', timeout: 5000 })

      await fillLabeled(page, 'Código', mp.code, { scope: dialog, fast: true })
      await humanPause('short')
      await fillLabeled(page, 'Nombre', mp.name, { scope: dialog, fast: true })
      await humanPause('short')
      // Sin .catch: si no encuentra la técnica, queremos saberlo (era falla
      // silenciosa que cubría el catálogo vacío de PredictiveTechnique).
      await humanSelectOption(page, 'Técnica', mp.technique, { scope: dialog })
      await humanPause('short')
      await fillLabeled(page, 'Parámetro', mp.parameter, { scope: dialog, fast: true })
      await humanPause('short')
      await fillLabeled(page, 'Unidad', mp.unit, { scope: dialog, fast: true })
      await humanPause('short')
      // Tipo de alarma: las opciones muestran "Límite superior (UPPER)" etc.
      const alarmLabel =
        mp.alarmType === 'UPPER' ? 'Límite superior'
          : mp.alarmType === 'LOWER' ? 'Límite inferior'
            : 'Rango simétrico'
      await humanSelectOption(page, 'Tipo de alarma', alarmLabel, { scope: dialog }).catch(() => {})
      await humanPause('short')
      await fillLabeled(page, 'Frecuencia', String(mp.frequencyDays), {
        scope: dialog, direct: true,
      }).catch(() => {})
      await humanPause('short')

      // Umbrales
      if (mp.alarmType === 'RANGE') {
        if (mp.criticalLow != null) {
          await fillLabeled(page, 'Crítico inf.', String(mp.criticalLow), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.warningLow != null) {
          await fillLabeled(page, 'Advertencia inf.', String(mp.warningLow), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.warningHigh != null) {
          await fillLabeled(page, 'Advertencia sup.', String(mp.warningHigh), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.criticalHigh != null) {
          await fillLabeled(page, 'Crítico sup.', String(mp.criticalHigh), { scope: dialog, direct: true })
          await humanPause('short')
        }
      } else {
        if (mp.normalMin != null) {
          await fillLabeled(page, 'Normal mín.', String(mp.normalMin), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.normalMax != null) {
          await fillLabeled(page, 'Normal máx.', String(mp.normalMax), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.warningValue != null) {
          await fillLabeled(page, 'Advertencia', String(mp.warningValue), { scope: dialog, direct: true })
          await humanPause('short')
        }
        if (mp.criticalValue != null) {
          await fillLabeled(page, 'Crítico', String(mp.criticalValue), { scope: dialog, direct: true })
          await humanPause('short')
        }
      }
      await humanPause('medium')

      await clickButton(page, 'Guardar', { scope: dialog })
      await expectToastPositive(page)
      await waitDialogClosed(page)
    }
  }
  await subtitleBeat(page, `✓ ${MEASUREMENT_POINTS.length} puntos de medición definidos`, 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 3 — Alarmas SCADA (crea tag inline + alarma)
// ─────────────────────────────────────────────────────────────────────────────

async function flowScadaAlarms(page: Page): Promise<void> {
  await subtitleBeat(page, '3/5 · Alarmas SCADA sobre tags del historian', 3000)

  // Agrupamos alarmas por equipo.
  const byEquipment = new Map<string, ScadaAlarmSpec[]>()
  for (const al of SCADA_ALARMS) {
    const arr = byEquipment.get(al.equipmentCode) ?? []
    arr.push(al)
    byEquipment.set(al.equipmentCode, arr)
  }

  for (const [equipmentCode, alarms] of byEquipment) {
    const eqId = await findEquipmentIdByCode(page, equipmentCode)
    if (!eqId) {
      log(`  (aviso) no encontré id de equipo ${equipmentCode}, saltando alarmas`)
      continue
    }
    await showSubtitle(page, `Alarmas SCADA — ${equipmentCode}`)
    await page.goto(`${config.baseUrl}/equipment/${eqId}`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')

    const scadaTab = page.getByRole('tab', { name: 'SCADA' }).first()
    await scadaTab.waitFor({ state: 'visible', timeout: 8000 })
    await humanClick(scadaTab)
    await humanPause('medium')

    for (const alarm of alarms) {
      const tagSpec = SCADA_TAGS.find(
        t => t.equipmentCode === equipmentCode && t.tagName === alarm.tagName,
      )
      if (!tagSpec) {
        log(`  (aviso) tag spec no encontrado para ${equipmentCode}:${alarm.tagName}`)
        continue
      }
      await showSubtitle(page, `${equipmentCode} · ${alarm.alarmType} · ${tagSpec.tagName}`)
      const panel = page.locator('.q-tab-panel[name="scada"]').first()
      const scopePanel = (await panel.isVisible({ timeout: 1500 }).catch(() => false))
        ? panel
        : page.locator('.q-tab-panel').first()
      const newBtn = scopePanel
        .getByRole('button', { name: /Nueva alarma/i })
        .first()
      await newBtn.waitFor({ state: 'visible', timeout: 5000 })
      await humanClick(newBtn)
      await humanPause('medium')

      const alarmDialog = page.locator('.q-dialog:visible').first()
      await alarmDialog.waitFor({ state: 'visible', timeout: 5000 })

      // Paso A — "Nuevo tag" inline.
      const newTagBtn = alarmDialog.getByRole('button', { name: /Nuevo tag/i }).first()
      await humanClick(newTagBtn)
      await humanPause('medium')

      // El dialog "Nuevo tag" es un q-dialog separado; tomamos el ÚLTIMO visible
      // (Quasar apila los dialogs; el nuevo es el de más arriba en z-index).
      const tagDialog = page.locator('.q-dialog:visible').last()
      await tagDialog.waitFor({ state: 'visible', timeout: 5000 })

      // Sistema SCADA — label "Sistema SCADA *". Matchea por código.
      await humanSelectOption(page, 'Sistema SCADA', tagSpec.sourceCode.replace('_', ' '), {
        scope: tagDialog,
      }).catch(async () => {
        // Fallback: match por name del source (más permisivo)
        await humanSelectOption(page, 'Sistema SCADA', tagSpec.sourceCode, { scope: tagDialog }).catch(() => {})
      })
      await humanPause('short')
      await fillLabeled(page, 'Nombre del tag', tagSpec.tagName, { scope: tagDialog, fast: true })
      await humanPause('short')
      await fillLabeled(page, 'Descripción', tagSpec.description, { scope: tagDialog, fast: true }).catch(() => {})
      await humanPause('short')
      // Tipo de medida — las opciones son en inglés ('TEMPERATURE' etc.)
      await humanSelectOption(page, 'Tipo de medida', tagSpec.measurementType, { scope: tagDialog }).catch(() => {})
      await humanPause('short')
      // Unidad — label "Unidad". Buscamos por el símbolo en el label (p.ej. "°C").
      await humanSelectOption(page, 'Unidad', tagSpec.unitSymbol, { scope: tagDialog }).catch(() => {})
      await humanPause('short')

      await clickButton(page, 'Guardar', { scope: tagDialog })
      await expectToastPositive(page)
      await tagDialog.waitFor({ state: 'hidden', timeout: 5000 }).catch(() => {})

      // Paso B — seguir con el alarm form (el tag ya quedó seleccionado).
      await humanPause('medium')
      await fillLabeled(page, 'Descripción', alarm.description, { scope: alarmDialog, fast: true })
      await humanPause('short')
      await humanSelectOption(page, 'Tipo', alarm.alarmType, { scope: alarmDialog }).catch(() => {})
      await humanPause('short')
      await fillLabeled(page, 'Alarma', String(alarm.alarmValue), { scope: alarmDialog, direct: true })
      await humanPause('short')
      await fillLabeled(page, 'Disparo', String(alarm.tripValue), { scope: alarmDialog, direct: true })
      await humanPause('medium')

      await clickButton(page, 'Guardar', { scope: alarmDialog })
      await expectToastPositive(page)
      await waitDialogClosed(page)
    }
  }
  await subtitleBeat(page, `✓ ${SCADA_ALARMS.length} alarmas SCADA configuradas`, 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 4 — Catálogo de lubricantes
// ─────────────────────────────────────────────────────────────────────────────

async function flowLubricants(page: Page): Promise<void> {
  await subtitleBeat(page, '4/5 · Catálogo de lubricantes', 2500)
  await page.goto(`${config.baseUrl}/lubrication/lubricants`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  for (const [idx, lub] of LUBRICANTS.entries()) {
    await showSubtitle(page, `Lubricante ${idx + 1}/${LUBRICANTS.length} — ${lub.brand} ${lub.commercialName}`)
    await clickButton(page, 'Nuevo lubricante')
    await humanPause('medium')

    const dialog = page.locator('.q-dialog:visible').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    await fillLabeled(page, 'Marca', lub.brand, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Nombre', lub.commercialName, { scope: dialog, fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Especificación', lub.viscosityGrade, { scope: dialog, fast: true })
    await humanPause('short')
    // Tipo — viene del enum ('Aceite', 'Grasa', 'Pasta', 'Spray', 'Refrigerante').
    const tipoLabel = /grasa/i.test(lub.type) ? 'Grasa' : 'Aceite'
    await humanSelectOption(page, 'Tipo', tipoLabel, { scope: dialog }).catch(() => {})
    await humanPause('short')
    // Base — 'Mineral', 'Sintético', 'Semi-sintético'. Asumimos mineral para
    // todos por simplicidad del demo.
    await humanSelectOption(page, 'Base', 'Mineral', { scope: dialog }).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Grado de viscosidad', lub.viscosityGrade, { scope: dialog, fast: true }).catch(() => {})
    await humanPause('short')
    // 'Aplicación' es required en el backend (LubricantCatalog.application,
    // CharField sin blank=True). El form la expone pero sin asterisco — sin
    // este fill el POST devuelve 400 silente que el .catch viejo enmascaraba.
    await fillLabeled(page, 'Aplicación', lub.application, { scope: dialog, fast: true })
    await humanPause('short')

    await clickButton(page, 'Guardar', { scope: dialog })
    await expectToastPositive(page)
    await waitDialogClosed(page)
  }
  await subtitleBeat(page, `✓ ${LUBRICANTS.length} lubricantes en catálogo`, 2000)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 5 — Puntos de lubricación
// ─────────────────────────────────────────────────────────────────────────────

async function flowLubricationPoints(page: Page): Promise<void> {
  await subtitleBeat(page, 'Puntos de lubricación (dónde, cuánto, cada cuánto)', 2500)

  for (const [idx, pt] of LUBRICATION_POINTS.entries()) {
    await showSubtitle(page, `Punto ${idx + 1}/${LUBRICATION_POINTS.length} — ${pt.code}`)
    await page.goto(`${config.baseUrl}/lubrication/points/new`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')

    await fillLabeled(page, 'Código', pt.code, { fast: true })
    await humanPause('short')
    await fillLabeled(page, 'Nombre', pt.name, { fast: true })
    await humanPause('short')

    // Equipo — q-select con use-input, escribe código para filtrar.
    const eqSpec = findLubPointEquipment(pt)
    await humanSelectOption(page, 'Equipo', `${pt.equipmentCode} —`, {
      typeToSearch: pt.equipmentCode,
    }).catch(() => {
      log(`  (aviso) selector de equipo no resolvió para ${pt.code}`)
    })
    void eqSpec
    await humanPause('short')

    // Lubricante — label "Brand Nombre (spec)". Buscamos por el nombre comercial.
    const lub = LUBRICANTS.find(l => l.code === pt.lubricantCode)
    if (lub) {
      await humanSelectOption(page, 'Lubricante', lub.commercialName, {
        typeToSearch: lub.commercialName.slice(0, 10),
      }).catch(() => {})
      await humanPause('short')
    }

    // Método — el label es "Sistema centralizado", "Pistola manual", etc.
    const methodLabel =
      /centralizada/i.test(pt.method) ? 'Sistema centralizado'
        : /manual/i.test(pt.method) ? 'Pistola manual'
          : /neblina/i.test(pt.method) ? 'Spray'
            : 'Pistola manual'
    await humanSelectOption(page, 'Método', methodLabel).catch(() => {})
    await humanPause('short')

    // Cantidad / Unidad — parsed del capacity.
    const match = pt.capacity.match(/^\s*([\d.]+)\s*([a-zA-Z]+)\s*$/)
    const qty = match ? match[1]! : pt.capacity
    const unit = match ? match[2]! : 'g'
    await fillLabeled(page, 'Cantidad', qty, { direct: true, clearFirst: true })
    await humanPause('short')
    await fillLabeled(page, 'Unidad', unit, { fast: true, clearFirst: true }).catch(() => {})
    await humanPause('short')

    // Frecuencia (tipo) — asumimos semanal o mensual según frequencyDays.
    const freqLabel =
      pt.frequencyDays <= 1 ? 'Diario'
        : pt.frequencyDays <= 7 ? 'Semanal'
          : pt.frequencyDays <= 31 ? 'Mensual'
            : pt.frequencyDays <= 90 ? 'Trimestral'
              : pt.frequencyDays <= 183 ? 'Semestral'
                : 'Anual'
    await humanSelectOption(page, 'Tipo de frecuencia', freqLabel).catch(() => {})
    await humanPause('short')
    await fillLabeled(page, 'Días entre aplicaciones', String(pt.frequencyDays), { direct: true }).catch(() => {})
    await humanPause('medium')

    await clickButton(page, 'Guardar')
    await expectToastPositive(page)
    await humanPause('medium')
  }
  await subtitleBeat(page, `✓ ${LUBRICATION_POINTS.length} puntos de lubricación`, 2000)
}

function findLubPointEquipment(pt: LubricationPointSpec): EquipmentSpec | undefined {
  return EQUIPMENT.find(e => e.code === pt.equipmentCode)
}

// ─────────────────────────────────────────────────────────────────────────────
// FLOW 6 — Umbrales de análisis de aceite
// ─────────────────────────────────────────────────────────────────────────────

async function flowOilThresholds(page: Page): Promise<void> {
  await subtitleBeat(page, '5/5 · Umbrales de análisis de aceite', 2500)
  await page.goto(`${config.baseUrl}/lubrication/lubricants`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // Agrupamos umbrales por lubricantCode.
  const byLub = new Map<string, OilThresholdSpec[]>()
  for (const th of OIL_THRESHOLDS) {
    const arr = byLub.get(th.lubricantCode) ?? []
    arr.push(th)
    byLub.set(th.lubricantCode, arr)
  }

  for (const [lubCode, thresholds] of byLub) {
    const lub = LUBRICANTS.find(l => l.code === lubCode)
    if (!lub) continue
    await showSubtitle(page, `Umbrales de ${lub.brand} ${lub.commercialName}`)
    // Abrimos el diálogo de umbrales haciendo click en el icono "rule" de la
    // fila que contiene el nombre del lubricante.
    const row = page.locator('tr').filter({ hasText: lub.commercialName }).first()
    await row.waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})
    const ruleBtn = row.locator('button').filter({ has: page.locator('.q-icon:has-text("rule"), i:has-text("rule")') }).first()
    // Fallback por title (tooltip en Spanish "Umbrales de análisis").
    const ruleBtn2 = row.getByRole('button', { name: /umbrales/i }).first()
    const target = (await ruleBtn.isVisible({ timeout: 1500 }).catch(() => false)) ? ruleBtn : ruleBtn2
    await humanClick(target).catch(async () => {
      // Último fallback: click al primer q-btn round con icon="rule" en la fila.
      await row.locator('button').first().click().catch(() => {})
    })
    await humanPause('medium')

    const dialog = page.locator('.q-dialog:visible').first()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })

    for (const th of thresholds) {
      await showSubtitle(page, `${lub.commercialName} · ${th.parameter}`)
      // data.ts ya usa el code exacto (TAN, WATER, VISCOSITY_40...). Sin
      // typeToSearch ni mapeo fallback — eran fuente de duplicates por match
      // ambiguo entre VISCOSITY_40/_100. Sin .catch para fail-fast.
      await humanSelectOption(page, 'Parámetro', th.parameter, { scope: dialog })
      await humanPause('short')
      await fillLabeled(page, 'Unidad', th.unit, { scope: dialog, fast: true })
      await humanPause('short')
      if (th.criticalMin != null) await fillLabeled(page, 'Crítico mín', String(th.criticalMin), { scope: dialog, direct: true }).catch(() => {})
      if (th.warningMin != null) await fillLabeled(page, 'Advertencia mín', String(th.warningMin), { scope: dialog, direct: true }).catch(() => {})
      if (th.warningMax != null) await fillLabeled(page, 'Advertencia máx', String(th.warningMax), { scope: dialog, direct: true }).catch(() => {})
      if (th.criticalMax != null) await fillLabeled(page, 'Crítico máx', String(th.criticalMax), { scope: dialog, direct: true }).catch(() => {})
      await humanPause('medium')

      // El botón en modo "add new row" es "Agregar" (no "Guardar") según
      // lubricant catalog page. Probamos ambos.
      await clickButton(page, 'Agregar', { scope: dialog }).catch(async () => {
        await clickButton(page, 'Guardar', { scope: dialog }).catch(() => {})
      })
      await expectToastPositive(page)
      await humanPause('medium')
    }

    // Cerrar el diálogo de umbrales
    await clickButton(page, 'Cerrar', { scope: dialog }).catch(async () => {
      await page.keyboard.press('Escape').catch(() => {})
    })
    await waitDialogClosed(page)
  }
  await subtitleBeat(page, `✓ ${OIL_THRESHOLDS.length} umbrales de aceite`, 2000)
}

function mapParamToCode(param: string): string | null {
  const p = param.toLowerCase()
  if (p.includes('tan')) return 'TAN'
  if (p.includes('tbn')) return 'TBN'
  if (p.includes('agua') || p.includes('water')) return 'WATER'
  if (p.includes('viscosidad 40') || p.includes('viscosity 40')) return 'VISCOSITY_40'
  if (p.includes('viscosidad 100') || p.includes('viscosity 100')) return 'VISCOSITY_100'
  if (p.includes('iso') || p.includes('limpieza')) return 'ISO_CLEANLINESS'
  return null
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runV2Assets(): Promise<void> {
  ensureManualDirs()
  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
    channel: config.browserChannel,
  })
  const context: BrowserContext = await browser.newContext({
    viewport: VIEWPORT,
    locale: config.locale,
    deviceScaleFactor: 1,
    recordVideo: { dir: MANUAL_VIDEO_DIR, size: VIEWPORT },
  })
  const page = await context.newPage()

  try {
    log('══════════════════════════════════════════════════════')
    log('V2 · Activos — equipos, predictivo, SCADA, lubricación')
    log('══════════════════════════════════════════════════════')

    await login(page, SUPER_USER.username, PASSWORD)
    await showSubtitle(page, 'El superintendente carga activos del tenant')

    await safeFlow('Equipos (16)', page, () => flowEquipment(page))
    await safeFlow('Catálogo técnicas predictivas', page, () => flowPredictiveTechniques(page))
    await safeFlow('Puntos de medición predictiva', page, () => flowMeasurementPoints(page))
    await safeFlow('Alarmas SCADA + tags inline', page, () => flowScadaAlarms(page))
    await safeFlow('Catálogo de lubricantes', page, () => flowLubricants(page))
    await safeFlow('Puntos de lubricación', page, () => flowLubricationPoints(page))
    await safeFlow('Umbrales de análisis de aceite', page, () => flowOilThresholds(page))

    await subtitleBeat(
      page,
      '✓ V2 completo — activos cargados. Siguiente: planes + procedimiento.',
      4000,
    )
    log('✓ V2 terminado')
  } finally {
    await hideSubtitle(page).catch(() => {})
    await sleep(1500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runV2Assets().catch(err => {
    console.error('V2 run failed:', err)
    process.exit(1)
  })
}
