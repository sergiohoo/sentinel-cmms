import { defineStore } from 'pinia'
import { ref } from 'vue'

import inventoryApi from '@/api/inventory'

export interface StockLevel {
  id: string
  spare_part: string
  spare_part_sku: string
  spare_part_name: string
  warehouse: string
  warehouse_name: string
  quantity_on_hand: string
  quantity_reserved: string
  quantity_available: string
  min_stock: string
  max_stock: string
  reorder_point: string
  bin_location: string | null
  is_below_min: boolean
  is_below_reorder: boolean
}

export interface ReorderConfigPayload {
  min_stock: string | number
  max_stock: string | number
  reorder_point: string | number
  bin_location?: string | null
}

function unwrapList(data: unknown): StockLevel[] {
  if (Array.isArray(data)) return data as StockLevel[]
  const envelope = data as { results?: StockLevel[] } | null
  return envelope?.results || []
}

export const useStockLevelStore = defineStore('stockLevels', () => {
  const items = ref<StockLevel[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = { page_size: 200 }) {
    loading.value = true
    try {
      const { data } = await inventoryApi.listStockLevels(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function updateReorderConfig(id: string, payload: ReorderConfigPayload) {
    saving.value = true
    try {
      const { data } = await inventoryApi.updateReorderConfig(id, payload)
      const updated = data as StockLevel
      const idx = items.value.findIndex(lvl => lvl.id === id)
      if (idx >= 0) items.value[idx] = updated
      return updated
    } finally {
      saving.value = false
    }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    updateReorderConfig,
  }
})
