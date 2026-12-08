import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import predictiveApi from '@/api/predictive'
import { useScadaAlarmStore } from '@/stores/scadaAlarms'
import type { ScadaAlarmConfig } from '@/types/domain'

vi.mock('@/api/predictive', () => ({
  default: {
    listScadaAlarms: vi.fn(),
    createScadaAlarm: vi.fn(),
    updateScadaAlarm: vi.fn(),
    deleteScadaAlarm: vi.fn(),
  },
}))

const mockedApi = vi.mocked(predictiveApi, true)

function buildAlarm(overrides: Partial<ScadaAlarmConfig> = {}): ScadaAlarmConfig {
  return {
    id: 'sa-1',
    equipment: 'eq-1',
    scada_tag: 'tag-1',
    parameter: 'oil_temp',
    description: 'Temperatura aceite',
    alarm_type: 'HIGH',
    alarm_value: '70',
    trip_value: '85',
    unit: '°C',
    is_active: true,
    ...overrides,
  }
}

describe('useScadaAlarmStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchByEquipment normalizes paginated payloads and forwards filter', async () => {
    mockedApi.listScadaAlarms.mockResolvedValue({
      data: { results: [buildAlarm()], count: 1 },
    } as never)
    const store = useScadaAlarmStore()

    await store.fetchByEquipment('eq-1')

    expect(mockedApi.listScadaAlarms).toHaveBeenCalledWith(
      expect.objectContaining({ equipment: 'eq-1' }),
    )
    expect(store.items).toHaveLength(1)
  })

  it('fetchByEquipment accepts array payloads', async () => {
    mockedApi.listScadaAlarms.mockResolvedValue({
      data: [buildAlarm(), buildAlarm({ id: 'sa-2', parameter: 'oil_pressure' })],
    } as never)
    const store = useScadaAlarmStore()

    await store.fetchByEquipment('eq-1')

    expect(store.items).toHaveLength(2)
  })

  it('createAlarm prepends result', async () => {
    const created = buildAlarm({ id: 'sa-new', parameter: 'vibration_axial' })
    mockedApi.createScadaAlarm.mockResolvedValue({ data: created } as never)
    const store = useScadaAlarmStore()
    store.items = [buildAlarm()]

    const result = await store.createAlarm({
      scada_tag: 'tag-2',
      description: 'Vib axial',
      alarm_type: 'HIGH',
      alarm_value: 4.5,
    })

    expect(mockedApi.createScadaAlarm).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateAlarm replaces the existing item in place', async () => {
    const original = buildAlarm()
    const updated = { ...original, trip_value: '90' }
    mockedApi.updateScadaAlarm.mockResolvedValue({ data: updated } as never)
    const store = useScadaAlarmStore()
    store.items = [original]

    await store.updateAlarm(original.id, { trip_value: '90' })

    expect(mockedApi.updateScadaAlarm).toHaveBeenCalledWith(original.id, { trip_value: '90' })
    expect(store.items[0].trip_value).toBe('90')
  })

  it('removeAlarm drops the item locally', async () => {
    mockedApi.deleteScadaAlarm.mockResolvedValue({ data: null } as never)
    const store = useScadaAlarmStore()
    const a = buildAlarm()
    store.items = [a]

    await store.removeAlarm(a.id)

    expect(mockedApi.deleteScadaAlarm).toHaveBeenCalledWith(a.id)
    expect(store.items).toHaveLength(0)
  })
})
