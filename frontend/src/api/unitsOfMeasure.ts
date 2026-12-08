import apiClient from './client'
import type { UnitOfMeasure } from '@/types/domain'

export type UnitOfMeasurePayload = Partial<Omit<UnitOfMeasure, 'id' | 'created_at' | 'updated_at'>>

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/units-of-measure/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<UnitOfMeasure> | UnitOfMeasure[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<UnitOfMeasure>(`${BASE}${id}/`)
  },
  create(payload: UnitOfMeasurePayload) {
    return apiClient.post<UnitOfMeasure>(BASE, payload)
  },
  update(id: string, payload: UnitOfMeasurePayload) {
    return apiClient.patch<UnitOfMeasure>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}

export type { UnitOfMeasure }
