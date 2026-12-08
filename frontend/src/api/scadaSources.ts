import apiClient from './client'
import type { ScadaSourceSystem } from '@/types/domain'

export type ScadaSourcePayload = Partial<
  Omit<ScadaSourceSystem, 'id' | 'tag_count' | 'created_at' | 'updated_at'>
> & {
  // PLATFORM_ADMIN writes target a specific tenant; tenant users let the
  // backend infer it from request.user.company_id.
  company?: string
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/predictive/scada-sources/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<ScadaSourceSystem> | ScadaSourceSystem[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<ScadaSourceSystem>(`${BASE}${id}/`)
  },
  create(payload: ScadaSourcePayload) {
    return apiClient.post<ScadaSourceSystem>(BASE, payload)
  },
  update(id: string, payload: ScadaSourcePayload) {
    return apiClient.patch<ScadaSourceSystem>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}

export type { ScadaSourceSystem }
