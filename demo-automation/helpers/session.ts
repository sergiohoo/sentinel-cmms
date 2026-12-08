import type { BrowserContext, Page } from 'playwright'

import { config } from '../config'
import { clickButton, fillLabeled, humanPause, log, sleep, waitForToast } from './human'

/**
 * Navega a /login y hace login con usuario/contraseña.
 * Usa los labels españoles del LoginPage (Usuario / Contraseña / Iniciar Sesión).
 */
export async function login(
  page: Page,
  username: string,
  password: string,
): Promise<void> {
  log(`Navegando a ${config.baseUrl}/login`)
  await page.goto(`${config.baseUrl}/login`, { waitUntil: 'domcontentloaded' })
  await humanPause('medium')

  log(`Login como "${username}"`)
  await fillLabeled(page, 'Usuario', username)
  await humanPause('short')
  await fillLabeled(page, 'Contraseña', password)
  await humanPause('short')

  await clickButton(page, 'Iniciar Sesión')
  // Esperar a que desaparezca el form de login (navegación al dashboard/admin)
  await page.waitForURL(url => !url.pathname.includes('/login'), { timeout: 15000 })
  await humanPause('long')
  log(`Login OK — URL actual: ${page.url()}`)
}

/**
 * Logout vía menú de usuario del MainLayout.
 * Si falla (layout distinto), hace logout "duro" borrando tokens.
 */
export async function logout(page: Page, context: BrowserContext): Promise<void> {
  log('Cerrando sesión')
  try {
    // Menu de usuario — normalmente un botón con avatar en la esquina superior derecha
    const avatar = page.locator('.q-avatar, [data-testid="user-menu"]').first()
    if (await avatar.isVisible({ timeout: 2000 }).catch(() => false)) {
      await avatar.click()
      await humanPause('short')
      await clickButton(page, 'Cerrar sesión')
      await waitForToast(page, 'any')
    } else {
      throw new Error('no avatar')
    }
  } catch {
    // Fallback duro: limpiar storage y recargar
    log('  (fallback) limpiando tokens y recargando')
    await context.clearCookies()
    await page.evaluate(() => {
      localStorage.clear()
      sessionStorage.clear()
    })
    await page.goto(`${config.baseUrl}/login`, { waitUntil: 'domcontentloaded' })
  }
  await sleep(500)
}

/**
 * Click en item del sidebar por el texto visible (e.g. "Equipos", "Planes").
 */
export async function sidebarGo(page: Page, label: string): Promise<void> {
  log(`Sidebar → "${label}"`)
  const item = page
    .locator('.q-drawer')
    .getByText(label, { exact: true })
    .first()
  await item.waitFor({ state: 'visible', timeout: 10000 })
  await item.scrollIntoViewIfNeeded()
  await humanPause('short')
  await item.click()
  await humanPause('medium')
}

/**
 * Screenshot con nombre (para debug / documentación del run).
 */
export async function snap(page: Page, name: string): Promise<void> {
  const path = `${config.screenshotsDir}/${Date.now()}_${name}.png`
  await page.screenshot({ path, fullPage: false })
}
