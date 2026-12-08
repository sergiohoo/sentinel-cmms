import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import planningApi, {
  type CalendarResponse,
  type PlanningProposal,
} from '@/api/planning'
import { usePlanningStore } from '@/stores/planning'

vi.mock('@/api/planning', () => ({
  default: {
    calendar: vi.fn(),
    availability: vi.fn(),
    assignableTasks: vi.fn(),
    schedule: vi.fn(),
    listProposals: vi.fn(),
    getProposal: vi.fn(),
    createProposal: vi.fn(),
    applyProposal: vi.fn(),
    rejectProposal: vi.fn(),
  },
}))

const mocked = vi.mocked(planningApi, true)

function buildCalendar(overrides: Partial<CalendarResponse> = {}): CalendarResponse {
  return {
    week_start: '2026-04-27',
    week_end: '2026-05-03',
    dimension: 'people',
    rows: [
      {
        id: 'user-1',
        kind: 'user',
        label: 'Juan Caro',
        sublabel: 'TECHNICIAN · Coyhaique',
        role: 'TECHNICIAN',
        division: { id: 'div-1', name: 'Coyhaique', code: 'COY' },
        daily_load: [
          { date: '2026-04-27', assigned_hours: 4, capacity_hours: 8, load_pct: 50 },
        ],
        tasks: [],
      },
    ],
    unassigned_tasks: [],
    truncated: false,
    ...overrides,
  }
}

function buildProposal(overrides: Partial<PlanningProposal> = {}): PlanningProposal {
  return {
    id: 'p-1',
    work_order: {
      id: 'wo-1', number: 'WO-001', title: 'Test', priority: 'HIGH',
      status: 'SCHEDULED', division_id: 'div-1', updated_at: '2026-04-29T10:00:00Z',
    },
    source: 'AI_ASSISTANT',
    status: 'PENDING',
    proposed_window_start: null,
    proposed_window_end: null,
    proposed_assigned_to: null,
    proposed_assigned_crew_ids: [],
    proposed_cancellation: false,
    rationale: 'AI rec',
    confidence: 0.9,
    metadata: {},
    created_by_id: null,
    created_at: '2026-04-29T10:00:00Z',
    expires_at: '2026-04-30T10:00:00Z',
    decided_by_id: null,
    decided_at: null,
    decision_notes: '',
    ...overrides,
  }
}

describe('usePlanningStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('loadCalendar populates rows + week range', async () => {
    mocked.calendar.mockResolvedValue({ data: buildCalendar() } as never)
    const store = usePlanningStore()
    await store.loadCalendar()
    expect(store.weekStart).toBe('2026-04-27')
    expect(store.rows).toHaveLength(1)
    expect(store.rows[0].label).toBe('Juan Caro')
    expect(store.dimension).toBe('people')
  })

  it('loadCalendar surfaces error and sets lastError', async () => {
    mocked.calendar.mockRejectedValue(new Error('boom'))
    const store = usePlanningStore()
    await expect(store.loadCalendar()).rejects.toThrow('boom')
    expect(store.lastError).toBe('boom')
    expect(store.loading).toBe(false)
  })

  it('loadAvailability stores candidates', async () => {
    mocked.availability.mockResolvedValue({
      data: {
        at: '2026-04-29T14:00:00Z',
        duration_hours: 2,
        candidates: [
          {
            user_id: 'u-1', name: 'Juan', role: 'TECHNICIAN',
            division: { id: 'd-1', name: 'COY', code: 'COY' },
            next_available: '2026-04-29T14:00:00Z',
            free_until: '2026-04-29T18:00:00Z',
            free_window_hours: 4, load_today_pct: 25, load_week_pct: 60,
            same_division: true, score: 0.92, reasons: ['Disponible inmediatamente'],
          },
        ],
        total_evaluated: 1,
      },
    } as never)
    const store = usePlanningStore()
    await store.loadAvailability({ at: '2026-04-29T14:00:00Z', durationHours: 2 })
    expect(store.candidates).toHaveLength(1)
    expect(store.candidates[0].score).toBe(0.92)
  })

  it('applyProposal swaps the row with the API response', async () => {
    const store = usePlanningStore()
    store.pendingProposals = [buildProposal()]
    const approved = buildProposal({ status: 'APPROVED' })
    mocked.applyProposal.mockResolvedValue({ data: approved } as never)
    const out = await store.applyProposal('p-1', 'OK')
    expect(out.status).toBe('APPROVED')
    expect(store.pendingProposals[0].status).toBe('APPROVED')
  })

  it('rejectProposal updates the row in place', async () => {
    const store = usePlanningStore()
    store.pendingProposals = [buildProposal()]
    const rejected = buildProposal({ status: 'REJECTED' })
    mocked.rejectProposal.mockResolvedValue({ data: rejected } as never)
    await store.rejectProposal('p-1', 'no procede')
    expect(store.pendingProposals[0].status).toBe('REJECTED')
  })

  it('scheduleWO forwards If-Match and returns the response', async () => {
    const store = usePlanningStore()
    mocked.schedule.mockResolvedValue({
      data: {
        id: 'wo-1', number: 'WO-001',
        window_start: '2026-04-29T08:00:00Z',
        window_end: '2026-04-29T12:00:00Z',
        assigned_to_id: 'u-1', assigned_crew_ids: [],
        updated_at: '2026-04-29T08:30:00Z',
        notifications_sent: 1,
        change_summary: {
          previous_assigned_to_id: null, new_assigned_to_id: 'u-1',
          window_changed: true, crew_changed: false,
        },
      },
    } as never)
    const result = await store.scheduleWO('wo-1', { reason: 'x' }, 'etag-123')
    expect(result.notifications_sent).toBe(1)
    expect(mocked.schedule).toHaveBeenCalledWith('wo-1', { reason: 'x' }, 'etag-123')
  })

  it('week navigation moves Monday forward and backward', () => {
    const store = usePlanningStore()
    store.weekStart = '2026-04-27'
    store.nextWeek()
    expect(store.weekStart).toBe('2026-05-04')
    store.previousWeek()
    expect(store.weekStart).toBe('2026-04-27')
  })
})
