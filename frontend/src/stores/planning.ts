import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import planningApi, {
  type AvailabilityCandidate,
  type CalendarResponse,
  type PlanningDimension,
  type PlanningProposal,
  type PlanningRow,
  type PlanningTask,
  type ProposalCreatePayload,
  type ProposalListFilters,
  type SchedulePayload,
} from '@/api/planning'

function parseLocalDate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, (m || 1) - 1, d || 1)
}

function formatLocalDate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function isoMondayOf(input: Date | string): string {
  const d = typeof input === 'string'
    ? parseLocalDate(input)
    : new Date(input.getFullYear(), input.getMonth(), input.getDate())
  const day = (d.getDay() + 6) % 7 // Monday = 0
  d.setDate(d.getDate() - day)
  return formatLocalDate(d)
}

export const usePlanningStore = defineStore('planning', () => {
  // Calendar state
  const weekStart = ref<string>(isoMondayOf(new Date()))
  const dimension = ref<PlanningDimension>('people')
  const filterDivision = ref<string | null>(null)
  const rows = ref<PlanningRow[]>([])
  const unassignedTasks = ref<PlanningTask[]>([])
  const truncated = ref(false)
  const loading = ref(false)
  const saving = ref(false)
  const lastError = ref<string | null>(null)

  // Availability state
  const candidates = ref<AvailabilityCandidate[]>([])
  const availabilityTotal = ref(0)
  const availabilityLoading = ref(false)

  // Assignable tasks
  const assignableTasks = ref<PlanningTask[]>([])

  // Proposals
  const pendingProposals = ref<PlanningProposal[]>([])
  const proposalsLoading = ref(false)

  const pendingProposalsCount = computed(() =>
    pendingProposals.value.filter(p => p.status === 'PENDING').length,
  )

  function applyCalendar(payload: CalendarResponse) {
    weekStart.value = payload.week_start
    dimension.value = payload.dimension
    rows.value = payload.rows
    unassignedTasks.value = payload.unassigned_tasks
    truncated.value = payload.truncated
  }

  async function loadCalendar(opts: {
    week?: string
    dimension?: PlanningDimension
    division?: string | null
    user?: string
  } = {}) {
    loading.value = true
    lastError.value = null
    try {
      const { data } = await planningApi.calendar({
        week: opts.week ?? weekStart.value,
        dimension: opts.dimension ?? dimension.value,
        division: opts.division ?? filterDivision.value ?? undefined,
        user: opts.user,
      })
      applyCalendar(data)
      return data
    } catch (err) {
      lastError.value = (err as Error)?.message || 'failed-to-load-calendar'
      throw err
    } finally {
      loading.value = false
    }
  }

  async function loadAvailability(opts: {
    at?: string
    durationHours?: number
    division?: string | null
    excludeUsers?: string[]
    limit?: number
  } = {}) {
    availabilityLoading.value = true
    try {
      const { data } = await planningApi.availability({
        at: opts.at,
        duration_hours: opts.durationHours,
        division: opts.division ?? undefined,
        exclude_users: opts.excludeUsers?.join(','),
        limit: opts.limit,
      })
      candidates.value = data.candidates
      availabilityTotal.value = data.total_evaluated
      return data
    } finally {
      availabilityLoading.value = false
    }
  }

  async function loadAssignableTasks(opts: {
    division?: string | null
    forUser?: string
    limit?: number
  } = {}) {
    const { data } = await planningApi.assignableTasks({
      division: opts.division ?? undefined,
      for_user: opts.forUser,
      limit: opts.limit,
    })
    assignableTasks.value = data.tasks
    return data.tasks
  }

  async function scheduleWO(workOrderId: string, payload: SchedulePayload,
                             ifMatch: string) {
    saving.value = true
    try {
      const { data } = await planningApi.schedule(workOrderId, payload, ifMatch)
      return data
    } finally {
      saving.value = false
    }
  }

  async function loadProposals(filters: ProposalListFilters = { status: 'PENDING' }) {
    proposalsLoading.value = true
    try {
      const { data } = await planningApi.listProposals(filters)
      pendingProposals.value = data.results
      return data.results
    } finally {
      proposalsLoading.value = false
    }
  }

  async function createProposal(payload: ProposalCreatePayload) {
    saving.value = true
    try {
      const { data } = await planningApi.createProposal(payload)
      pendingProposals.value = [data, ...pendingProposals.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function applyProposal(id: string, decisionNotes = '') {
    saving.value = true
    try {
      const { data } = await planningApi.applyProposal(id, decisionNotes)
      const idx = pendingProposals.value.findIndex(p => p.id === id)
      if (idx >= 0) pendingProposals.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function rejectProposal(id: string, decisionNotes = '') {
    saving.value = true
    try {
      const { data } = await planningApi.rejectProposal(id, decisionNotes)
      const idx = pendingProposals.value.findIndex(p => p.id === id)
      if (idx >= 0) pendingProposals.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  function nextWeek() {
    const d = parseLocalDate(weekStart.value)
    d.setDate(d.getDate() + 7)
    weekStart.value = isoMondayOf(d)
  }

  function previousWeek() {
    const d = parseLocalDate(weekStart.value)
    d.setDate(d.getDate() - 7)
    weekStart.value = isoMondayOf(d)
  }

  function jumpToToday() {
    weekStart.value = isoMondayOf(new Date())
  }

  return {
    // state
    weekStart, dimension, filterDivision, rows, unassignedTasks, truncated,
    loading, saving, lastError,
    candidates, availabilityTotal, availabilityLoading,
    assignableTasks,
    pendingProposals, proposalsLoading, pendingProposalsCount,
    // actions
    loadCalendar, loadAvailability, loadAssignableTasks,
    scheduleWO,
    loadProposals, createProposal, applyProposal, rejectProposal,
    nextWeek, previousWeek, jumpToToday,
  }
})
