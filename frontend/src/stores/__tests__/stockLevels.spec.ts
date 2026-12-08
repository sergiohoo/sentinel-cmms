import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import inventoryApi from '@/api/inventory'
import { useStockLevelStore, type StockLevel } from '@/stores/stockLevels'

vi.mock('@/api/inventory', () => ({
  default: {
    listStockLevels: vi.fn(),
    updateReorderConfig: vi.fn(),
  },
}))

const mockedApi = vi.mocked(inventoryApi, true)

function buildLevel(overrides: Partial<StockLevel> = {}): StockLevel {
  return {
    id: 'sl-1',
    spare_part: 'sp-1',
    spare_part_sku: 'SP-001',
    spare_part_name: 'Sello mecánico',
    warehouse: 'wh-1',
    warehouse_name: 'Bodega Central',
    quantity_on_hand: '10.00',
    quantity_reserved: '0.00',
    quantity_available: '10.00',
    min_stock: '0',
    max_stock: '0',
    reorder_point: '0',
    bin_location: null,
    is_below_min: false,
    is_below_reorder: false,
    ...overrides,
  }
}

describe('useStockLevelStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList handles paginated envelope', async () => {
    mockedApi.listStockLevels.mockResolvedValue({
      data: { results: [buildLevel()], count: 1 },
    } as never)
    const store = useStockLevelStore()

    await store.fetchList({ page_size: 50 })

    expect(mockedApi.listStockLevels).toHaveBeenCalledWith({ page_size: 50 })
    expect(store.items).toHaveLength(1)
    expect(store.loading).toBe(false)
  })

  it('fetchList handles array payload', async () => {
    mockedApi.listStockLevels.mockResolvedValue({
      data: [buildLevel(), buildLevel({ id: 'sl-2', spare_part_sku: 'SP-002' })],
    } as never)
    const store = useStockLevelStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('updateReorderConfig replaces the existing level in place', async () => {
    const original = buildLevel()
    const updated = {
      ...original,
      min_stock: '2.00',
      max_stock: '20.00',
      reorder_point: '5.00',
      bin_location: 'A-12',
    }
    mockedApi.updateReorderConfig.mockResolvedValue({ data: updated } as never)
    const store = useStockLevelStore()
    store.items = [original]

    await store.updateReorderConfig(original.id, {
      min_stock: '2.00',
      max_stock: '20.00',
      reorder_point: '5.00',
      bin_location: 'A-12',
    })

    expect(mockedApi.updateReorderConfig).toHaveBeenCalledWith(original.id, {
      min_stock: '2.00',
      max_stock: '20.00',
      reorder_point: '5.00',
      bin_location: 'A-12',
    })
    expect(store.items[0].min_stock).toBe('2.00')
    expect(store.items[0].bin_location).toBe('A-12')
  })

  it('updateReorderConfig propagates backend validation errors', async () => {
    const err = Object.assign(new Error('400'), {
      response: { data: { reorder_point: ['Orden inválido'] } },
    })
    mockedApi.updateReorderConfig.mockRejectedValue(err as never)
    const store = useStockLevelStore()
    store.items = [buildLevel()]

    await expect(
      store.updateReorderConfig('sl-1', {
        min_stock: '10',
        max_stock: '5',
        reorder_point: '8',
      }),
    ).rejects.toBeTruthy()
    expect(store.saving).toBe(false)
  })
})
