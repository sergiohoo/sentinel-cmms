import apiClient from './client'

export interface PredictiveTechnique {
  id: string
  code: string
  name: string
  description?: string | null
  standard_reference?: string | null
  required_equipment?: string | null
  required_certification?: string | null
  is_active: boolean
}

export interface PredictiveTechniquePayload {
  code?: string
  name?: string
  description?: string | null
  standard_reference?: string | null
  required_equipment?: string | null
  required_certification?: string | null
  is_active?: boolean
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/predictive/techniques/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<PredictiveTechnique> | PredictiveTechnique[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<PredictiveTechnique>(`${BASE}${id}/`)
  },
  create(payload: PredictiveTechniquePayload) {
    return apiClient.post<PredictiveTechnique>(BASE, payload)
  },
  update(id: string, payload: PredictiveTechniquePayload) {
    return apiClient.patch<PredictiveTechnique>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}
