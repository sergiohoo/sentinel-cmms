import { defineStore } from 'pinia'
import { ref } from 'vue'

import scadaSourcesApi, {
  type ScadaSourceSystem,
  type ScadaSourcePayload,
} from '@/api/scadaSources'

function unwrapList(data: unknown): ScadaSourceSystem[] {
  if (Array.isArray(data)) return data as ScadaSourceSystem[]
  const envelope = data as { results?: ScadaSourceSystem[] } | null
  return envelope?.results || []
}

export const useScadaSourceStore = defineStore('scadaSources', () => {
  const items = ref<ScadaSourceSystem[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await scadaSourcesApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createItem(payload: ScadaSourcePayload) {
    saving.value = true
    try {
      const { data } = await scadaSourcesApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: ScadaSourcePayload) {
    saving.value = true
    try {
      const { data } = await scadaSourcesApi.update(id, payload)
      const idx = items.value.findIndex(s => s.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await scadaSourcesApi.remove(id)
    const idx = items.value.findIndex(s => s.id === id)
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
