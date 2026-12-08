import apiClient from './client'

const BASE = '/maintenance-procedures/'

export interface UsedInPlan {
  id: string
  name: string
  code: string
  order: number
  frequency_override: Record<string, unknown> | null
}

export interface ProcedureSummary {
  id: string
  name: string
  estimated_duration_minutes: number
  required_personnel_count: number
  step_count: number
  version: number
  used_in_plans_count: number
  used_in_plans_codes: string[]
}

export interface DuplicateProcedureResponse {
  id: string
  name: string
  version: number
  estimated_duration_minutes: number
  required_specialties: Array<{ id: string; code: string; name: string }>
  checklist_items_count: number
  source_procedure_id: string
}

export default {
  duplicate(id: string, name: string) {
    return apiClient.post<DuplicateProcedureResponse>(
      `${BASE}${id}/duplicate/`,
      { name },
    )
  },
  searchProcedures(query: string) {
    const q = query.trim()
    const url = q ? `${BASE}?search=${encodeURIComponent(q)}` : BASE
    return apiClient.get<{ results: ProcedureSummary[] } | ProcedureSummary[]>(url)
  },
}
