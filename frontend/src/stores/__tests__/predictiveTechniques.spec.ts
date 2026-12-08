import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import predictiveTechniquesApi, { type PredictiveTechnique } from '@/api/predictiveTechniques'
import { usePredictiveTechniqueStore } from '@/stores/predictiveTechniques'

vi.mock('@/api/predictiveTechniques', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(predictiveTechniquesApi, true)

function buildItem(overrides: Partial<PredictiveTechnique> = {}): PredictiveTechnique {
  return {
    id: 'pt-1',
    code: 'VIB',
    name: 'Análisis de vibración',
    description: '',
    standard_reference: 'ISO 10816-3',
    required_equipment: '',
    required_certification: '',
    is_active: true,
    ...overrides,
  }
}

describe('usePredictiveTechniqueStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildItem()], count: 1 } } as never)
    const store = usePredictiveTechniqueStore()

    await store.fetchList({ include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('fetchList handles array payload', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildItem(), buildItem({ id: 'pt-2', code: 'TERM' })] } as never)
    const store = usePredictiveTechniqueStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('createItem prepends result', async () => {
    const created = buildItem({ id: 'pt-new', code: 'ULT', name: 'Ultrasonido' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = usePredictiveTechniqueStore()
    store.items = [buildItem()]

    const result = await store.createItem({ code: 'ULT', name: 'Ultrasonido', is_active: true })

    expect(mockedApi.create).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateItem replaces the existing item in place', async () => {
    const original = buildItem()
    const updated = { ...original, name: 'Vibración mecánica' }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = usePredictiveTechniqueStore()
    store.items = [original]

    await store.updateItem(original.id, { name: 'Vibración mecánica' })

    expect(mockedApi.update).toHaveBeenCalledWith(original.id, { name: 'Vibración mecánica' })
    expect(store.items[0].name).toBe('Vibración mecánica')
  })

  it('removeItem soft-deactivates locally', async () => {
    const item = buildItem({ is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = usePredictiveTechniqueStore()
    store.items = [item]

    await store.removeItem(item.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(item.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
