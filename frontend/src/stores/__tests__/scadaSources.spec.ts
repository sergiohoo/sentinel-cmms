import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import scadaSourcesApi from '@/api/scadaSources'
import type { ScadaSourceSystem } from '@/types/domain'
import { useScadaSourceStore } from '@/stores/scadaSources'

vi.mock('@/api/scadaSources', () => ({
  default: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(scadaSourcesApi, true)

function build(overrides: Partial<ScadaSourceSystem> = {}): ScadaSourceSystem {
  return {
    id: 's-1',
    code: 'METSO_IC50',
    name: 'Metso IC50',
    vendor: 'Metso',
    protocol: 'OPC_UA',
    host: '10.0.0.1',
    input_port: 4840,
    output_port: 4841,
    is_active: true,
    ...overrides,
  }
}

describe('useScadaSourceStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles array payload', async () => {
    mockedApi.list.mockResolvedValue({ data: [build(), build({ id: 's-2', code: 'ABB_800XA' })] } as never)
    const store = useScadaSourceStore()
    await store.fetchList()
    expect(store.items).toHaveLength(2)
  })

  it('updateItem replaces existing entry', async () => {
    const original = build()
    const updated = { ...original, name: 'Metso IC50 Updated' }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = useScadaSourceStore()
    store.items = [original]

    await store.updateItem(original.id, { name: 'Metso IC50 Updated' })

    expect(store.items[0].name).toBe('Metso IC50 Updated')
  })
})
