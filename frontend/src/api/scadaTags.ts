import apiClient from './client'
import type { ScadaTag } from '@/types/domain'

export type ScadaTagPayload = Partial<
  Omit<
    ScadaTag,
    | 'id' | 'equipment_code' | 'equipment_name'
    | 'source_system_code' | 'source_system_name'
    | 'unit_symbol' | 'unit_name' | 'alarm_count'
    | 'created_at' | 'updated_at'
  >
> & {
  // Admin writes target a specific tenant via an explicit company id.
  company?: string
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/predictive/scada-tags/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<ScadaTag> | ScadaTag[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<ScadaTag>(`${BASE}${id}/`)
  },
  create(payload: ScadaTagPayload) {
    return apiClient.post<ScadaTag>(BASE, payload)
  },
  update(id: string, payload: ScadaTagPayload) {
    return apiClient.patch<ScadaTag>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}

export type { ScadaTag }
