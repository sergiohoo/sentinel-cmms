import { chromium, type Page } from 'playwright'

import { config } from '../config'
import { log } from './human'

/**
 * Lanza un navegador aislado y ejecuta una sola fase del demo.
 * Útil para probar scripts individualmente sin correr el flujo completo.
 */
export async function runStandalone(
  phase: (page: Page) => Promise<void>,
  label: string,
): Promise<void> {
  log(`runStandalone :: ${label}`)
  const browser = await chromium.launch({
    headless: config.headless,
    slowMo: config.slowMo,
  })
  const context = await browser.newContext({
    viewport: config.viewport,
    recordVideo: { dir: config.video.dir, size: config.video.size },
    locale: config.locale,
  })
  const page = await context.newPage()

  try {
    await phase(page)
  } catch (err) {
    console.error(`\n❌ Error en fase "${label}":`, err)
    await page.screenshot({ path: `${config.screenshotsDir}/error_${label}.png` }).catch(() => {})
    throw err
  } finally {
    await context.close()
    await browser.close()
  }
}
