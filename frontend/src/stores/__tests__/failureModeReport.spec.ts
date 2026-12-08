import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import reportsApi, { type FailureModeReport } from '@/api/reports'
import { useFailureModeReportStore } from '@/stores/failureModeReport'

vi.mock('@/api/reports', () => ({
  default: {
    failureModes: vi.fn(),
  },
}))

const mockedApi = vi.mocked(reportsApi, true)

function buildReport(overrides: Partial<FailureModeReport> = {}): FailureModeReport {
  return {
    period_days: 30,
    since: '2026-03-21T00:00:00Z',
    total_corrective_wos: 5,
    classified_count: 4,
    unclassified_count: 1,
    top_failure_modes: [
      {
        failure_code_id: 'fc-1',
        code: 'FM-HYD-01',
        description: 'Fuga hidráulica',
        category: 'MECHANICAL',
        count: 3,
        share_pct: 75,
        mttr_hours: 3.0,
      },
    ],
    by_equipment: [
      {
        equipment_id: 'eq-1',
        code: 'CHP-001',
        name: 'Chancador primario',
        wo_count: 3,
        mtbf_hours: 240,
        top_mode_code: 'FM-HYD-01',
        top_mode_description: 'Fuga hidráulica',
      },
    ],
    by_category: { MECHANICAL: 3, ELECTRICAL: 1 },
    filters: { division_id: null, equipment_id: null },
    ...overrides,
  }
}

describe('useFailureModeReportStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetch populates data from the API', async () => {
    const report = buildReport()
    mockedApi.failureModes.mockResolvedValue({ data: report } as never)
    const store = useFailureModeReportStore()

    await store.fetch({ period: 30 })

    expect(mockedApi.failureModes).toHaveBeenCalledWith({ period: 30 })
    expect(store.data).toEqual(report)
    expect(store.loading).toBe(false)
    expect(store.error).toBeNull()
  })

  it('passes equipment and division filters through to the API call', async () => {
    mockedApi.failureModes.mockResolvedValue({ data: buildReport() } as never)
    const store = useFailureModeReportStore()

    await store.fetch({ period: 7, division: 'div-1', equipment: 'eq-9' })

    expect(mockedApi.failureModes).toHaveBeenCalledWith({
      period: 7,
      division: 'div-1',
      equipment: 'eq-9',
    })
  })

  it('records the error message when the API call fails', async () => {
    mockedApi.failureModes.mockRejectedValue(new Error('boom') as never)
    const store = useFailureModeReportStore()

    await expect(store.fetch()).rejects.toThrow('boom')
    expect(store.error).toBe('boom')
    expect(store.loading).toBe(false)
  })
})
