import { defineStore } from 'pinia'
import { ref } from 'vue'

import scadaTagsApi, {
  type ScadaTag,
  type ScadaTagPayload,
} from '@/api/scadaTags'

function unwrapList(data: unknown): ScadaTag[] {
  if (Array.isArray(data)) return data as ScadaTag[]
  const envelope = data as { results?: ScadaTag[] } | null
  return envelope?.results || []
}

export const useScadaTagStore = defineStore('scadaTags', () => {
  const items = ref<ScadaTag[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await scadaTagsApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function fetchByEquipment(equipmentId: string, extra: Record<string, unknown> = {}) {
    return fetchList({ equipment: equipmentId, ...extra })
  }

  async function createItem(payload: ScadaTagPayload) {
    saving.value = true
    try {
      const { data } = await scadaTagsApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: ScadaTagPayload) {
    saving.value = true
    try {
      const { data } = await scadaTagsApi.update(id, payload)
      const idx = items.value.findIndex(t => t.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await scadaTagsApi.remove(id)
    const idx = items.value.findIndex(t => t.id === id)
    if (idx >= 0) items.value[idx] = { ...items.value[idx], is_active: false }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    fetchByEquipment,
    createItem,
    updateItem,
    removeItem,
  }
})
