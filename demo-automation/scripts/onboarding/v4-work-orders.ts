/**
 * V4 — Órdenes de trabajo iniciales.
 *
 * Narrativa:
 *   1. Login como Planner (Patricio Vidal).
 *   2. Crea 5 OTs vía el wizard stepper:
 *      - 2 "institucionales" (rutinas preventivas visibles en dashboard
 *        del superintendente).
 *      - 3 "de V5" (asignadas al técnico Diego para la jornada simulada).
 *
 * Cada OT usa el stepper de 4 pasos: Datos básicos → Programación →
 * Procedimiento → Revisión → Crear OT.
 *
 * Viewport 1440x900. Video: ~10-12 min.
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
  waitForToast,
} from '../../helpers/human'
import { ensureManualDirs, MANUAL_VIDEO_DIR } from '../../helpers/manual'
import { login } from '../../helpers/session'
import { hideSubtitle, showSubtitle, subtitleBeat } from '../../helpers/subtitles'
import { PASSWORD, TEAM, WORK_ORDERS, type WorkOrderSpec } from './data'

const VIEWPORT = { width: 1440, height: 900 }
const PLANNER = TEAM.find(u => u.role === 'PLANNER')!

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
        path: `${config.screenshotsDir}/error_onboarding_v4_${name.replace(/\s+/g, '_')}.png`,
        fullPage: true,
      })
      .catch(() => {})
  }
}

function formatDateTimeLocal(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

async function flowWorkOrder(page: Page, wo: WorkOrderSpec, idx: number, total: number): Promise<void> {
  await showSubtitle(page, `OT ${idx + 1}/${total} — ${wo.title}`)
  await page.goto(`${config.baseUrl}/work-orders/new`, { waitUntil: 'domcontentloaded' })
  await humanPause('long')

  // ─── Paso 1: Datos básicos ──────────────────────────────────────────────
  await humanSelectOption(page, 'Equipo', wo.equipmentCode, {
    typeToSearch: wo.equipmentCode,
  }).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'Título', wo.title, { fast: true })
  await humanPause('short')
  await fillLabeled(page, 'Descripción', wo.description, { fast: true })
  await humanPause('short')
  // Tipo de mantenimiento
  const typeLabel =
    wo.maintenanceType === 'PM_TIME' ? 'Preventivo - Tiempo'
      : wo.maintenanceType === 'CM_PLANNED' ? 'Correctivo - Planificado'
        : wo.maintenanceType === 'CM_EMERGENCY' ? 'Correctivo - Emergencia'
          : 'Predictivo'
  await humanSelectOption(page, 'Tipo de mantenimiento', typeLabel).catch(() => {})
  await humanPause('short')
  // Prioridad
  const prioLabel =
    wo.priority === 'CRITICAL' ? 'Crítica'
      : wo.priority === 'HIGH' ? 'Alta'
        : wo.priority === 'LOW' ? 'Baja'
          : 'Media'
  await humanSelectOption(page, 'Prioridad', prioLabel).catch(() => {})
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('medium')

  // ─── Paso 2: Programación ───────────────────────────────────────────────
  // Ventanas de tiempo: inicio = hoy 08:00, ideal = mañana 08:00, fin = +3 días.
  // Para las OTs V5 (tech) la ventana se calcula para que el "ideal" sea
  // hoy 08:00 (ya vencen, el técnico las abre).
  const now = new Date()
  const startBase = wo.forTechDemo ? new Date(now.getTime() - 24 * 3600_000) : new Date(now)
  startBase.setHours(8, 0, 0, 0)
  const ideal = new Date(startBase.getTime() + 24 * 3600_000)
  const end = new Date(startBase.getTime() + 3 * 24 * 3600_000)

  await fillLabeled(page, 'Inicio ventana', formatDateTimeLocal(startBase), {
    direct: true,
  }).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'Fecha ideal', formatDateTimeLocal(ideal), { direct: true }).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'Fin ventana', formatDateTimeLocal(end), { direct: true }).catch(() => {})
  await humanPause('short')
  await fillLabeled(page, 'Horas estimadas', String(wo.estimatedHours), { direct: true }).catch(() => {})
  await humanPause('short')

  // Asignado a — buscar por username o nombre del técnico.
  const tech = TEAM.find(u => u.username === wo.assignedUsername)
  if (tech) {
    await humanSelectOption(page, 'Asignado a', `${tech.firstName} ${tech.lastName}`, {
      typeToSearch: tech.firstName.slice(0, 4),
    }).catch(() => {})
    await humanPause('short')
  }

  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('medium')

  // ─── Paso 3: Procedimiento ──────────────────────────────────────────────
  if (wo.planCode) {
    await humanSelectOption(page, 'Plan de mantenimiento', wo.planCode, {
      typeToSearch: wo.planCode.slice(0, 6),
    }).catch(() => {})
    await humanPause('short')
  }
  if (wo.procedureName) {
    await humanSelectOption(page, 'Procedimiento', wo.procedureName, {
      typeToSearch: wo.procedureName.slice(0, 10),
    }).catch(() => {})
    await humanPause('short')
  }
  await humanPause('medium')
  await clickButton(page, 'Siguiente')
  await humanPause('medium')

  // ─── Paso 4: Revisión + Crear OT ────────────────────────────────────────
  // El botón puede llamarse "Crear OT" o "Guardar cambios" según el modo.
  // Usamos clickButton con force para esquivar el FAB del Asistente IA que
  // tapa el área inferior derecha. Fail-fast en el toast: si el backend
  // devuelve 400 (validación), abortamos el flow con el mensaje exacto en
  // vez de silenciar.
  const btnName = await page
    .getByRole('button', { name: /Crear OT/i })
    .count()
    .then(n => (n > 0 ? 'Crear OT' : 'Guardar cambios'))
  await clickButton(page, btnName, { force: true })
  await expectToastPositive(page)
  // Al crearse la OT, el form redirige al detail con id. Esperamos la URL.
  await page
    .waitForURL(url => /\/work-orders\/[^/]+$/.test(url.pathname), { timeout: 12000 })
    .catch(() => {})
  await humanPause('medium')

  // Auto-transición PLANNED → SCHEDULED via endpoint /assign/. El form de
  // creación setea assigned_to pero NO dispara la transición (eso vive en
  // el viewset action 'assign'). Sin esto las OTs quedan en PLANNED y V5
  // no muestra el botón "Iniciar" (sólo aparece con status=SCHEDULED).
  // Patricio es PLANNER → tiene permission para invocar assign.
  const m = page.url().match(/\/work-orders\/([0-9a-f-]{36})$/i)
  const assignee = TEAM.find(u => u.username === wo.assignedUsername)
  if (m && assignee) {
    const token = await page.evaluate(() => localStorage.getItem('access_token'))
    if (token) {
      const userResp = await page.request.get(
        `${config.apiBaseUrl}/api/v1/auth/users/?search=${encodeURIComponent(assignee.username)}&page_size=20`,
        { headers: { Authorization: `Bearer ${token}` } },
      )
      if (userResp.ok()) {
        const data = (await userResp.json()) as { results?: Array<{ id?: string; username?: string }> }
        const user = (data.results ?? []).find(u => u.username === assignee.username)
        if (user?.id) {
          await page.request.post(
            `${config.apiBaseUrl}/api/v1/work-orders/${m[1]}/assign/`,
            {
              headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
              data: { assigned_to: user.id },
            },
          )
        }
      }
    }
  }
  await humanPause('short')
}

async function flowAllWorkOrders(page: Page): Promise<void> {
  await subtitleBeat(page, 'Creamos 5 OTs: 2 del ciclo PM institucional + 3 para la jornada del técnico', 3500)

  for (const [idx, wo] of WORK_ORDERS.entries()) {
    await flowWorkOrder(page, wo, idx, WORK_ORDERS.length)
  }

  await subtitleBeat(page, `✓ ${WORK_ORDERS.length} órdenes de trabajo creadas`, 2500)
}

// ─────────────────────────────────────────────────────────────────────────────
// Entry point
// ─────────────────────────────────────────────────────────────────────────────

export async function runV4WorkOrders(): Promise<void> {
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
    log('V4 · Órdenes de trabajo iniciales')
    log('══════════════════════════════════════════════════════')

    await login(page, PLANNER.username, PASSWORD)
    await showSubtitle(page, `${PLANNER.firstName} ${PLANNER.lastName} emite las OTs del tenant`)

    await safeFlow('Órdenes de trabajo', page, () => flowAllWorkOrders(page))

    await subtitleBeat(
      page,
      '✓ V4 completo — las OTs están en cola. Siguiente: jornada del técnico.',
      4000,
    )
    log('✓ V4 terminado')
  } finally {
    await hideSubtitle(page).catch(() => {})
    await sleep(1500)
    await context.close()
    await browser.close()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runV4WorkOrders().catch(err => {
    console.error('V4 run failed:', err)
    process.exit(1)
  })
}
