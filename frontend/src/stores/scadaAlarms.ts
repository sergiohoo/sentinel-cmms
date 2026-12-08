import { defineStore } from 'pinia'
import { ref } from 'vue'

import predictiveApi from '@/api/predictive'
import type { ScadaAlarmConfig } from '@/types/domain'

export type ScadaAlarmPayload = Partial<Omit<ScadaAlarmConfig, 'id' | 'equipment_code' | 'equipment_name'>>

function unwrapList(data: unknown): ScadaAlarmConfig[] {
  if (Array.isArray(data)) return data as ScadaAlarmConfig[]
  const envelope = data as { results?: ScadaAlarmConfig[] } | null
  return envelope?.results || []
}

export const useScadaAlarmStore = defineStore('scadaAlarms', () => {
  const items = ref<ScadaAlarmConfig[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchByEquipment(equipmentId: string) {
    loading.value = true
    try {
      const { data } = await predictiveApi.listScadaAlarms({ equipment: equipmentId, include_inactive: 'true' })
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createAlarm(payload: ScadaAlarmPayload) {
    saving.value = true
    try {
      const { data } = await predictiveApi.createScadaAlarm(payload as Record<string, unknown>)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateAlarm(id: string, payload: ScadaAlarmPayload) {
    saving.value = true
    try {
      const { data } = await predictiveApi.updateScadaAlarm(id, payload as Record<string, unknown>)
      const idx = items.value.findIndex(a => a.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeAlarm(id: string) {
    await predictiveApi.deleteScadaAlarm(id)
    items.value = items.value.filter(a => a.id !== id)
  }

  return {
    items,
    loading,
    saving,
    fetchByEquipment,
    createAlarm,
    updateAlarm,
    removeAlarm,
  }
})
