import { expect, test } from '@playwright/test'

import { authHeaders, fetchTokens, loginAs } from '../helpers/auth'
import { TENANT_FACILITY } from '../fixtures/tenants'

test.describe('Phase 1 — Tenant FACILITY_MANAGEMENT', () => {
  test('Backend reporta industry_profile=FACILITY_MANAGEMENT', async ({ request }) => {
    const tokens = await fetchTokens(request, TENANT_FACILITY.users.superintendent)
    const meResp = await request.get('/api/v1/auth/me/', {
      headers: authHeaders(tokens),
    })
    expect(meResp.ok()).toBeTruthy()
    const me = await meResp.json()
    expect(me.company_industry_profile).toBe('FACILITY_MANAGEMENT')
  })

  test('Dashboard muestra banner facility con título y subtítulo correctos', async ({ page }) => {
    await loginAs(page, TENANT_FACILITY.users.superintendent)
    await page.goto('/dashboard')
    await page.waitForLoadState('networkidle')

    const banner = page.locator('[data-testid="industry-banner"]')
    await expect(banner).toBeVisible()
    await expect(banner).toContainText('Gestión de Instalaciones')
    await expect(banner).toContainText(/chillers|ascensores|sistema CI|generadores/i)
  })

  test('Sidebar respeta los módulos FACILITY_MANAGEMENT (incluye Paradas, excluye Lubricación)', async ({ page }) => {
    await loginAs(page, TENANT_FACILITY.users.superintendent)
    await page.goto('/dashboard')
    await page.waitForLoadState('networkidle')

    const drawer = page.locator('.q-drawer').first()
    await expect(drawer).toBeVisible()

    await expect(
      drawer.locator('.q-item', { hasText: 'Paradas' }),
    ).toBeVisible()

    await expect(
      drawer.locator('.q-item', { hasText: 'Lubricación' }),
    ).toHaveCount(0)
  })
})
