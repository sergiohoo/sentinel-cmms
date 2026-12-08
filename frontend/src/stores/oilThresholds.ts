import { defineStore } from 'pinia'
import { ref } from 'vue'

import lubricationApi from '@/api/lubrication'

export interface OilThreshold {
  id: string
  lubricant: string
  lubricant_name?: string
  parameter: string
  warning_min?: string | number | null
  warning_max?: string | number | null
  critical_min?: string | number | null
  critical_max?: string | number | null
  unit: string
}

export type OilThresholdPayload = Partial<Omit<OilThreshold, 'id' | 'lubricant_name'>>

function unwrapList(data: unknown): OilThreshold[] {
  if (Array.isArray(data)) return data as OilThreshold[]
  const envelope = data as { results?: OilThreshold[] } | null
  return envelope?.results || []
}

export const useOilThresholdStore = defineStore('oilThresholds', () => {
  const items = ref<OilThreshold[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchByLubricant(lubricantId: string) {
    loading.value = true
    try {
      const { data } = await lubricationApi.listThresholds(lubricantId)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createThreshold(lubricantId: string, payload: OilThresholdPayload) {
    saving.value = true
    try {
      const { data } = await lubricationApi.createThreshold(lubricantId, payload as Record<string, unknown>)
      items.value = [data as OilThreshold, ...items.value]
      return data as OilThreshold
    } finally {
      saving.value = false
    }
  }

  async function updateThreshold(id: string, payload: OilThresholdPayload) {
    saving.value = true
    try {
      const { data } = await lubricationApi.updateThreshold(id, payload as Record<string, unknown>)
      const idx = items.value.findIndex(t => t.id === id)
      if (idx >= 0) items.value[idx] = data as OilThreshold
      return data as OilThreshold
    } finally {
      saving.value = false
    }
  }

  async function removeThreshold(id: string) {
    await lubricationApi.deleteThreshold(id)
    items.value = items.value.filter(t => t.id !== id)
  }

  return {
    items,
    loading,
    saving,
    fetchByLubricant,
    createThreshold,
    updateThreshold,
    removeThreshold,
  }
})
