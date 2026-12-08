import apiClient from './client'
import type { UserRole } from '@/types/auth'

export interface CrewAssignment {
  id: string
  user: string
  user_username?: string
  user_name?: string
  user_role?: UserRole
  shift: string
  shift_name?: string
  supervisor?: string | null
  supervisor_username?: string | null
  supervisor_name?: string | null
  start_date: string
  end_date?: string | null
  notes?: string
  is_active?: boolean
  created_at?: string
  updated_at?: string
}

export interface CrewAssignmentPayload {
  user?: string
  shift?: string
  supervisor?: string | null
  start_date?: string
  end_date?: string | null
  notes?: string
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/auth/crew-assignments/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<CrewAssignment> | CrewAssignment[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<CrewAssignment>(`${BASE}${id}/`)
  },
  create(payload: CrewAssignmentPayload) {
    return apiClient.post<CrewAssignment>(BASE, payload)
  },
  update(id: string, payload: CrewAssignmentPayload) {
    return apiClient.patch<CrewAssignment>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}
