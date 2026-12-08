/**
 * Probe reusable de forms — cross-check de qué pide el backend vs qué llena el script.
 *
 * Para cada ProbeSpec:
 *   1. Navega a la URL UI.
 *   2. Si tiene `openDialogButton`, click para abrir el form modal.
 *   3. Dump labels visibles del form + opciones de selects.
 *   4. OPTIONS al endpoint API (DRF SimpleMetadata) → fields + required.
 *   5. Cross-check: required del backend ∖ scriptFills = "lo que falta".
 *
 * Uso:
 *   SENTINEL_URL=http://localhost:5173 API_BASE_URL=http://127.0.0.1:8000 \
 *     npx tsx scripts/onboarding/_probe-forms.ts
 *
 * Tiempo de corrida: ~30s/probe × N probes. Mucho más barato que iterar V2 entero.
 */
import { chromium, type Page } from 'playwright'

import { config } from '../../config'
import { clickButton, humanPause, log } from '../../helpers/human'
import { login } from '../../helpers/session'

interface ProbeSpec {
  name: string
  navUrl: string
  openDialogButton?: string   // texto del botón para abrir dialog si el form es modal
  apiEndpoint: string         // ruta relativa, ej '/api/v1/lubrication/points/'
  scriptBackendFields: string[]  // backend field names que el script V2 envía (declarado por inspección manual)
}

const PROBES: ProbeSpec[] = [
  {
    name: 'LubricationPoint',
    navUrl: '/lubrication/points/new',
    apiEndpoint: '/api/v1/lubrication/points/',
    // del flowLubricationPoints en v2-assets.ts (inspección manual)
    scriptBackendFields: ['code', 'name', 'equipment', 'lubricant', 'method', 'quantity_unit', 'frequency_type'],
  },
  {
    name: 'OilAnalysisThreshold',
    navUrl: '/lubrication/lubricants',
    openDialogButton: 'Nuevo umbral',
    apiEndpoint: '/api/v1/lubrication/oil-thresholds/',
    scriptBackendFields: ['lubricant', 'parameter', 'unit', 'normal_max'],  // estimado desde data.ts OilThresholdSpec
  },
  {
    name: 'MeasurementPoint',
    navUrl: '/equipment',  // dialog se abre desde tab Predictivo de un equipo — no probable acá
    openDialogButton: undefined,
    apiEndpoint: '/api/v1/predictive/points/',
    scriptBackendFields: ['equipment', 'code', 'name', 'technique', 'parameter', 'unit', 'alarm_type', 'measurement_frequency_days'],
  },
  {
    name: 'PredictiveTechnique',
    navUrl: '/settings/predictive-techniques',
    openDialogButton: 'Nueva técnica',
    apiEndpoint: '/api/v1/predictive/techniques/',
    scriptBackendFields: [],  // V2 NO crea técnicas, asume que el catálogo existe
  },
]

async function probeForm(page: Page, token: string, spec: ProbeSpec): Promise<void> {
  console.log(`\n========== ${spec.name} ==========`)
  console.log(`  navUrl: ${spec.navUrl}`)
  console.log(`  api:    ${spec.apiEndpoint}`)

  // 1) OPTIONS — esto es independiente del DOM y autoritativo
  let backendRequired: string[] = []
  let backendOptional: string[] = []
  try {
    const resp = await page.request.fetch(`${config.apiBaseUrl}${spec.apiEndpoint}`, {
      method: 'OPTIONS',
      headers: { Authorization: `Bearer ${token}` },
    })
    if (!resp.ok()) {
      console.log(`  ✗ OPTIONS ${resp.status()}`)
    } else {
      const data = (await resp.json()) as { actions?: { POST?: Record<string, { required?: boolean; read_only?: boolean; label?: string; type?: string }> } }
      const post = data.actions?.POST ?? {}
      for (const [name, meta] of Object.entries(post)) {
        if (meta.read_only) continue
        if (meta.required) backendRequired.push(name)
        else backendOptional.push(name)
      }
      console.log(`  backend POST required: [${backendRequired.join(', ')}]`)
      console.log(`  backend POST optional: [${backendOptional.join(', ')}]`)
    }
  } catch (e) {
    console.log(`  ✗ OPTIONS error: ${(e as Error).message}`)
  }

  // 2) Cross-check
  const missing = backendRequired.filter(f => !spec.scriptBackendFields.includes(f))
  const extra = spec.scriptBackendFields.filter(f => !backendRequired.includes(f) && !backendOptional.includes(f))
  if (missing.length > 0) console.log(`  ✗ MISSING in script: [${missing.join(', ')}]`)
  else console.log(`  ✓ script cubre todos los required`)
  if (extra.length > 0) console.log(`  ⚠ script envía fields que el backend no reconoce: [${extra.join(', ')}]`)

  // 3) Dump del DOM
  try {
    await page.goto(`${config.baseUrl}${spec.navUrl}`, { waitUntil: 'domcontentloaded' })
    await humanPause('long')
    if (spec.openDialogButton) {
      // El botón puede no existir si el catálogo está vacío y la página redirige
      const btnCount = await page.getByRole('button', { name: new RegExp(spec.openDialogButton, 'i') }).count()
      if (btnCount === 0) {
        console.log(`  ⚠ DOM: botón "${spec.openDialogButton}" NO encontrado en ${spec.navUrl}`)
        return
      }
      await clickButton(page, spec.openDialogButton)
      await humanPause('medium')
    }
    const scope = spec.openDialogButton ? page.locator('.q-dialog:visible').first() : page.locator('main, .q-page-container').first()
    if (spec.openDialogButton) {
      await scope.waitFor({ state: 'visible', timeout: 4000 }).catch(() => {})
    }
    const labels = await scope.locator('.q-field__label').evaluateAll(els =>
      Array.from(new Set(els.map(el => el.textContent?.trim() ?? ''))).filter(Boolean),
    )
    console.log(`  DOM labels visibles: [${labels.join(' | ')}]`)
  } catch (e) {
    console.log(`  ✗ DOM probe error: ${(e as Error).message}`)
  }
}

async function main() {
  const browser = await chromium.launch({ headless: false, channel: process.env.BROWSER_CHANNEL ?? 'msedge' })
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()

  await login(page, 'carlos.andina', (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'))
  const token = await page.evaluate(() => localStorage.getItem('access_token'))
  if (!token) throw new Error('no JWT after login')

  for (const spec of PROBES) {
    await probeForm(page, token, spec)
  }

  console.log('\n=== probe done ===')
  await page.waitForTimeout(1000)
  await browser.close()
}

main().catch(e => {
  log(`probe crashed: ${(e as Error).message}`)
  console.error(e)
  process.exit(1)
})
