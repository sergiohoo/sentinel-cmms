import apiClient from './client'

export type FailureModeCategory =
  | 'MECHANICAL'
  | 'ELECTRICAL'
  | 'INSTRUMENTATION'
  | 'STRUCTURAL'
  | 'PROCESS'
  | 'OTHER'

export interface FailureModeRow {
  failure_code_id: string
  code: string
  description: string
  category: FailureModeCategory
  count: number
  share_pct: number
  mttr_hours: number | null
}

export interface FailureModeEquipmentRow {
  equipment_id: string
  code: string
  name: string
  wo_count: number
  mtbf_hours: number | null
  top_mode_code: string | null
  top_mode_description: string | null
}

export interface FailureModeReport {
  period_days: number
  since: string
  total_corrective_wos: number
  classified_count: number
  unclassified_count: number
  top_failure_modes: FailureModeRow[]
  by_equipment: FailureModeEquipmentRow[]
  by_category: Partial<Record<FailureModeCategory, number>>
  filters: {
    division_id: string | null
    equipment_id: string | null
  }
}

export interface FailureModeReportFilters {
  period?: number
  division?: string
  equipment?: string
}

export default {
  failureModes(filters: FailureModeReportFilters = {}) {
    const params: Record<string, string | number> = {}
    if (filters.period != null) params.period = filters.period
    if (filters.division) params.division = filters.division
    if (filters.equipment) params.equipment = filters.equipment
    return apiClient.get<FailureModeReport>('/kpis/failure-modes/', { params })
  },
}
