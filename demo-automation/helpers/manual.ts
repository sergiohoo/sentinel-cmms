import path from 'node:path'
import fs from 'node:fs'
import type { Page } from 'playwright'

import { sleep } from './human'

// Carpeta destino de las capturas que el manual referencia.
// Ruta relativa al CWD donde se ejecuta `npm run demo:manual:*` (siempre la
// raíz de demo-automation/), por eso subimos un nivel para llegar a docs/.
export const MANUAL_IMAGES_DIR = path.resolve(process.cwd(), '..', 'docs', 'manual-imagenes')
export const MANUAL_VIDEO_DIR = path.resolve(process.cwd(), '..', 'docs', 'manual-video')

export function manualImagePath(id: string): string {
  return path.join(MANUAL_IMAGES_DIR, `${id}.png`)
}

export function ensureManualDirs(): void {
  for (const dir of [MANUAL_IMAGES_DIR, MANUAL_VIDEO_DIR]) {
    if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true })
  }
}

/**
 * Captura sincronizada con el manual.
 *
 * `id` es el nombre sin extensión que aparece en el manual (ej. "S-07-pareto-30d").
 * Antes de capturar:
 *   1. waitForLoadState('networkidle') — la API y el sync rest están quietos.
 *   2. waitForTimeout(300) — animaciones de Quasar (ripple, dialog enter).
 *
 * Si el `id` ya existe en disco lo sobrescribe sin preguntar (idempotencia
 * del run completo).
 */
export async function snapManual(
  page: Page,
  id: string,
  opts: { fullPage?: boolean; settleMs?: number } = {},
): Promise<void> {
  ensureManualDirs()
  try {
    await page.waitForLoadState('networkidle', { timeout: 5000 })
  } catch {
    // Si la página tiene polling permanente (p.ej. SCADA auto-refresh),
    // networkidle nunca se cumple. Continuamos.
  }
  await sleep(opts.settleMs ?? 300)
  await page.screenshot({
    path: manualImagePath(id),
    fullPage: opts.fullPage ?? false,
  })
}
