import { defineStore } from 'pinia'
import { ref } from 'vue'

import shiftsApi, { type Shift, type ShiftPayload } from '@/api/shifts'

function unwrapList(data: unknown): Shift[] {
  if (Array.isArray(data)) return data as Shift[]
  const envelope = data as { results?: Shift[] } | null
  return envelope?.results || []
}

export const useShiftStore = defineStore('shifts', () => {
  const items = ref<Shift[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await shiftsApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createShift(payload: ShiftPayload) {
    saving.value = true
    try {
      const { data } = await shiftsApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateShift(id: string, payload: ShiftPayload) {
    saving.value = true
    try {
      const { data } = await shiftsApi.update(id, payload)
      const idx = items.value.findIndex(s => s.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeShift(id: string) {
    await shiftsApi.remove(id)
    const idx = items.value.findIndex(s => s.id === id)
    if (idx >= 0) items.value[idx] = { ...items.value[idx], is_active: false }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    createShift,
    updateShift,
    removeShift,
  }
})
