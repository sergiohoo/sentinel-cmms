import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import lubricationApi from '@/api/lubrication'
import { useOilThresholdStore, type OilThreshold } from '@/stores/oilThresholds'

vi.mock('@/api/lubrication', () => ({
  default: {
    listThresholds: vi.fn(),
    createThreshold: vi.fn(),
    updateThreshold: vi.fn(),
    deleteThreshold: vi.fn(),
  },
}))

const mockedApi = vi.mocked(lubricationApi, true)

function buildThreshold(overrides: Partial<OilThreshold> = {}): OilThreshold {
  return {
    id: 'th-1',
    lubricant: 'lub-1',
    lubricant_name: 'Shell Omala S2 G220',
    parameter: 'TAN',
    warning_min: '0.50',
    warning_max: '2.00',
    critical_min: '0.30',
    critical_max: '2.50',
    unit: 'mgKOH/g',
    ...overrides,
  }
}

describe('useOilThresholdStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchByLubricant normalizes paginated payloads', async () => {
    mockedApi.listThresholds.mockResolvedValue({
      data: { results: [buildThreshold()], count: 1 },
    } as never)
    const store = useOilThresholdStore()

    await store.fetchByLubricant('lub-1')

    expect(mockedApi.listThresholds).toHaveBeenCalledWith('lub-1')
    expect(store.items).toHaveLength(1)
  })

  it('fetchByLubricant accepts array payloads (nested endpoint shape)', async () => {
    mockedApi.listThresholds.mockResolvedValue({
      data: [buildThreshold(), buildThreshold({ id: 'th-2', parameter: 'VISCOSITY_40' })],
    } as never)
    const store = useOilThresholdStore()

    await store.fetchByLubricant('lub-1')

    expect(store.items).toHaveLength(2)
  })

  it('createThreshold prepends result', async () => {
    const created = buildThreshold({ id: 'th-new', parameter: 'WATER' })
    mockedApi.createThreshold.mockResolvedValue({ data: created } as never)
    const store = useOilThresholdStore()
    store.items = [buildThreshold()]

    const result = await store.createThreshold('lub-1', {
      parameter: 'WATER',
      warning_max: '0.10',
      critical_max: '0.20',
      unit: '%',
    })

    expect(mockedApi.createThreshold).toHaveBeenCalledWith('lub-1', expect.any(Object))
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateThreshold replaces the existing item in place', async () => {
    const original = buildThreshold()
    const updated = { ...original, warning_max: '2.10' }
    mockedApi.updateThreshold.mockResolvedValue({ data: updated } as never)
    const store = useOilThresholdStore()
    store.items = [original]

    await store.updateThreshold(original.id, { warning_max: '2.10' })

    expect(mockedApi.updateThreshold).toHaveBeenCalledWith(original.id, { warning_max: '2.10' })
    expect(store.items[0].warning_max).toBe('2.10')
  })

  it('removeThreshold drops the item locally', async () => {
    mockedApi.deleteThreshold.mockResolvedValue({ data: null } as never)
    const store = useOilThresholdStore()
    const th = buildThreshold()
    store.items = [th]

    await store.removeThreshold(th.id)

    expect(mockedApi.deleteThreshold).toHaveBeenCalledWith(th.id)
    expect(store.items).toHaveLength(0)
  })
})
