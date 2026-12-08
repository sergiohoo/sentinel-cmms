import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import predictiveApi from '@/api/predictive'
import { useMeasurementPointStore } from '@/stores/measurementPoints'
import type { PredictiveMeasurementPoint } from '@/types/domain'

vi.mock('@/api/predictive', () => ({
  default: {
    listPoints: vi.fn(),
    createPoint: vi.fn(),
    updatePoint: vi.fn(),
    deletePoint: vi.fn(),
  },
}))

const mockedApi = vi.mocked(predictiveApi, true)

function buildPoint(overrides: Partial<PredictiveMeasurementPoint> = {}): PredictiveMeasurementPoint {
  return {
    id: 'mp-1',
    code: 'MP-001',
    name: 'Rodamiento LOA',
    equipment: 'eq-1',
    technique: 'tech-1',
    parameter: 'RMS',
    unit: 'mm/s',
    alarm_type: 'UPPER',
    normal_min: '0',
    normal_max: '2.8',
    warning_value: '4.5',
    critical_value: '7.1',
    is_active: true,
    ...overrides,
  }
}

describe('useMeasurementPointStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchByEquipment normalizes paginated payloads and forwards equipment filter', async () => {
    mockedApi.listPoints.mockResolvedValue({
      data: { results: [buildPoint()], count: 1 },
    } as never)
    const store = useMeasurementPointStore()

    await store.fetchByEquipment('eq-1')

    expect(mockedApi.listPoints).toHaveBeenCalledWith(
      expect.objectContaining({ equipment: 'eq-1' }),
    )
    expect(store.items).toHaveLength(1)
  })

  it('fetchByEquipment accepts array payloads', async () => {
    mockedApi.listPoints.mockResolvedValue({
      data: [buildPoint(), buildPoint({ id: 'mp-2', code: 'MP-002' })],
    } as never)
    const store = useMeasurementPointStore()

    await store.fetchByEquipment('eq-1')

    expect(store.items).toHaveLength(2)
  })

  it('createPoint prepends result', async () => {
    const created = buildPoint({ id: 'mp-new', code: 'MP-NEW' })
    mockedApi.createPoint.mockResolvedValue({ data: created } as never)
    const store = useMeasurementPointStore()
    store.items = [buildPoint()]

    const result = await store.createPoint({
      equipment: 'eq-1',
      technique: 'tech-1',
      code: 'MP-NEW',
      name: 'new',
      alarm_type: 'UPPER',
    })

    expect(mockedApi.createPoint).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updatePoint replaces the existing item in place', async () => {
    const original = buildPoint()
    const updated = { ...original, warning_value: '5.0' }
    mockedApi.updatePoint.mockResolvedValue({ data: updated } as never)
    const store = useMeasurementPointStore()
    store.items = [original]

    await store.updatePoint(original.id as string, { warning_value: '5.0' })

    expect(mockedApi.updatePoint).toHaveBeenCalledWith(original.id, { warning_value: '5.0' })
    expect(store.items[0].warning_value).toBe('5.0')
  })

  it('removePoint drops the item locally', async () => {
    mockedApi.deletePoint.mockResolvedValue({ data: null } as never)
    const store = useMeasurementPointStore()
    const p = buildPoint()
    store.items = [p]

    await store.removePoint(p.id as string)

    expect(mockedApi.deletePoint).toHaveBeenCalledWith(p.id)
    expect(store.items).toHaveLength(0)
  })
})
