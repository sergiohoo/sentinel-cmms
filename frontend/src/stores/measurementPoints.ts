import { defineStore } from 'pinia'
import { ref } from 'vue'

import predictiveApi from '@/api/predictive'
import type { PredictiveMeasurementPoint } from '@/types/domain'

export type MeasurementPointPayload = Partial<Omit<PredictiveMeasurementPoint,
  'id' | 'equipment_code' | 'equipment_name' | 'technique_code' | 'technique_name' | 'latest_reading'>>

function unwrapList(data: unknown): PredictiveMeasurementPoint[] {
  if (Array.isArray(data)) return data as PredictiveMeasurementPoint[]
  const envelope = data as { results?: PredictiveMeasurementPoint[] } | null
  return envelope?.results || []
}

export const useMeasurementPointStore = defineStore('measurementPoints', () => {
  const items = ref<PredictiveMeasurementPoint[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchByEquipment(equipmentId: string) {
    loading.value = true
    try {
      const { data } = await predictiveApi.listPoints({ equipment: equipmentId, include_inactive: 'true' })
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createPoint(payload: MeasurementPointPayload) {
    saving.value = true
    try {
      const { data } = await predictiveApi.createPoint(payload as Record<string, unknown>)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updatePoint(id: string, payload: MeasurementPointPayload) {
    saving.value = true
    try {
      const { data } = await predictiveApi.updatePoint(id, payload as Record<string, unknown>)
      const idx = items.value.findIndex(p => p.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removePoint(id: string) {
    await predictiveApi.deletePoint(id)
    items.value = items.value.filter(p => p.id !== id)
  }

  return {
    items,
    loading,
    saving,
    fetchByEquipment,
    createPoint,
    updatePoint,
    removePoint,
  }
})
