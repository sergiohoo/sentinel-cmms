import type { AxiosResponse } from 'axios'

import type {
    AuthMessageResponse,
    AuthTokens,
    AuthUser,
    LoginPayload,
    LogoutPayload,
    RefreshPayload,
} from '@/types/auth'
import apiClient from './client'

export default {
  login(username: string, password: string): Promise<AxiosResponse<AuthTokens>> {
    const payload: LoginPayload = { username, password }
    return apiClient.post('/auth/login/', payload)
  },
  refresh(refreshToken: string): Promise<AxiosResponse<AuthTokens | Pick<AuthTokens, 'access'>>> {
    const payload: RefreshPayload = { refresh: refreshToken }
    return apiClient.post('/auth/refresh/', payload)
  },
  logout(refreshToken: string): Promise<AxiosResponse<AuthMessageResponse>> {
    const payload: LogoutPayload = { refresh: refreshToken }
    return apiClient.post('/auth/logout/', payload)
  },
  me(): Promise<AxiosResponse<AuthUser>> {
    return apiClient.get('/auth/me/')
  },
}
