import apiClient from './client'

export interface ExternalProvider {
  id: string
  name: string
  specialty: string
  contact_name?: string | null
  contact_email?: string | null
  contact_phone?: string | null
  contract_reference?: string | null
  is_active: boolean
}

export interface ExternalProviderPayload {
  name?: string
  specialty?: string
  contact_name?: string | null
  contact_email?: string | null
  contact_phone?: string | null
  contract_reference?: string | null
  is_active?: boolean
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/providers/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<ExternalProvider> | ExternalProvider[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<ExternalProvider>(`${BASE}${id}/`)
  },
  create(payload: ExternalProviderPayload) {
    return apiClient.post<ExternalProvider>(BASE, payload)
  },
  update(id: string, payload: ExternalProviderPayload) {
    return apiClient.patch<ExternalProvider>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
}
