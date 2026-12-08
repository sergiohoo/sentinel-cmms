import apiClient from './client'

// ---------------------------------------------------------------------------
// Etapa PLAN — typed CRUD for the planning endpoints
// ---------------------------------------------------------------------------

export type PlanningDimension = 'people' | 'crews'

export interface PlanningTask {
  id: string
  number: string
  title: string
  status: string
  priority: string
  maintenance_type: string
  equipment_id: string
  equipment_code: string
  equipment_name: string
  division_id: string
  window_start: string
  window_end: string
  window_ideal: string
  estimated_hours: number | null
  assigned_to_id: string | null
  assigned_via: 'direct' | 'crew' | 'unassigned'
  /** ISO timestamp used as If-Match ETag when PATCHing /schedule/. */
  updated_at: string
}

export interface DailyLoadCell {
  date: string
  assigned_hours: number
  capacity_hours: number
  load_pct: number
}

export interface PlanningRow {
  id: string
  kind: 'user' | 'shift'
  label: string
  sublabel: string
  role?: string
  division: { id: string; name: string; code: string } | null
  member_count?: number
  daily_load: DailyLoadCell[]
  tasks: PlanningTask[]
}

export interface CalendarResponse {
  week_start: string
  week_end: string
  dimension: PlanningDimension
  rows: PlanningRow[]
  unassigned_tasks: PlanningTask[]
  truncated: boolean
}

export interface AvailabilityCandidate {
  user_id: string
  name: string
  role: string
  division: { id: string; name: string; code: string } | null
  next_available: string
  free_until: string
  free_window_hours: number
  load_today_pct: number
  load_week_pct: number
  same_division: boolean
  score: number
  reasons: string[]
}

export interface AvailabilityResponse {
  at: string
  duration_hours: number
  candidates: AvailabilityCandidate[]
  total_evaluated: number
}

export interface AssignableTasksResponse {
  tasks: PlanningTask[]
}

export interface SchedulePayload {
  window_start?: string
  window_end?: string
  assigned_to?: string | null
  assigned_crew?: string[]
  reason?: string
}

export interface ScheduleResponse {
  id: string
  number: string
  window_start: string
  window_end: string
  assigned_to_id: string | null
  assigned_crew_ids: string[]
  updated_at: string
  notifications_sent: number
  change_summary: {
    previous_assigned_to_id: string | null
    new_assigned_to_id: string | null
    window_changed: boolean
    crew_changed: boolean
  }
}

export type ProposalSource = 'USER' | 'AI_ASSISTANT' | 'AUTOMATION'
export type ProposalStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | 'SUPERSEDED'

export interface PlanningProposal {
  id: string
  work_order: {
    id: string
    number: string
    title: string
    priority: string
    status: string
    division_id: string
    updated_at: string
  }
  source: ProposalSource
  status: ProposalStatus
  proposed_window_start: string | null
  proposed_window_end: string | null
  proposed_assigned_to: {
    id: string
    name: string
    role: string
    division_id: string | null
  } | null
  proposed_assigned_crew_ids: string[]
  proposed_cancellation: boolean
  rationale: string
  confidence: number | null
  metadata: Record<string, unknown>
  created_by_id: string | null
  created_at: string
  expires_at: string
  decided_by_id: string | null
  decided_at: string | null
  decision_notes: string
}

export interface ProposalCreatePayload {
  work_order: string
  source?: ProposalSource
  proposed_window_start?: string
  proposed_window_end?: string
  proposed_assigned_to?: string | null
  proposed_assigned_crew?: string[]
  proposed_cancellation?: boolean
  rationale?: string
  confidence?: number
  metadata?: Record<string, unknown>
  expires_in_hours?: number
}

export interface ProposalListFilters {
  status?: ProposalStatus
  source?: ProposalSource
  work_order?: string
}

const planningApi = {
  calendar(params: {
    week?: string
    dimension?: PlanningDimension
    division?: string
    user?: string
  } = {}) {
    return apiClient.get<CalendarResponse>('/planning/calendar/', { params })
  },
  availability(params: {
    at?: string
    duration_hours?: number
    division?: string
    priority?: string
    exclude_users?: string
    limit?: number
  } = {}) {
    return apiClient.get<AvailabilityResponse>('/planning/availability/', { params })
  },
  assignableTasks(params: {
    division?: string
    for_user?: string
    limit?: number
  } = {}) {
    return apiClient.get<AssignableTasksResponse>('/planning/assignable-tasks/', { params })
  },
  schedule(workOrderId: string, payload: SchedulePayload, ifMatch: string) {
    return apiClient.patch<ScheduleResponse>(
      `/planning/work-orders/${workOrderId}/schedule/`,
      payload,
      { headers: { 'If-Match': ifMatch } },
    )
  },
  listProposals(filters: ProposalListFilters = {}) {
    return apiClient.get<{ results: PlanningProposal[] }>('/planning/proposals/', {
      params: filters,
    })
  },
  getProposal(id: string) {
    return apiClient.get<PlanningProposal>(`/planning/proposals/${id}/`)
  },
  createProposal(payload: ProposalCreatePayload) {
    return apiClient.post<PlanningProposal>('/planning/proposals/', payload)
  },
  applyProposal(id: string, decisionNotes = '') {
    return apiClient.post<PlanningProposal>(`/planning/proposals/${id}/apply/`, {
      decision_notes: decisionNotes,
    })
  },
  rejectProposal(id: string, decisionNotes = '') {
    return apiClient.post<PlanningProposal>(`/planning/proposals/${id}/reject/`, {
      decision_notes: decisionNotes,
    })
  },
}

export default planningApi
