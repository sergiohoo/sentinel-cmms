import type { Locator, Page } from '@playwright/test'

const Q_DIALOG_ENTER_MS = 350

export async function waitForQDialog(page: Page): Promise<Locator> {
  const dialog = page.locator('.q-dialog').last()
  await dialog.waitFor({ state: 'visible' })
  await page.waitForTimeout(Q_DIALOG_ENTER_MS)
  return dialog
}

export async function selectQOption(
  page: Page,
  selectTestId: string,
  optionLabel: string,
): Promise<void> {
  await page.locator(`[data-testid="${selectTestId}"]`).click()
  await page.locator('.q-menu').waitFor({ state: 'visible' })
  await page.locator(`.q-menu .q-item:has-text("${optionLabel}")`).first().click()
  await page.locator('.q-menu').waitFor({ state: 'hidden' })
}

export async function waitForQTable(
  page: Page,
  tableTestId: string,
  expectedRows: number,
): Promise<void> {
  const tableSelector = `[data-testid="${tableTestId}"]`
  await page.locator(tableSelector).waitFor({ state: 'visible' })
  await page.waitForFunction(
    ({ selector, count }) => {
      const rows = document.querySelectorAll(`${selector} tbody tr`)
      return rows.length === count
    },
    { selector: tableSelector, count: expectedRows },
  )
}

export async function fillQInput(
  page: Page,
  testId: string,
  value: string,
): Promise<void> {
  const input = page.locator(`[data-testid="${testId}"]`)
  await input.waitFor({ state: 'visible' })
  await input.fill(value)
}

export async function closeMobileDrawer(page: Page): Promise<void> {
  const overlay = page.locator('.q-drawer__backdrop')
  if (await overlay.isVisible().catch(() => false)) {
    await overlay.click()
  }
}

export async function expectToastPositive(
  page: Page,
  opts: { timeout?: number } = {},
): Promise<void> {
  const positive = page.locator('.q-notification--top.bg-positive, .q-notification.bg-positive').first()
  const negative = page.locator('.q-notification.bg-negative').first()
  const timeout = opts.timeout ?? 5_000
  const result = await Promise.race([
    positive.waitFor({ state: 'visible', timeout }).then(() => 'positive' as const),
    negative.waitFor({ state: 'visible', timeout }).then(() => 'negative' as const),
  ]).catch(() => 'timeout' as const)
  if (result === 'negative') {
    const text = await negative.textContent()
    throw new Error(`Negative toast appeared: ${text?.trim() ?? '(empty)'}`)
  }
  if (result === 'timeout') {
    throw new Error('No toast appeared within timeout')
  }
}
