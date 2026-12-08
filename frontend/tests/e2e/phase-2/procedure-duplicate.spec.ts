import { expect, test } from '@playwright/test'

import { authHeaders, fetchTokens, loginAs } from '../helpers/auth'
import { TENANT_WATER } from '../fixtures/tenants'

/**
 * Phase 2 Bloque 2.A.5 — duplicate a procedure from the builder UI.
 *
 * Drives the toolbar button + dialog flow over a procedure that the
 * E2E seed already provisioned for the AUS tenant, then asserts the
 * duplicate exists via API with the correct shape (version=1, no
 * plan_procedures association, same checklist_items count). The
 * duplicate is deleted at the end so re-runs stay idempotent.
 */
test.describe('Phase 2 — Duplicar procedimiento', () => {
  test('PLANNER duplica un procedure y aterriza en el builder de la copia', async ({
    page,
    request,
  }) => {
    const planner = TENANT_WATER.users.planner
    const tokens = await fetchTokens(request, planner)
    const headers = authHeaders(tokens)

    // 1. Pick an existing procedure from the seed. The list endpoint is
    // company-scoped, so the first hit is guaranteed to belong to AUS.
    const listResp = await request.get(
      '/api/v1/maintenance-procedures/?page_size=1',
      { headers },
    )
    expect(listResp.ok()).toBeTruthy()
    const listBody = await listResp.json()
    const seeded = (Array.isArray(listBody) ? listBody : listBody.results || [])[0]
    expect(seeded).toBeDefined()
    const sourceName: string = seeded.name
    const sourceId: string = seeded.id

    // 2. Read source detail for an invariant we can compare against the
    // duplicate (same number of checklist_items).
    const detailSrcResp = await request.get(
      `/api/v1/maintenance-procedures/${sourceId}/`,
      { headers },
    )
    expect(detailSrcResp.ok()).toBeTruthy()
    const sourceDetail = await detailSrcResp.json()
    const sourceStepCount: number = sourceDetail.checklist_items.length

    // 3. Drive the UI: login + navigate to the builder page.
    await loginAs(page, planner)
    await page.goto('/maintenance/procedures')
    await page.waitForLoadState('networkidle')

    // 4. Filter the list with the page's search input until the seeded
    // procedure is visible, then click it.
    await page.locator('input[placeholder="Buscar..."]').fill(sourceName)
    const sourceItem = page.locator('.q-item', { hasText: sourceName }).first()
    await expect(sourceItem).toBeVisible()
    await sourceItem.click()
    await page.waitForLoadState('networkidle')

    // 5. Usage section must render (count chip OR empty banner — we
    // do not assert which, only that the section is present).
    await expect(page.getByTestId('procedure-usage')).toBeVisible()

    // 6. Click "Duplicar" → dialog opens.
    await page.getByTestId('procedure-duplicate-button').click()
    await expect(page.getByTestId('procedure-duplicate-dialog')).toBeVisible()

    // 7. Fill the new name (timestamp keeps it unique across runs) and
    // confirm. Quasar propagates data-testid on <q-input> down to the
    // native <input>, so getByTestId already returns the fillable node
    // (no descendant selector needed — see feedback memory).
    const duplicateName = `E2E dup ${Date.now()}`
    await page.getByTestId('procedure-duplicate-name-input').fill(duplicateName)
    await page.getByTestId('procedure-duplicate-confirm').click()

    // 8. Dialog closes once the request resolves.
    await expect(page.getByTestId('procedure-duplicate-dialog'))
      .toHaveCount(0, { timeout: 10_000 })

    // 9. Confirm via API that the duplicate exists with the shape we
    // documented in 2.A.5: version=1, NO plan_procedures association,
    // same number of checklist_items as the source.
    const findResp = await request.get(
      `/api/v1/maintenance-procedures/?search=${encodeURIComponent(duplicateName)}`,
      { headers },
    )
    expect(findResp.ok()).toBeTruthy()
    const findBody = await findResp.json()
    const items = Array.isArray(findBody) ? findBody : findBody.results || []
    const found = items.find((p: { name: string }) => p.name === duplicateName)
    expect(found).toBeDefined()

    const detailResp = await request.get(
      `/api/v1/maintenance-procedures/${found.id}/`,
      { headers },
    )
    expect(detailResp.ok()).toBeTruthy()
    const detail = await detailResp.json()
    expect(detail.checklist_items.length).toBe(sourceStepCount)
    expect(detail.version).toBe(1)
    expect(detail.used_in_plans_count).toBe(0)
    expect(detail.used_in_plans).toEqual([])

    // 10. Cleanup: drop the duplicate so re-runs do not pile up.
    await request.delete(
      `/api/v1/maintenance-procedures/${found.id}/`,
      { headers },
    )
  })
})
