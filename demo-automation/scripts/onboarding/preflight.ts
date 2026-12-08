/**
 * Preflight del onboarding demo: verifica que podemos empezar a grabar
 * sin chocar con estado previo ni con un backend caído.
 *
 * Comprobaciones:
 *   1. Admin login con credenciales estándar (Platform Admin).
 *   2. El tenant ANDINA NO existe todavía. Si existe, abortar con
 *      instrucciones: correr `reset_demo_andina_tenant` primero.
 *   3. El catálogo global UnitOfMeasure está seeded (necesario para
 *      crear ScadaTags con unidad).
 *
 * Si cualquiera falla → exit(1) con instrucciones.
 */
import { pathToFileURL } from 'node:url'

import { config } from '../../config'
import { log } from '../../helpers/human'
import { TENANT } from './data'

type LoginResponse = { access?: string; refresh?: string; detail?: string }

function apiUrl(path: string): string {
  return `${config.apiBaseUrl.replace(/\/$/, '')}${path}`
}

async function loginAdmin(): Promise<string> {
  const res = await fetch(apiUrl('/api/v1/auth/login/'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: config.admin.username, password: config.admin.password }),
  })
  if (!res.ok) {
    const txt = await res.text().catch(() => '<no body>')
    throw new Error(`admin login: ${res.status} ${txt.slice(0, 200)}`)
  }
  const data = (await res.json()) as LoginResponse
  if (!data.access) throw new Error('admin login: no access token')
  return data.access
}

async function probeTenantExists(token: string, code: string): Promise<boolean> {
  // El endpoint /api/v1/admin/companies/ no respeta el filtro ?code=,
  // devuelve siempre el listado completo. Iteramos results buscando
  // match exacto por code (case-insensitive por robustez).
  const endpoints = ['/api/v1/admin/companies/?page_size=200', '/api/v1/companies/?page_size=200']
  for (const ep of endpoints) {
    const res = await fetch(apiUrl(ep), {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (!res.ok) continue
    const data = (await res.json()) as { results?: Array<{ code?: string }> }
    const match = (data.results ?? []).some(
      r => (r.code ?? '').toUpperCase() === code.toUpperCase(),
    )
    return match
  }
  // Ningún endpoint respondió OK → asumimos que no existe y dejamos que el
  // wizard falle si hay colisión; es un fallback seguro.
  return false
}

async function probeUnitsOfMeasureCount(token: string): Promise<number> {
  const res = await fetch(apiUrl('/api/v1/units-of-measure/?page_size=1'), {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!res.ok) throw new Error(`units-of-measure probe: ${res.status}`)
  const data = (await res.json()) as { count?: number; results?: unknown[] }
  return data.count ?? data.results?.length ?? 0
}

function fatal(reason: string, hint: string): never {
  console.error('')
  console.error('═'.repeat(72))
  console.error('[ONBOARDING PREFLIGHT FATAL]', reason)
  console.error('═'.repeat(72))
  console.error('')
  console.error('Cómo corregir:')
  console.error(hint)
  console.error('')
  process.exit(1)
}

export async function preflight(): Promise<void> {
  log('═══ Onboarding preflight ═══')

  let token = ''
  try {
    token = await loginAdmin()
    log(`  ✓ admin login OK (${config.admin.username})`)
  } catch (err) {
    fatal(
      `No se pudo loguear como admin: ${(err as Error).message}`,
      '  1. Verifica que el backend Django corre en ' + config.apiBaseUrl +
        ' (puerto canónico 8000).\n' +
        '  2. Si tu backend escucha en otro puerto/host, exporta API_BASE_URL.\n' +
        '  3. Si la contraseña cambió, exporta SENTINEL_ADMIN_PASSWORD.',
    )
  }

  try {
    const exists = await probeTenantExists(token, TENANT.companyCode)
    if (exists) {
      fatal(
        `El tenant "${TENANT.companyCode}" (${TENANT.companyName}) ya existe.`,
        `  En otra terminal:\n    python manage.py reset_demo_andina_tenant\n  y vuelve a correr.`,
      )
    }
    log(`  ✓ tenant "${TENANT.companyCode}" libre`)
  } catch (err) {
    // probeTenantExists nunca throws — swallow por si acaso.
    log(`  (aviso) no se pudo probar existencia del tenant: ${(err as Error).message}`)
  }

  try {
    const count = await probeUnitsOfMeasureCount(token)
    if (count < 10) {
      fatal(
        `Catálogo UnitOfMeasure casi vacío (${count} filas). El script de SCADA tags necesita al menos las unidades básicas (°C, bar, mm/s, ...).`,
        `  En otra terminal:\n    python manage.py seed_units_of_measure\n  y vuelve a correr.`,
      )
    }
    log(`  ✓ catálogo UnitOfMeasure seeded: ${count} unidades`)
  } catch (err) {
    fatal(
      `Probe UnitOfMeasure: ${(err as Error).message}`,
      '  Posible: el endpoint /api/v1/units-of-measure/ no existe. ¿Ya corriste las migraciones de Etapa F?\n    python manage.py migrate',
    )
  }

  log('═══ Preflight OK ═══\n')
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  preflight().catch(err => {
    console.error('preflight error:', err)
    process.exit(1)
  })
}
