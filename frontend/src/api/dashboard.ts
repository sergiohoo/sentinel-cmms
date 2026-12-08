import type { ComplianceReportData, CostReportData } from '@/types/domain'

import apiClient from './client'

export default {
  superintendent() {
    return apiClient.get('/dashboard/superintendent/')
  },
  supervisor() {
    return apiClient.get('/dashboard/supervisor/')
  },
  technician() {
    return apiClient.get('/dashboard/technician/')
  },
  equipmentKpis(id: string | number, days = 365) {
    return apiClient.get(`/kpis/equipment/${id}/`, { params: { days } })
  },
  divisionKpis(id: string | number, days = 365) {
    return apiClient.get(`/kpis/division/${id}/`, { params: { days } })
  },
  complianceReport(days = 90) {
    return apiClient.get<ComplianceReportData>('/reports/compliance/', { params: { days } })
  },
  costReport(days = 365) {
    return apiClient.get<CostReportData>('/reports/costs/', { params: { days } })
  },
}
