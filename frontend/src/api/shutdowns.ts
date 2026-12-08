import type {
    PaginatedResponse,
    ShutdownDetail,
    ShutdownGanttPhase,
    ShutdownReadiness,
    ShutdownSummary,
} from '@/types/domain'

import apiClient from './client'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<ShutdownSummary> | ShutdownSummary[]>('/shutdowns/', { params })
  },
  get(id: string | number) {
    return apiClient.get<ShutdownDetail>(`/shutdowns/${id}/`)
  },
  create(data: Record<string, unknown>) {
    return apiClient.post('/shutdowns/', data)
  },
  update(id: string | number, data: Record<string, unknown>) {
    return apiClient.patch(`/shutdowns/${id}/`, data)
  },
  approve(id: string | number) {
    return apiClient.post(`/shutdowns/${id}/approve/`)
  },
  gantt(id: string | number) {
    return apiClient.get<ShutdownGanttPhase[]>(`/shutdowns/${id}/gantt/`)
  },
  criticalPath(id: string | number) {
    return apiClient.get(`/shutdowns/${id}/critical-path/`)
  },
  readiness(id: string | number) {
    return apiClient.get<ShutdownReadiness>(`/shutdowns/${id}/readiness/`)
  },
  addWorkOrder(id: string | number, data: Record<string, unknown>) {
    return apiClient.post(`/shutdowns/${id}/work-orders/`, data)
  },
  listProviders(params: Record<string, unknown> = {}) {
    return apiClient.get('/providers/', { params })
  },
  createProvider(data: Record<string, unknown>) {
    return apiClient.post('/providers/', data)
  },
}
