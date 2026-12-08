import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import unitsOfMeasureApi from '@/api/unitsOfMeasure'
import type { UnitOfMeasure } from '@/types/domain'
import { useUnitOfMeasureStore } from '@/stores/unitsOfMeasure'

vi.mock('@/api/unitsOfMeasure', () => ({
  default: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(unitsOfMeasureApi, true)

function build(overrides: Partial<UnitOfMeasure> = {}): UnitOfMeasure {
  return {
    id: 'u-1',
    code: 'deg_c',
    symbol: '°C',
    name: 'Celsius',
    category: 'TEMPERATURE',
    is_active: true,
    ...overrides,
  }
}

describe('useUnitOfMeasureStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList unwraps paginated payload', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [build()], count: 1 } } as never)
    const store = useUnitOfMeasureStore()
    await store.fetchList({ include_inactive: 'true' })
    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('createItem prepends result', async () => {
    const created = build({ id: 'u-new', code: 'bar', symbol: 'bar', category: 'PRESSURE' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useUnitOfMeasureStore()
    store.items = [build()]

    const result = await store.createItem({ code: 'bar', symbol: 'bar', name: 'Bar', category: 'PRESSURE' })

    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('removeItem soft-deactivates locally', async () => {
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useUnitOfMeasureStore()
    const item = build({ is_active: true })
    store.items = [item]

    await store.removeItem(item.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(item.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
