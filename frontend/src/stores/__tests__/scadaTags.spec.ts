import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import scadaTagsApi from '@/api/scadaTags'
import type { ScadaTag } from '@/types/domain'
import { useScadaTagStore } from '@/stores/scadaTags'

vi.mock('@/api/scadaTags', () => ({
  default: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(scadaTagsApi, true)

function build(overrides: Partial<ScadaTag> = {}): ScadaTag {
  return {
    id: 't-1',
    equipment: 'eq-1',
    source_system: 's-1',
    tag_name: 'oil_temp',
    measurement_type: 'TEMPERATURE',
    is_active: true,
    ...overrides,
  }
}

describe('useScadaTagStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchByEquipment forwards filter', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [build()], count: 1 } } as never)
    const store = useScadaTagStore()

    await store.fetchByEquipment('eq-42', { include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith(
      expect.objectContaining({ equipment: 'eq-42', include_inactive: 'true' }),
    )
    expect(store.items).toHaveLength(1)
  })

  it('createItem prepends result', async () => {
    const created = build({ id: 't-new', tag_name: 'oil_pressure' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useScadaTagStore()
    store.items = [build()]

    const result = await store.createItem({
      equipment: 'eq-1', source_system: 's-1', tag_name: 'oil_pressure',
      measurement_type: 'PRESSURE', is_active: true,
    })

    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })
})
