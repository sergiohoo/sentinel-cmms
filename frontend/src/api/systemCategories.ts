import apiClient from './client'

export interface SystemCategory {
  id: string
  code: string
  name: string
  is_active: boolean
}

export interface SystemCategoryPayload {
  code?: string
  name?: string
  is_active?: boolean
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/system-categories/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<SystemCategory> | SystemCategory[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<SystemCategory>(`${BASE}${id}/`)
  },
  create(payload: SystemCategoryPayload) {
    return apiClient.post<SystemCategory>(BASE, payload)
  },
  update(id: string, payload: SystemCategoryPayload) {
    return apiClient.patch<SystemCategory>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}
