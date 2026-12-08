import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import historyApi, {
  type ChecklistResponseHistoryItem,
  type PredictiveRouteExecutionItem,
  type WorkOrderStatusLogItem,
} from '@/api/history'
import { useHistoryStore } from '@/stores/history'

vi.mock('@/api/history', () => ({
  default: {
    listChecklistResponses: vi.fn(),
    listStatusLogs: vi.fn(),
    listRouteExecutions: vi.fn(),
  },
}))

const mockedApi = vi.mocked(historyApi, true)

function buildChecklistItem(overrides: Partial<ChecklistResponseHistoryItem> = {}): ChecklistResponseHistoryItem {
  return {
    id: 'cr-1',
    work_order: 'wo-1',
    wo_number: 'WO-2026-000001',
    equipment_id: 'eq-1',
    equipment_code: 'CHP-001',
    equipment_name: 'Chancador',
    template: { id: 't-1', description: 'Inspección', step_type: 'CHECK', order: 1 },
    value_check: true,
    value_numeric: null,
    value_text: null,
    value_photo: null,
    is_within_spec: true,
    completed_by: 'user-1',
    completed_by_name: 'Juan Pérez',
    completed_at: '2026-04-20T10:00:00Z',
    notes: null,
    generated_work_order: null,
    generated_wo_number: null,
    started_at: null,
    duration_minutes: null,
    ...overrides,
  }
}

function buildStatusLog(overrides: Partial<WorkOrderStatusLogItem> = {}): WorkOrderStatusLogItem {
  return {
    id: 'log-1',
    work_order: 'wo-1',
    wo_number: 'WO-2026-000001',
    equipment_code: 'CHP-001',
    from_status: 'PLANNED',
    to_status: 'SCHEDULED',
    changed_by: 'user-1',
    changed_by_name: 'Juan Pérez',
    changed_at: '2026-04-20T10:00:00Z',
    reason: null,
    ...overrides,
  }
}

function buildRouteExecution(overrides: Partial<PredictiveRouteExecutionItem> = {}): PredictiveRouteExecutionItem {
  return {
    id: 'exe-1',
    route: 'rt-1',
    route_code: 'RT-VIB-01',
    route_name: 'Vibración rodaje',
    division_id: 'div-1',
    division_name: 'Planta',
    executed_by: 'user-1',
    executed_by_name: 'Juan Pérez',
    started_at: '2026-04-20T08:00:00Z',
    completed_at: '2026-04-20T09:30:00Z',
    status: 'COMPLETED',
    points_measured: 3,
    points_total: 3,
    observations: null,
    readings_summary: [
      {
        id: 'r-1', point_id: 'p-1', point_code: 'MP-001', point_name: 'RDE',
        parameter: 'RMS', unit: 'mm/s', alarm_type: 'UPPER',
        value: 3.2, secondary_value: null, condition: 'NORMAL',
        reading_date: '2026-04-20T08:10:00Z',
      },
    ],
    ...overrides,
  }
}

describe('useHistoryStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchChecklistResponses populates items and total from envelope', async () => {
    mockedApi.listChecklistResponses.mockResolvedValue({
      data: { results: [buildChecklistItem()], count: 42 },
    } as never)
    const store = useHistoryStore()

    await store.fetchChecklistResponses({ equipment: 'eq-1' })

    expect(mockedApi.listChecklistResponses).toHaveBeenCalledWith({ equipment: 'eq-1' })
    expect(store.checklistResponses).toHaveLength(1)
    expect(store.totalChecklistResponses).toBe(42)
  })

  it('fetchChecklistResponses handles array payload', async () => {
    mockedApi.listChecklistResponses.mockResolvedValue({
      data: [buildChecklistItem(), buildChecklistItem({ id: 'cr-2' })],
    } as never)
    const store = useHistoryStore()

    await store.fetchChecklistResponses()

    expect(store.checklistResponses).toHaveLength(2)
    expect(store.totalChecklistResponses).toBe(2)
  })

  it('fetchStatusLogs stores the list', async () => {
    mockedApi.listStatusLogs.mockResolvedValue({
      data: { results: [buildStatusLog()], count: 1 },
    } as never)
    const store = useHistoryStore()

    const result = await store.fetchStatusLogs({ work_order: 'wo-1' })

    expect(mockedApi.listStatusLogs).toHaveBeenCalledWith({ work_order: 'wo-1' })
    expect(result).toHaveLength(1)
    expect(store.statusLogs[0].wo_number).toBe('WO-2026-000001')
  })

  it('fetchRouteExecutions exposes alarm_type from readings_summary', async () => {
    mockedApi.listRouteExecutions.mockResolvedValue({
      data: { results: [buildRouteExecution()], count: 1 },
    } as never)
    const store = useHistoryStore()

    await store.fetchRouteExecutions({ status: 'COMPLETED' })

    expect(mockedApi.listRouteExecutions).toHaveBeenCalledWith({ status: 'COMPLETED' })
    expect(store.routeExecutions).toHaveLength(1)
    expect(store.routeExecutions[0].readings_summary[0].alarm_type).toBe('UPPER')
    expect(store.totalRouteExecutions).toBe(1)
  })

  it('loading flag toggles around fetch', async () => {
    let resolver: (value: unknown) => void = () => {}
    const pending = new Promise((r) => { resolver = r })
    mockedApi.listChecklistResponses.mockReturnValue(pending as never)
    const store = useHistoryStore()

    const promise = store.fetchChecklistResponses()
    expect(store.loading).toBe(true)

    resolver({ data: { results: [], count: 0 } })
    await promise
    expect(store.loading).toBe(false)
  })
})
