import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import systemCategoriesApi, { type SystemCategory } from '@/api/systemCategories'
import { useSystemCategoryStore } from '@/stores/systemCategories'

vi.mock('@/api/systemCategories', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(systemCategoriesApi, true)

function buildItem(overrides: Partial<SystemCategory> = {}): SystemCategory {
  return {
    id: 'sc-1',
    code: 'ELE',
    name: 'Sistema eléctrico',
    is_active: true,
    ...overrides,
  }
}

describe('useSystemCategoryStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildItem()], count: 1 } } as never)
    const store = useSystemCategoryStore()

    await store.fetchList({ include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('fetchList handles array payload', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildItem(), buildItem({ id: 'sc-2', code: 'HID' })] } as never)
    const store = useSystemCategoryStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('createItem prepends result', async () => {
    const created = buildItem({ id: 'sc-new', code: 'NEU', name: 'Neumático' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useSystemCategoryStore()
    store.items = [buildItem()]

    const result = await store.createItem({ code: 'NEU', name: 'Neumático', is_active: true })

    expect(mockedApi.create).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateItem replaces the existing item in place', async () => {
    const original = buildItem()
    const updated = { ...original, name: 'Sistema eléctrico mayor' }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = useSystemCategoryStore()
    store.items = [original]

    await store.updateItem(original.id, { name: 'Sistema eléctrico mayor' })

    expect(mockedApi.update).toHaveBeenCalledWith(original.id, { name: 'Sistema eléctrico mayor' })
    expect(store.items[0].name).toBe('Sistema eléctrico mayor')
  })

  it('removeItem soft-deactivates locally', async () => {
    const item = buildItem({ is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useSystemCategoryStore()
    store.items = [item]

    await store.removeItem(item.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(item.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
