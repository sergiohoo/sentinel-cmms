import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import externalProvidersApi, { type ExternalProvider } from '@/api/externalProviders'
import { useExternalProviderStore } from '@/stores/externalProviders'

vi.mock('@/api/externalProviders', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(externalProvidersApi, true)

function buildItem(overrides: Partial<ExternalProvider> = {}): ExternalProvider {
  return {
    id: 'ep-1',
    name: 'Mantenimientos Andinos Ltda',
    specialty: 'Mecánica pesada',
    contact_name: 'Pedro Soto',
    contact_email: 'pedro@example.com',
    contact_phone: '+56 9 5555 5555',
    contract_reference: 'MA-2026-001',
    is_active: true,
    ...overrides,
  }
}

describe('useExternalProviderStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildItem()], count: 1 } } as never)
    const store = useExternalProviderStore()

    await store.fetchList({ include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('fetchList handles array payload', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildItem(), buildItem({ id: 'ep-2', name: 'Locales SpA' })] } as never)
    const store = useExternalProviderStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('createItem prepends result', async () => {
    const created = buildItem({ id: 'ep-new', name: 'Eléctricos del Sur', specialty: 'Eléctrico' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useExternalProviderStore()
    store.items = [buildItem()]

    const result = await store.createItem({
      name: 'Eléctricos del Sur',
      specialty: 'Eléctrico',
      is_active: true,
    })

    expect(mockedApi.create).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateItem replaces the existing item in place', async () => {
    const original = buildItem()
    const updated = { ...original, specialty: 'Mecánica y soldadura' }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = useExternalProviderStore()
    store.items = [original]

    await store.updateItem(original.id, { specialty: 'Mecánica y soldadura' })

    expect(mockedApi.update).toHaveBeenCalledWith(original.id, { specialty: 'Mecánica y soldadura' })
    expect(store.items[0].specialty).toBe('Mecánica y soldadura')
  })

  it('removeItem soft-deactivates locally', async () => {
    const item = buildItem({ is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useExternalProviderStore()
    store.items = [item]

    await store.removeItem(item.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(item.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
