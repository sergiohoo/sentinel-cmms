import { defineStore } from 'pinia'
import { ref } from 'vue'

import crewApi, { type CrewAssignment, type CrewAssignmentPayload } from '@/api/crew'

function unwrapList(data: unknown): CrewAssignment[] {
  if (Array.isArray(data)) return data as CrewAssignment[]
  const envelope = data as { results?: CrewAssignment[] } | null
  return envelope?.results || []
}

export const useCrewStore = defineStore('crew', () => {
  const items = ref<CrewAssignment[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await crewApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createAssignment(payload: CrewAssignmentPayload) {
    saving.value = true
    try {
      const { data } = await crewApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateAssignment(id: string, payload: CrewAssignmentPayload) {
    saving.value = true
    try {
      const { data } = await crewApi.update(id, payload)
      const idx = items.value.findIndex(a => a.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function terminate(id: string) {
    await crewApi.remove(id)
    const idx = items.value.findIndex(a => a.id === id)
    if (idx >= 0) {
      const today = new Date().toISOString().slice(0, 10)
      items.value[idx] = {
        ...items.value[idx],
        end_date: today,
        is_active: false,
      }
    }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    createAssignment,
    updateAssignment,
    terminate,
  }
})
