import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import shiftsApi, { type Shift } from '@/api/shifts'
import { useShiftStore } from '@/stores/shifts'

vi.mock('@/api/shifts', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(shiftsApi, true)

function buildShift(overrides: Partial<Shift> = {}): Shift {
  return {
    id: 'shift-1',
    name: 'Turno Día',
    division: 'div-1',
    division_name: 'Planta Principal',
    start_time: '07:00',
    end_time: '19:00',
    days_on: 7,
    days_off: 7,
    is_active: true,
    ...overrides,
  }
}

describe('useShiftStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildShift()], count: 1 } } as never)
    const store = useShiftStore()

    await store.fetchList({ include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('fetchList handles array payload', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildShift(), buildShift({ id: 'shift-2', name: 'Noche' })] } as never)
    const store = useShiftStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('createShift prepends result', async () => {
    const created = buildShift({ id: 'shift-new', name: 'Nuevo' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useShiftStore()
    store.items = [buildShift()]

    const result = await store.createShift({
      name: 'Nuevo', division: 'div-1',
      start_time: '07:00', end_time: '19:00',
      days_on: 7, days_off: 7,
    })

    expect(mockedApi.create).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateShift replaces the existing item in place', async () => {
    const original = buildShift({ days_on: 7 })
    const updated = { ...original, days_on: 14 }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = useShiftStore()
    store.items = [original]

    await store.updateShift(original.id, { days_on: 14 })

    expect(mockedApi.update).toHaveBeenCalledWith(original.id, { days_on: 14 })
    expect(store.items[0].days_on).toBe(14)
  })

  it('removeShift soft-deactivates locally', async () => {
    const shift = buildShift({ is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useShiftStore()
    store.items = [shift]

    await store.removeShift(shift.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(shift.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
