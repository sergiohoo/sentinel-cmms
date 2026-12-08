import type {
    LubricationComplianceData,
    LubricationOverduePoint,
    LubricationRouteDetail,
    LubricationRouteSummary,
    OilSample,
    PaginatedResponse,
} from '@/types/domain'

import apiClient from './client'

export default {
  // Lubricants
  lubricants(params: Record<string, unknown> = {}) {
    return apiClient.get('/lubrication/lubricants/', { params })
  },
  getLubricant(id: string | number) {
    return apiClient.get(`/lubrication/lubricants/${id}/`)
  },
  createLubricant(data: Record<string, unknown>) {
    return apiClient.post('/lubrication/lubricants/', data)
  },
  updateLubricant(id: string | number, data: Record<string, unknown>) {
    return apiClient.put(`/lubrication/lubricants/${id}/`, data)
  },
  deleteLubricant(id: string | number) {
    return apiClient.delete(`/lubrication/lubricants/${id}/`)
  },
  // Routes
  listRoutes(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<LubricationRouteSummary> | LubricationRouteSummary[]>('/lubrication/routes/', { params })
  },
  getRoute(id: string | number) {
    return apiClient.get<LubricationRouteDetail>(`/lubrication/routes/${id}/`)
  },
  createRoute(data: Record<string, unknown>) {
    return apiClient.post('/lubrication/routes/', data)
  },
  updateRoute(id: string | number, data: Record<string, unknown>) {
    return apiClient.put(`/lubrication/routes/${id}/`, data)
  },
  deleteRoute(id: string | number) {
    return apiClient.delete(`/lubrication/routes/${id}/`)
  },
  reorderRoutePoints(id: string | number, items: string[]) {
    return apiClient.post(`/lubrication/routes/${id}/reorder/`, { items })
  },
  // Points
  listPoints(params: Record<string, unknown> = {}) {
    return apiClient.get('/lubrication/points/', { params })
  },
  getPoint(id: string | number) {
    return apiClient.get(`/lubrication/points/${id}/`)
  },
  createPoint(data: Record<string, unknown>) {
    return apiClient.post('/lubrication/points/', data)
  },
  updatePoint(id: string | number, data: Record<string, unknown>) {
    return apiClient.put(`/lubrication/points/${id}/`, data)
  },
  deletePoint(id: string | number) {
    return apiClient.delete(`/lubrication/points/${id}/`)
  },
  // Executions
  createExecution(data: Record<string, unknown>) {
    return apiClient.post('/lubrication/executions/', data)
  },
  batchExecutions(data: Record<string, unknown>) {
    return apiClient.post('/lubrication/executions/batch/', data)
  },
  compliance(params: Record<string, unknown> = {}) {
    return apiClient.get<LubricationComplianceData>('/lubrication/compliance/', { params })
  },
  overdue(params: Record<string, unknown> = {}) {
    return apiClient.get<LubricationOverduePoint[]>('/lubrication/overdue/', { params })
  },
  listOilAnalysis(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<OilSample> | OilSample[]>('/oil-analysis/', { params })
  },
  getOilAnalysis(id: string | number) {
    return apiClient.get<OilSample>(`/oil-analysis/${id}/`)
  },
  createOilSample(data: Record<string, unknown>) {
    return apiClient.post('/oil-analysis/', data)
  },
  loadResults(id: string | number, data: Record<string, unknown>) {
    return apiClient.post<OilSample>(`/oil-analysis/${id}/results/`, data)
  },
  oilTrends(params: Record<string, unknown> = {}) {
    return apiClient.get<OilSample[]>('/oil-analysis/trends/', { params })
  },
  oilAlerts() {
    return apiClient.get<OilSample[]>('/oil-analysis/alerts/')
  },
  // Oil analysis thresholds (per-lubricant)
  listThresholds(lubricantId: string | number) {
    return apiClient.get(`/lubrication/lubricants/${lubricantId}/thresholds/`)
  },
  createThreshold(lubricantId: string | number, data: Record<string, unknown>) {
    return apiClient.post(`/lubrication/lubricants/${lubricantId}/thresholds/`, data)
  },
  updateThreshold(id: string | number, data: Record<string, unknown>) {
    return apiClient.patch(`/lubrication/oil-thresholds/${id}/`, data)
  },
  deleteThreshold(id: string | number) {
    return apiClient.delete(`/lubrication/oil-thresholds/${id}/`)
  },
}
