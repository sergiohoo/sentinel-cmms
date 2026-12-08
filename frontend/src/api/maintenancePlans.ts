import apiClient from './client'

export interface MaintenancePlanSummary {
  id: string
  code: string
  name: string
  maintenance_type?: string
  is_active?: boolean
}

export interface ProcedureAttachedRow {
  id: string
  order: number
  frequency_override: Record<string, unknown> | null
  procedure: {
    id: string
    name: string
    estimated_duration_minutes: number
    version: number
  }
}

export interface AttachProcedureRequest {
  procedure_id: string
  order?: number
  frequency_override?: { interval_days: number } | null
}

export interface AttachProcedureResponse {
  id: string
  plan_id: string
  procedure_id: string
  order: number
  frequency_override: Record<string, unknown> | null
  created: boolean
}

export default {
  searchPlans(query: string) {
    const q = query.trim()
    const url = q
      ? `/maintenance-plans/?search=${encodeURIComponent(q)}`
      : '/maintenance-plans/'
    return apiClient.get<{ results: MaintenancePlanSummary[] } | MaintenancePlanSummary[]>(url)
  },
  attachProcedure(planId: string, body: AttachProcedureRequest) {
    return apiClient.post<AttachProcedureResponse>(
      `/maintenance-plans/${planId}/procedures/`,
      body,
    )
  },
  detachProcedure(planId: string, procedureId: string) {
    return apiClient.delete<void>(
      `/maintenance-plans/${planId}/procedures/${procedureId}/`,
    )
  },
}
