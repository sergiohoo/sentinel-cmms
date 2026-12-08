import type { APIRequestContext, Page } from '@playwright/test'

export const ACCESS_TOKEN_KEY = 'access_token'
export const REFRESH_TOKEN_KEY = 'refresh_token'

export interface AuthTokens {
  access: string
  refresh: string
  user?: Record<string, unknown>
}

export interface LoginCredentials {
  username: string
  password: string
}

/**
 * Hace POST a /api/v1/auth/login/ y devuelve los tokens. Cada test
 * que use `loginAs()` o llame a este helper directamente consume una
 * unidad del throttle `auth` (default 10/hour por IP). Cuando la
 * suite supere ~10 logins reales contra el mismo backend, hay que:
 *  - Subir DRF_THROTTLE_AUTH en el workflow E2E (ya hecho en CI).
 *  - O migrar a una fixture Playwright worker-scoped que cachee
 *    tokens por username — único login por user por worker.
 */
export async function fetchTokens(
  request: APIRequestContext,
  { username, password }: LoginCredentials,
): Promise<AuthTokens> {
  const response = await request.post('/api/v1/auth/login/', {
    data: { username, password },
  })
  if (!response.ok()) {
    const body = await response.text()
    throw new Error(`Login failed for ${username}: ${response.status()} ${body}`)
  }
  return (await response.json()) as AuthTokens
}

export async function loginAs(
  page: Page,
  credentials: LoginCredentials,
): Promise<AuthTokens> {
  const tokens = await fetchTokens(page.request, credentials)
  await page.addInitScript(
    ({ access, refresh, accessKey, refreshKey }) => {
      window.localStorage.setItem(accessKey, access)
      window.localStorage.setItem(refreshKey, refresh)
    },
    {
      access: tokens.access,
      refresh: tokens.refresh,
      accessKey: ACCESS_TOKEN_KEY,
      refreshKey: REFRESH_TOKEN_KEY,
    },
  )
  return tokens
}

export async function logoutPage(page: Page): Promise<void> {
  await page.evaluate(
    ({ accessKey, refreshKey }) => {
      window.localStorage.removeItem(accessKey)
      window.localStorage.removeItem(refreshKey)
    },
    { accessKey: ACCESS_TOKEN_KEY, refreshKey: REFRESH_TOKEN_KEY },
  )
}

export function authHeaders(tokens: AuthTokens): Record<string, string> {
  return { Authorization: `Bearer ${tokens.access}` }
}
