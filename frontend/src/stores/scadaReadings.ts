import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import scadaApi, { type ScadaReading } from '@/api/scada'

function unwrapList(data: unknown): ScadaReading[] {
  if (Array.isArray(data)) return data as ScadaReading[]
  const envelope = data as { results?: ScadaReading[] } | null
  return envelope?.results || []
}

export const useScadaReadingsStore = defineStore('scadaReadings', () => {
  const items = ref<ScadaReading[]>([])
  const loading = ref(false)
  const lastFetchedEquipment = ref<string | null>(null)
  const lastFetchedTag = ref<string | null>(null)

  const byTag = computed<Record<string, ScadaReading[]>>(() => {
    const groups: Record<string, ScadaReading[]> = {}
    for (const r of items.value) {
      ;(groups[r.tag_name] ||= []).push(r)
    }
    return groups
  })

  async function fetchByEquipment(equipmentId: string, tag?: string, limit = 100) {
    loading.value = true
    lastFetchedEquipment.value = equipmentId
    lastFetchedTag.value = tag ?? null
    try {
      const { data } = await scadaApi.list({ equipment: equipmentId, tag, limit })
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  function reset() {
    items.value = []
    lastFetchedEquipment.value = null
    lastFetchedTag.value = null
  }

  return {
    items,
    loading,
    lastFetchedEquipment,
    lastFetchedTag,
    byTag,
    fetchByEquipment,
    reset,
  }
})
