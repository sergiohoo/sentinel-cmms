import { expect, test } from '@playwright/test'

import { authHeaders, fetchTokens } from '../helpers/auth'
import { TENANT_FACILITY, TENANT_MINING } from '../fixtures/tenants'

test.describe('Phase 1 — Aislamiento multi-tenant', () => {
  test('GET /equipment/:uuid de tenant ajeno devuelve 404', async ({ request }) => {
    const ccpTokens = await fetchTokens(request, TENANT_FACILITY.users.superintendent)
    const mdnTokens = await fetchTokens(request, TENANT_MINING.users.superintendent)

    const ownListResp = await request.get('/api/v1/equipment/', {
      headers: authHeaders(mdnTokens),
      params: { page_size: 1 },
    })
    expect(ownListResp.ok()).toBeTruthy()
    const ownList = await ownListResp.json()
    const mdnEquipmentId = ownList.results?.[0]?.id ?? ownList[0]?.id
    expect(mdnEquipmentId, 'MDN seed debe tener al menos un equipo').toBeTruthy()

    const ownDetail = await request.get(`/api/v1/equipment/${mdnEquipmentId}/`, {
      headers: authHeaders(mdnTokens),
    })
    expect(ownDetail.status(), 'MDN superintendent debe poder leer su propio equipo').toBe(200)

    const crossTenant = await request.get(`/api/v1/equipment/${mdnEquipmentId}/`, {
      headers: authHeaders(ccpTokens),
    })
    expect(
      crossTenant.status(),
      'CCP user debe recibir 404 al intentar leer un equipo de MDN',
    ).toBe(404)
  })

  test('GET /predictive/trends/?equipment_id de tenant ajeno devuelve 404', async ({ request }) => {
    const ccpTokens = await fetchTokens(request, TENANT_FACILITY.users.superintendent)
    const mdnTokens = await fetchTokens(request, TENANT_MINING.users.superintendent)

    const mdnList = await request.get('/api/v1/equipment/', {
      headers: authHeaders(mdnTokens),
      params: { page_size: 1 },
    })
    const mdnEquipmentId = (await mdnList.json()).results?.[0]?.id

    const trends = await request.get('/api/v1/predictive/trends/', {
      headers: authHeaders(ccpTokens),
      params: { equipment: mdnEquipmentId },
    })
    expect(
      trends.status(),
      'predictive trends con UUID de otro tenant debe ser 404',
    ).toBe(404)
  })
})
