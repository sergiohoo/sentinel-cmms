import type { Page } from 'playwright'

import { config } from '../config'
import { tenantWizard } from '../data/andina-data'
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
import { login, snap } from '../helpers/session'

/**
 * Fase 1: login como platform admin → wizard de nuevo cliente →
 * crea empresa + división + áreas + superintendente en un solo flujo.
 *
 * Usa la UI `/admin/tenants/new` (TenantWizardPage.vue).
 */
export async function runWizardTenant(page: Page): Promise<void> {
  log('══════════════════════════════════════════════════════')
  log('FASE 1 — Wizard de tenant MAD')
  log('══════════════════════════════════════════════════════')

  // ── Login admin
  await login(page, config.admin.username, config.admin.password)
  await snap(page, '01_admin_landing')

  // ── Pre-flight: ¿ya existe el tenant MAD?
  // Si alguien ya corrió el wizard antes (o quedó a medias), el backend
  // rechaza el POST porque el username del superintendente ya existe.
  // Detectamos el estado y saltamos el wizard — el resto de las fases
  // seguirán funcionando contra el tenant pre-existente.
  if (await tenantAlreadyExists(page, tenantWizard.company.code)) {
    log(`ℹ Tenant "${tenantWizard.company.code}" ya existe — saltando wizard`)
    return
  }

  // ── Click en "Nuevo cliente" desde el sidebar admin (o vía URL directa)
  // Intentamos primero el click visible en el sidebar; si no lo encontramos
  // caemos al URL directo.
  log('Abriendo wizard de nuevo cliente')
  try {
    const sidebarBtn = page
      .getByRole('link', { name: /Nuevo cliente/i })
      .or(page.getByRole('button', { name: /Nuevo cliente/i }))
      .first()
    await sidebarBtn.waitFor({ state: 'visible', timeout: 3000 })
    await humanClick(sidebarBtn)
  } catch {
    await page.goto(`${config.baseUrl}/admin/tenants/new`, { waitUntil: 'domcontentloaded' })
  }
  await page.waitForURL(/\/admin\/tenants\/new/, { timeout: 10000 })
  await humanPause('long')
  await snap(page, '02_wizard_step1_empresa')

  // ─────────────────────────────────────────────────────────
  // PASO 1 — Empresa
  // ─────────────────────────────────────────────────────────
  log('Paso 1: Empresa')
  const c = tenantWizard.company
  await fillLabeled(page, 'Código', c.code)
  await humanPause('short')
  await fillLabeled(page, 'Nombre', c.name)
  await humanPause('short')

  // Industria y Perfil ya vienen pre-seleccionados (MINING / MINING_CRUSHING)
  // pero simulamos al usuario "confirmando" el valor abriendo el dropdown
  // y volviendo a elegir la misma opción — luce natural en el video.
  await humanSelectOption(page, 'Industria', 'Minería')
  await humanPause('short')
  await humanSelectOption(page, 'Perfil', c.profile)
  await humanPause('medium')

  await clickButton(page, 'Siguiente')
  await humanPause('long')
  await snap(page, '03_wizard_step2_division')

  // ─────────────────────────────────────────────────────────
  // PASO 2 — División
  // ─────────────────────────────────────────────────────────
  log('Paso 2: División')
  const d = tenantWizard.division
  // El primer "Código *" y "Nombre *" de este paso son los de división.
  // Como los inputs de empresa ya no están en el DOM del step activo,
  // getByLabel apunta al formulario visible (step 2).
  await fillLabeled(page, 'Código', d.code)
  await humanPause('short')
  await fillLabeled(page, 'Nombre', d.name)
  await humanPause('medium')

  await clickButton(page, 'Siguiente')
  await humanPause('long')
  await snap(page, '04_wizard_step3_areas')

  // ─────────────────────────────────────────────────────────
  // PASO 3 — Áreas (usa "Plantilla Chancado" + agrega HAR)
  // ─────────────────────────────────────────────────────────
  log('Paso 3: Áreas — aplicando plantilla Chancado')
  await clickButton(page, 'Plantilla Chancado')
  await humanPause('medium')

  for (const area of tenantWizard.extraAreas) {
    log(`  → Agregando área extra ${area.code} – ${area.name}`)
    await clickButton(page, 'Agregar')
    await humanPause('short')
    // La nueva fila aparece al final con inputs Código / Nombre vacíos.
    // Usamos los ÚLTIMOS inputs con esos labels.
    const codeInput = page.getByLabel('Código', { exact: false }).last()
    const nameInput = page.getByLabel('Nombre', { exact: false }).last()
    await humanType(codeInput, area.code)
    await humanPause('short')
    await humanType(nameInput, area.name)
    await humanPause('medium')
  }

  await clickButton(page, 'Siguiente')
  await humanPause('long')
  await snap(page, '05_wizard_step4_admin')

  // ─────────────────────────────────────────────────────────
  // PASO 4 — Administrador / Superintendente
  // ─────────────────────────────────────────────────────────
  log('Paso 4: Administrador (superintendente)')
  const a = tenantWizard.admin
  await fillLabeled(page, 'Usuario', a.username)
  await humanPause('short')
  await fillLabeled(page, 'Email', a.email)
  await humanPause('short')
  await fillLabeled(page, 'Nombre', a.firstName)
  await humanPause('short')
  await fillLabeled(page, 'Apellido', a.lastName)
  await humanPause('short')
  await fillLabeled(page, 'Contraseña temporal', a.password)
  await humanPause('medium')

  await clickButton(page, 'Siguiente')
  await humanPause('long')
  await snap(page, '06_wizard_step5_review')

  // ─────────────────────────────────────────────────────────
  // PASO 5 — Revisión → submit
  // ─────────────────────────────────────────────────────────
  log('Paso 5: Revisión — "Crear empresa"')
  // Scroll natural por el resumen (como si el usuario leyera)
  await sleep(1200)
  await page.mouse.wheel(0, 300)
  await sleep(800)
  await page.mouse.wheel(0, 300)
  await humanPause('medium')

  await clickButton(page, 'Crear empresa')
  await waitForToast(page, 'positive')
  await humanPause('long')
  await snap(page, '07_wizard_created')

  log('✓ Tenant MAD creado correctamente')
}

/**
 * Consulta `/api/v1/admin/companies/` usando el JWT que quedó en localStorage
 * tras el login admin, y devuelve `true` si existe una empresa con el código
 * dado (p.ej. "MAD"). Si la consulta falla por cualquier motivo (red, 401,
 * endpoint distinto), devuelve `false` para que el wizard corra normalmente
 * y el error salga por la vía habitual.
 */
async function tenantAlreadyExists(page: Page, companyCode: string): Promise<boolean> {
  try {
    const token = await page.evaluate(() => localStorage.getItem('access_token'))
    if (!token) return false

    const resp = await page.request.get(`${config.baseUrl}/api/v1/admin/companies/`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (!resp.ok()) return false

    const payload = (await resp.json()) as unknown
    // DRF puede devolver `{results: [...]}` paginado o `[...]` plano.
    const list: Array<{ code?: string }> = Array.isArray(payload)
      ? (payload as Array<{ code?: string }>)
      : Array.isArray((payload as { results?: unknown }).results)
        ? ((payload as { results: Array<{ code?: string }> }).results)
        : []
    return list.some(c => c.code === companyCode)
  } catch {
    return false
  }
}

// Permite ejecutar este script directo: `tsx scripts/01-wizard-tenant.ts`
if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, '/')}`) {
  import('../helpers/runner').then(m => m.runStandalone(runWizardTenant, 'wizard'))
}
