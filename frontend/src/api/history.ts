import apiClient from './client'

export interface ChecklistResponseHistoryItem {
  id: string
  work_order: string
  wo_number: string
  equipment_id?: string | null
  equipment_code?: string | null
  equipment_name?: string | null
  template: { id: string; description: string; step_type: string; order: number }
  value_check: boolean | null
  value_numeric: string | number | null
  value_text: string | null
  value_photo: string | null
  is_within_spec: boolean | null
  completed_by: string | null
  completed_by_name: string | null
  completed_at: string
  notes: string | null
  generated_work_order: string | null
  generated_wo_number: string | null
  started_at: string | null
  duration_minutes: number | null
}

export interface WorkOrderStatusLogItem {
  id: string
  work_order: string
  wo_number: string
  equipment_code?: string | null
  from_status: string
  to_status: string
  changed_by: string | null
  changed_by_name: string | null
  changed_at: string
  reason: string | null
}

export interface PredictiveRouteExecutionItem {
  id: string
  route: string
  route_code: string
  route_name: string
  division_id?: string | null
  division_name?: string | null
  executed_by: string | null
  executed_by_name: string | null
  started_at: string
  completed_at: string | null
  status: 'IN_PROGRESS' | 'COMPLETED' | 'PARTIAL'
  points_measured: number
  points_total: number
  observations: string | null
  readings_summary: Array<{
    id: string
    point_id: string
    point_code: string
    point_name: string
    parameter: string
    unit: string
    alarm_type: string
    value: number | null
    secondary_value: number | null
    condition: string
    reading_date: string | null
  }>
}

export interface PaginatedList<T> {
  count?: number
  next?: string | null
  previous?: string | null
  results?: T[]
}

export interface ChecklistHistoryFilters {
  work_order?: string
  equipment?: string
  completed_by?: string
  date_from?: string
  date_to?: string
  is_within_spec?: boolean
  page?: number
}

export interface StatusLogFilters {
  work_order?: string
  changed_by?: string
  date_from?: string
  date_to?: string
  page?: number
}

export interface RouteExecutionFilters {
  route?: string
  executed_by?: string
  status?: string
  date_from?: string
  date_to?: string
  page?: number
}

export default {
  listChecklistResponses(params: ChecklistHistoryFilters = {}) {
    return apiClient.get<PaginatedList<ChecklistResponseHistoryItem>>(
      '/checklist-responses/', { params },
    )
  },
  listStatusLogs(params: StatusLogFilters = {}) {
    return apiClient.get<PaginatedList<WorkOrderStatusLogItem>>(
      '/work-order-status-logs/', { params },
    )
  },
  listRouteExecutions(params: RouteExecutionFilters = {}) {
    return apiClient.get<PaginatedList<PredictiveRouteExecutionItem>>(
      '/predictive/route-executions/', { params },
    )
  },
}
