import { defineStore } from 'pinia'
import { ref } from 'vue'

import systemCategoriesApi, {
  type SystemCategory,
  type SystemCategoryPayload,
} from '@/api/systemCategories'

function unwrapList(data: unknown): SystemCategory[] {
  if (Array.isArray(data)) return data as SystemCategory[]
  const envelope = data as { results?: SystemCategory[] } | null
  return envelope?.results || []
}

export const useSystemCategoryStore = defineStore('systemCategories', () => {
  const items = ref<SystemCategory[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await systemCategoriesApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createItem(payload: SystemCategoryPayload) {
    saving.value = true
    try {
      const { data } = await systemCategoriesApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: SystemCategoryPayload) {
    saving.value = true
    try {
      const { data } = await systemCategoriesApi.update(id, payload)
      const idx = items.value.findIndex(c => c.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await systemCategoriesApi.remove(id)
    const idx = items.value.findIndex(c => c.id === id)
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
