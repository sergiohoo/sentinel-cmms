/**
 * Preflight: verifica que la instancia tiene el seed `seed_chancado_demo --reset`
 * aplicado antes de empezar a capturar. Si algo no cuadra, aborta con un
 * mensaje accionable.
 *
 * Comprobaciones:
 *   1. Backend responde en /api/v1/auth/login/ (≠ network error).
 *   2. carlos.munoz / DemoLocal2026! → 200 con access token.
 *   3. juan.perez / DemoLocal2026! → 200.
 *   4. ana.riquelme / DemoLocal2026! → 200.
 *   5. Existe ≥1 OT correctiva CLOSED con failure_code (datos para Pareto).
 *
 * Si cualquiera falla → exit(1) con instrucciones de cómo corregir.
 */
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import { log } from '../../helpers/human'

type LoginResponse = { access?: string; refresh?: string; detail?: string }

const SEED_USERS: Array<[string, string]> = [
  ['carlos.munoz', (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!')],
  ['juan.perez', (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!')],
  ['ana.riquelme', (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!')],
]

function apiUrl(path: string): string {
  // baseUrl viene del frontend (vite/quasar). El backend Django suele estar en
  // el mismo origen detrás de un proxy reverse. Si no, exportar API_BASE_URL.
  const base = process.env.API_BASE_URL || config.baseUrl
  return `${base.replace(/\/$/, '')}${path}`
}

async function login(username: string, password: string): Promise<string> {
  const res = await fetch(apiUrl('/api/v1/auth/login/'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    const txt = await res.text().catch(() => '<no body>')
    throw new Error(`login(${username}): ${res.status} ${txt.slice(0, 200)}`)
  }
  const data = (await res.json()) as LoginResponse
  if (!data.access) throw new Error(`login(${username}): no access token in response`)
  return data.access
}

async function probeClosedCorrectiveWithFailureCode(token: string): Promise<number> {
  // Filtramos las que tienen failure_code != null implícitamente vía status=CLOSED
  // + maintenance_type=CM_PLANNED (Etapa A garantiza que no se cierran sin code).
  const url = apiUrl('/api/v1/work-orders/?status=CLOSED&maintenance_type=CM_PLANNED&page_size=1')
  const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
  if (!res.ok) {
    const txt = await res.text().catch(() => '')
    throw new Error(`work-orders probe: ${res.status} ${txt.slice(0, 200)}`)
  }
  const data = (await res.json()) as { count?: number; results?: unknown[] }
  return data.count ?? data.results?.length ?? 0
}

function fatal(reason: string): never {
  console.error('')
  console.error('═'.repeat(72))
  console.error('[PREFLIGHT FATAL]', reason)
  console.error('═'.repeat(72))
  console.error('')
  console.error('Cómo corregir:')
  console.error('  1. En otra terminal, en la raíz del repo:')
  console.error('       python manage.py migrate')
  console.error('       python manage.py seed_chancado_demo --reset')
  console.error('  2. Verifica que el backend Django esté corriendo en')
  console.error(`     ${process.env.API_BASE_URL || config.baseUrl}`)
  console.error('     (export API_BASE_URL=http://localhost:8000 si está separado)')
  console.error('  3. Vuelve a correr el script.')
  console.error('')
  process.exit(1)
}

export async function preflight(): Promise<void> {
  log('═══ Preflight: verificando seed y endpoints ═══')

  let carlosToken = ''
  for (const [username, password] of SEED_USERS) {
    try {
      const token = await login(username, password)
      log(`  ✓ login OK: ${username}`)
      if (username === 'carlos.munoz') carlosToken = token
    } catch (err) {
      fatal(`No se pudo loguear con ${username}: ${(err as Error).message}`)
    }
  }

  try {
    const count = await probeClosedCorrectiveWithFailureCode(carlosToken)
    if (count === 0) {
      fatal(
        'No hay OTs correctivas cerradas con failure_code en el seed.\n' +
          'El reporte Pareto saldrá vacío y el script no podrá capturar S-12 a S-16.\n' +
          'El seed extendido (Etapa D upgrade) debería garantizar al menos 10.',
      )
    }
    log(`  ✓ Pareto data OK: ${count} OT correctivas cerradas detectadas`)
  } catch (err) {
    fatal(`Probe Pareto: ${(err as Error).message}`)
  }

  log('═══ Preflight OK ═══\n')
}

// Permite correr aislado: `tsx scripts/manual/preflight.ts`
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  preflight().catch(err => {
    console.error('preflight error:', err)
    process.exit(1)
  })
}
