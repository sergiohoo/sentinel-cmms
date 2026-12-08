import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import scadaApi, { type ScadaReading } from '@/api/scada'
import { useScadaReadingsStore } from '@/stores/scadaReadings'

vi.mock('@/api/scada', () => ({
  default: {
    list: vi.fn(),
  },
}))

const mockedApi = vi.mocked(scadaApi, true)

function buildReading(overrides: Partial<ScadaReading> = {}): ScadaReading {
  return {
    id: 'r-1',
    equipment: 'eq-1',
    equipment_code: 'CH-001',
    equipment_name: 'Chancador',
    tag_name: 'VIB_RMS',
    value: '12.000',
    unit: 'mm/s',
    timestamp: '2026-04-20T10:00:00Z',
    alarm_triggered: null,
    severity: null,
    source: 'REST',
    ...overrides,
  }
}

describe('useScadaReadingsStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchByEquipment normalizes array payloads and forwards params', async () => {
    mockedApi.list.mockResolvedValue({
      data: [buildReading(), buildReading({ id: 'r-2', tag_name: 'TEMP' })],
    } as never)
    const store = useScadaReadingsStore()

    await store.fetchByEquipment('eq-1', 'VIB_RMS', 50)

    expect(mockedApi.list).toHaveBeenCalledWith({
      equipment: 'eq-1',
      tag: 'VIB_RMS',
      limit: 50,
    })
    expect(store.items).toHaveLength(2)
    expect(store.lastFetchedEquipment).toBe('eq-1')
    expect(store.lastFetchedTag).toBe('VIB_RMS')
  })

  it('fetchByEquipment accepts paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({
      data: { results: [buildReading()], count: 1 },
    } as never)
    const store = useScadaReadingsStore()

    await store.fetchByEquipment('eq-1')

    expect(store.items).toHaveLength(1)
  })

  it('byTag groups readings by tag_name', async () => {
    mockedApi.list.mockResolvedValue({
      data: [
        buildReading({ id: 'a', tag_name: 'VIB' }),
        buildReading({ id: 'b', tag_name: 'VIB' }),
        buildReading({ id: 'c', tag_name: 'TEMP' }),
      ],
    } as never)
    const store = useScadaReadingsStore()
    await store.fetchByEquipment('eq-1')

    expect(Object.keys(store.byTag).sort()).toEqual(['TEMP', 'VIB'])
    expect(store.byTag.VIB).toHaveLength(2)
    expect(store.byTag.TEMP).toHaveLength(1)
  })

  it('reset clears state', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildReading()] } as never)
    const store = useScadaReadingsStore()
    await store.fetchByEquipment('eq-1')

    expect(store.items).toHaveLength(1)
    store.reset()
    expect(store.items).toHaveLength(0)
    expect(store.lastFetchedEquipment).toBeNull()
  })

  it('empty state does not crash', async () => {
    mockedApi.list.mockResolvedValue({ data: null } as never)
    const store = useScadaReadingsStore()
    await store.fetchByEquipment('eq-1')
    expect(store.items).toEqual([])
  })
})
