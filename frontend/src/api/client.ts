import router from '@/router'
import type { AuthTokens } from '@/types/auth'
import type { ApiError } from '@/types/domain'
import axios, {
    AxiosHeaders,
    type AxiosError,
    type InternalAxiosRequestConfig,
} from 'axios'

export const ACCESS_TOKEN_KEY = 'access_token'
export const REFRESH_TOKEN_KEY = 'refresh_token'

export function getStoredAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

export function getStoredRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY)
}

export function setStoredTokens(access: string, refresh?: string | null): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, access)
  if (refresh) {
    localStorage.setItem(REFRESH_TOKEN_KEY, refresh)
  }
}

export function clearStoredTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  localStorage.removeItem(REFRESH_TOKEN_KEY)
}

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

const apiBaseURL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1'

const apiClient = axios.create({
  baseURL: apiBaseURL,
  headers: {
    'Content-Type': 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  const token = getStoredAccessToken()
  if (token) {
    const headers = AxiosHeaders.from(config.headers ?? {})
    headers.set('Authorization', `Bearer ${token}`)
    config.headers = headers
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiError>) => {
    const originalRequest = error.config as RetriableRequestConfig | undefined

    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      originalRequest.url !== '/auth/login/' &&
      originalRequest.url !== '/auth/refresh/' &&
      originalRequest.url !== '/auth/logout/'
    ) {
      originalRequest._retry = true
      const refreshToken = getStoredRefreshToken()

      if (refreshToken) {
        try {
          const { data } = await axios.post<AuthTokens | Pick<AuthTokens, 'access'>>(
            `${apiBaseURL}/auth/refresh/`,
            { refresh: refreshToken },
          )

          setStoredTokens(data.access, 'refresh' in data ? data.refresh : refreshToken)
          const headers = AxiosHeaders.from(originalRequest.headers ?? {})
          headers.set('Authorization', `Bearer ${data.access}`)
          originalRequest.headers = headers
          return apiClient(originalRequest)
        } catch {
          clearStoredTokens()
          await router.push({ name: 'login' })
        }
      } else {
        await router.push({ name: 'login' })
      }
    }

    return Promise.reject(error)
  },
)

export default apiClient
