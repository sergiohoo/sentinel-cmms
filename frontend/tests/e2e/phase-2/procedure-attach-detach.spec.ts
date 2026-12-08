import { expect, test } from '@playwright/test'

import { authHeaders, fetchTokens, loginAs } from '../helpers/auth'
import { TENANT_WATER } from '../fixtures/tenants'

/**
 * Phase 2 Bloque 2.A.7 — attach/detach plan↔procedure end-to-end.
 *
 * Drives the AttachToPlanDialog from ProcedureBuilderPage, then
 * verifies via API that the PlanProcedure row was created with the
 * expected order, navigates to MaintenancePlanFormPage and detaches
 * via the row action. Tail-cleanup deletes leftover state so re-runs
 * stay idempotent.
 */
test.describe('Phase 2 — Asociar/desasociar procedimiento ↔ plan', () => {
  test('PLANNER asocia un procedure a un plan y luego lo desasocia desde el plan', async ({
    page,
    request,
  }) => {
    const planner = TENANT_WATER.users.planner
    const tokens = await fetchTokens(request, planner)
    const headers = authHeaders(tokens)

    // 1. Crear un procedure standalone reservado para este test (no
    // contaminamos los del seed). El name lleva timestamp para
    // idempotencia entre runs.
    const stamp = Date.now()
    const procName = `E2E attach proc ${stamp}`
    const procResp = await request.post('/api/v1/maintenance-procedures/', {
      headers,
      data: {
        name: procName,
        estimated_duration_minutes: 25,
        required_personnel_count: 1,
        safety_permits: [],
        required_ppe: [],
      },
    })
    expect(procResp.ok()).toBeTruthy()
    const proc = await procResp.json()

    // 2. Crear un plan dedicado (necesitamos un trigger por el
    // validate del WriteSerializer). El code lleva timestamp para
    // unicidad per-tenant.
    const planCode = `E2E-AT-${stamp}`
    const planResp = await request.post('/api/v1/maintenance-plans/', {
      headers,
      data: {
        code: planCode,
        name: `E2E plan attach ${stamp}`,
        maintenance_type: 'PM_TIME',
        is_active: true,
        equipment: [],
        triggers: [{
          trigger_type: 'CALENDAR',
          interval_days: 30,
          tolerance_before: 3,
          tolerance_after: 3,
        }],
      },
    })
    expect(planResp.ok()).toBeTruthy()
    const plan = await planResp.json()

    try {
      // 3. UI: login + entrar al builder y seleccionar el procedure.
      await loginAs(page, planner)
      await page.goto('/maintenance/procedures')
      await page.waitForLoadState('networkidle')

      await page.locator('input[placeholder="Buscar..."]').fill(procName)
      const procItem = page.locator('.q-item', { hasText: procName }).first()
      await expect(procItem).toBeVisible()
      await procItem.click()
      await page.waitForLoadState('networkidle')

      // 4. Click "Asociar a un plan" → AttachToPlanDialog visible.
      await page.getByTestId('procedure-attach-button').click()
      await expect(page.getByTestId('attach-to-plan-dialog')).toBeVisible()

      // 5. Buscar el plan por code (search backend) + seleccionar.
      // Patrón canónico del repo para Quasar 2 q-select con use-input
      // (demo-automation/helpers/human.ts:humanSelectOption, V1..V5
      // verde end-to-end): click sobre el q-select → foco al input
      // visible interno → keyboard.type() escribe al elemento
      // focused. Agnóstico a la class CSS del input (q-field__input
      // en Quasar 2 actual; un selector hardcoded como
      // `input.q-field__native` es incorrecto: q-field__native es el
      // <div> wrapper container, no el <input>).
      const planSelect = page.getByTestId('attach-plan-search')
      await planSelect.click()
      await page.keyboard.type(planCode, { delay: 30 })
      const option = page.getByTestId('attach-plan-option', { hasText: planCode }).first()
      await expect(option).toBeVisible({ timeout: 5_000 })
      await option.click()

      // 6. Confirmar attach (sin order ni frequency_override → defaults).
      await page.getByTestId('attach-confirm-button').click()
      await expect(page.getByTestId('attach-to-plan-dialog'))
        .toHaveCount(0, { timeout: 10_000 })

      // 7. Verificar via API que el PlanProcedure existe con order=1.
      const planAfterAttach = await request.get(
        `/api/v1/maintenance-plans/${plan.id}/`,
        { headers },
      )
      expect(planAfterAttach.ok()).toBeTruthy()
      const planAttachedBody = await planAfterAttach.json()
      const attached: Array<{
        order: number
        procedure: { id: string }
      }> = planAttachedBody.procedures_attached
      const link = attached.find(r => r.procedure.id === proc.id)
      expect(link).toBeDefined()
      expect(link!.order).toBe(1)

      // 8. Navegar a la página de edición del plan y validar la
      // sección "Procedimientos asociados" + fila visible.
      await page.goto(`/maintenance/plans/${plan.id}/edit`)
      await page.waitForLoadState('networkidle')

      const section = page.getByTestId('plan-procedures-section')
      await expect(section).toBeVisible()
      const table = page.getByTestId('plan-procedures-table')
      await expect(table).toBeVisible()
      await expect(table.locator('tbody tr', { hasText: procName })).toBeVisible()

      // 9. Click detach → confirmar en el q-dialog del Quasar.
      await page.getByTestId(`plan-procedures-detach-${proc.id}`).click()
      // El confirm dialog del Quasar usa role="dialog" + un botón "OK"
      // por default (no traducido en este flujo, usa la label nativa
      // de Quasar). Pickea el botón OK del primer dialog visible.
      const okBtn = page.locator('.q-dialog .q-btn').filter({ hasText: /^OK$/ }).first()
      await okBtn.click()

      // 10. La fila desaparece de la tabla.
      await expect(
        table.locator('tbody tr', { hasText: procName }),
      ).toHaveCount(0, { timeout: 10_000 })

      // 11. Verificar via API que el PlanProcedure se borró.
      const planAfterDetach = await request.get(
        `/api/v1/maintenance-plans/${plan.id}/`,
        { headers },
      )
      expect(planAfterDetach.ok()).toBeTruthy()
      const detachedBody = await planAfterDetach.json()
      expect(
        detachedBody.procedures_attached.find(
          (r: { procedure: { id: string } }) => r.procedure.id === proc.id,
        ),
      ).toBeUndefined()
    } finally {
      // Cleanup: borrar plan (cascadea cualquier PlanProcedure que
      // haya quedado por una falla intermedia) y procedure standalone.
      await request.delete(`/api/v1/maintenance-plans/${plan.id}/`, { headers })
      await request.delete(`/api/v1/maintenance-procedures/${proc.id}/`, { headers })
    }
  })
})
