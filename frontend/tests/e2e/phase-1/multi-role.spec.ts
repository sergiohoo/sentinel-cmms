import { expect, test } from '@playwright/test'

import { authHeaders, fetchTokens, loginAs } from '../helpers/auth'
import { TENANT_FACILITY } from '../fixtures/tenants'

test.describe('Phase 1 — Multi-rol con UserRoleMembership', () => {
  test('SUPERVISOR + PLANNER additional ve ítems combinados en sidebar', async ({ page, request }) => {
    const fixture = TENANT_FACILITY.users.supervisorHvacPlusPlanner

    const tokens = await fetchTokens(request, fixture)
    const meResp = await request.get('/api/v1/auth/me/', {
      headers: authHeaders(tokens),
    })
    expect(meResp.ok()).toBeTruthy()
    const me = await meResp.json()
    expect(me.role).toBe('SUPERVISOR')
    expect(me.effective_roles).toContain('SUPERVISOR')
    expect(me.effective_roles).toContain('PLANNER')

    await loginAs(page, fixture)
    await page.goto('/dashboard')
    await page.waitForLoadState('networkidle')

    const drawer = page.locator('.q-drawer').first()
    await expect(drawer).toBeVisible()

    await expect(
      drawer.locator('.q-item', { hasText: 'Procedimientos' }),
    ).toBeVisible()

    await expect(
      drawer.locator('.q-item', { hasText: 'Cuadrillas' }),
    ).toBeVisible()
  })

  test('SUPERVISOR sin grants no ve ítems exclusivos de PLANNER', async ({ page }) => {
    await loginAs(page, TENANT_FACILITY.users.supervisorElec)
    await page.goto('/dashboard')
    await page.waitForLoadState('networkidle')

    const drawer = page.locator('.q-drawer').first()
    await expect(drawer).toBeVisible()
    await expect(
      drawer.locator('.q-item', { hasText: 'Procedimientos' }),
    ).toBeVisible()
    await expect(
      drawer.locator('.q-item', { hasText: 'Cuadrillas' }),
    ).toHaveCount(0)
  })
})
