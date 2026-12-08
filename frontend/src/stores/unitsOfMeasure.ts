import { defineStore } from 'pinia'
import { ref } from 'vue'

import unitsOfMeasureApi, {
  type UnitOfMeasure,
  type UnitOfMeasurePayload,
} from '@/api/unitsOfMeasure'

function unwrapList(data: unknown): UnitOfMeasure[] {
  if (Array.isArray(data)) return data as UnitOfMeasure[]
  const envelope = data as { results?: UnitOfMeasure[] } | null
  return envelope?.results || []
}

export const useUnitOfMeasureStore = defineStore('unitsOfMeasure', () => {
  const items = ref<UnitOfMeasure[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await unitsOfMeasureApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createItem(payload: UnitOfMeasurePayload) {
    saving.value = true
    try {
      const { data } = await unitsOfMeasureApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: UnitOfMeasurePayload) {
    saving.value = true
    try {
      const { data } = await unitsOfMeasureApi.update(id, payload)
      const idx = items.value.findIndex(u => u.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await unitsOfMeasureApi.remove(id)
    const idx = items.value.findIndex(u => u.id === id)
    if (idx >= 0) items.value[idx] = { ...items.value[idx], is_active: false }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    createItem,
    updateItem,
    removeItem,
  }
})
