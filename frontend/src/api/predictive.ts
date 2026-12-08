import type {
    PaginatedResponse,
    PredictiveAlert,
    PredictiveDashboardData,
    PredictiveMeasurementPoint,
    PredictiveRouteDetail,
    PredictiveRouteSummary,
    PredictiveTrendPoint,
    ScadaAlarmConfig,
} from '@/types/domain'

import apiClient from './client'

export default {
  techniques() {
    return apiClient.get('/predictive/techniques/')
  },
  listRoutes(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<PredictiveRouteSummary> | PredictiveRouteSummary[]>('/predictive/routes/', { params })
  },
  getRoute(id: string | number) {
    return apiClient.get<PredictiveRouteDetail>(`/predictive/routes/${id}/`)
  },
  startRoute(id: string | number) {
    return apiClient.post(`/predictive/routes/${id}/start/`)
  },
  listPoints(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<PredictiveMeasurementPoint> | PredictiveMeasurementPoint[]>('/predictive/points/', { params })
  },
  getPoint(id: string | number) {
    return apiClient.get<PredictiveMeasurementPoint>(`/predictive/points/${id}/`)
  },
  createPoint(data: Record<string, unknown>) {
    return apiClient.post<PredictiveMeasurementPoint>('/predictive/points/', data)
  },
  updatePoint(id: string | number, data: Record<string, unknown>) {
    return apiClient.patch<PredictiveMeasurementPoint>(`/predictive/points/${id}/`, data)
  },
  deletePoint(id: string | number) {
    return apiClient.delete(`/predictive/points/${id}/`)
  },
  createReading(data: Record<string, unknown>) {
    return apiClient.post('/predictive/readings/', data)
  },
  batchReadings(data: Record<string, unknown>) {
    return apiClient.post('/predictive/readings/batch/', data)
  },
  listReadings(params: Record<string, unknown> = {}) {
    return apiClient.get('/predictive/readings/', { params })
  },
  trends(params: Record<string, unknown> = {}) {
    return apiClient.get<PredictiveTrendPoint[]>('/predictive/trends/', { params })
  },
  alerts() {
    return apiClient.get<PredictiveAlert[]>('/predictive/alerts/')
  },
  dashboard() {
    return apiClient.get<PredictiveDashboardData>('/predictive/dashboard/')
  },
  // SCADA alarm config
  listScadaAlarms(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<ScadaAlarmConfig> | ScadaAlarmConfig[]>('/predictive/scada-alarms/', { params })
  },
  getScadaAlarm(id: string | number) {
    return apiClient.get<ScadaAlarmConfig>(`/predictive/scada-alarms/${id}/`)
  },
  createScadaAlarm(data: Record<string, unknown>) {
    return apiClient.post<ScadaAlarmConfig>('/predictive/scada-alarms/', data)
  },
  updateScadaAlarm(id: string | number, data: Record<string, unknown>) {
    return apiClient.patch<ScadaAlarmConfig>(`/predictive/scada-alarms/${id}/`, data)
  },
  deleteScadaAlarm(id: string | number) {
    return apiClient.delete(`/predictive/scada-alarms/${id}/`)
  },
}
