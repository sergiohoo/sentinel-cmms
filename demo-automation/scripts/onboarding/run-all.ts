/**
 * run-all — orquesta el onboarding completo de ANDINA, de cero a jornada.
 *
 * Flujo:
 *   0. preflight() — verifica backend + admin + catálogos.
 *   1. V1 — Setup organizacional (wizard + SCADA sources + equipo + turnos + cuadrillas)
 *   2. V2 — Activos (equipos + MPs + alarmas SCADA + lubricación)
 *   3. V3 — Planes + Procedimiento
 *   4. V4 — Órdenes de trabajo
 *   5. V5 — Jornada del técnico
 *
 * Cada V* corre en su propio BrowserContext (tuple browser+video) para que:
 *   - Un fallo en V2 no bloquee V3+.
 *   - Cada fase quede en un video independiente fácil de editar.
 *
 * Pre-condición: el tenant ANDINA NO existe (el preflight aborta si existe).
 * Entre runs completos usar `python manage.py reset_demo_andina_tenant`.
 */
import { pathToFileURL } from 'node:url'

import { log } from '../../helpers/human'
import { preflight } from './preflight'
import { runV1Setup } from './v1-setup'
import { runV2Assets } from './v2-assets'
import { runV3Plans } from './v3-plans'
import { runV4WorkOrders } from './v4-work-orders'
import { runV5TechDaily } from './v5-tech-daily'

type Phase = {
  name: string
  fn: () => Promise<void>
}

const PHASES: Phase[] = [
  { name: 'V1 · Setup organizacional', fn: runV1Setup },
  { name: 'V2 · Activos', fn: runV2Assets },
  { name: 'V3 · Planes + procedimiento', fn: runV3Plans },
  { name: 'V4 · Órdenes de trabajo', fn: runV4WorkOrders },
  { name: 'V5 · Jornada del técnico', fn: runV5TechDaily },
]

export async function runAll(): Promise<void> {
  const startedAll = Date.now()
  log('════════════════════════════════════════════════════════════════')
  log('Onboarding completo — Minera Demo Andina S.A.')
  log('════════════════════════════════════════════════════════════════')

  await preflight()

  const results: Array<{ name: string; status: 'ok' | 'error'; message?: string; seconds: number }> = []

  for (const phase of PHASES) {
    const started = Date.now()
    log('')
    log(`▶▶ ${phase.name}`)
    try {
      await phase.fn()
      results.push({
        name: phase.name,
        status: 'ok',
        seconds: (Date.now() - started) / 1000,
      })
    } catch (err) {
      const message = (err as Error).message ?? String(err)
      log(`  ✗✗ ${phase.name} falló: ${message}`)
      results.push({
        name: phase.name,
        status: 'error',
        message,
        seconds: (Date.now() - started) / 1000,
      })
      // Seguimos igual: la narrativa de la demo requiere el video completo
      // aunque una fase tenga errores parciales.
    }
  }

  log('')
  log('════════════════════════════════════════════════════════════════')
  log('Resumen')
  log('════════════════════════════════════════════════════════════════')
  for (const r of results) {
    const icon = r.status === 'ok' ? '✓' : '✗'
    const dt = r.seconds.toFixed(1)
    log(`  ${icon} ${r.name} (${dt}s)${r.message ? ' — ' + r.message : ''}`)
  }
  const totalMin = ((Date.now() - startedAll) / 60000).toFixed(1)
  log(`Total: ${totalMin} min`)
  log('Videos guardados en docs/manual-video/')

  const failed = results.filter(r => r.status === 'error').length
  if (failed > 0) {
    log(`✗ ${failed} fase(s) con error — revisa screenshots de error_onboarding_*.png`)
    process.exit(1)
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runAll().catch(err => {
    console.error('run-all fatal:', err)
    process.exit(1)
  })
}
