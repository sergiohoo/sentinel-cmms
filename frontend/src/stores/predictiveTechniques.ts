import { defineStore } from 'pinia'
import { ref } from 'vue'

import predictiveTechniquesApi, {
  type PredictiveTechnique,
  type PredictiveTechniquePayload,
} from '@/api/predictiveTechniques'

function unwrapList(data: unknown): PredictiveTechnique[] {
  if (Array.isArray(data)) return data as PredictiveTechnique[]
  const envelope = data as { results?: PredictiveTechnique[] } | null
  return envelope?.results || []
}

export const usePredictiveTechniqueStore = defineStore('predictiveTechniques', () => {
  const items = ref<PredictiveTechnique[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await predictiveTechniquesApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createItem(payload: PredictiveTechniquePayload) {
    saving.value = true
    try {
      const { data } = await predictiveTechniquesApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: PredictiveTechniquePayload) {
    saving.value = true
    try {
      const { data } = await predictiveTechniquesApi.update(id, payload)
      const idx = items.value.findIndex(t => t.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await predictiveTechniquesApi.remove(id)
    const idx = items.value.findIndex(t => t.id === id)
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
