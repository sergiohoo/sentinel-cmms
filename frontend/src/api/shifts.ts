import apiClient from './client'

export interface Shift {
  id: string
  name: string
  division: string
  division_name?: string
  start_time: string
  end_time: string
  days_on: number
  days_off: number
  is_active: boolean
  created_at?: string
  updated_at?: string
}

export interface ShiftPayload {
  name?: string
  division?: string
  start_time?: string
  end_time?: string
  days_on?: number
  days_off?: number
  is_active?: boolean
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/auth/shifts/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<Shift> | Shift[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<Shift>(`${BASE}${id}/`)
  },
  create(payload: ShiftPayload) {
    return apiClient.post<Shift>(BASE, payload)
  },
  update(id: string, payload: ShiftPayload) {
    return apiClient.patch<Shift>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}
