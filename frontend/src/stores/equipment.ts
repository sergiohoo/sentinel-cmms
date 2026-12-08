import { defineStore } from 'pinia'
import { ref } from 'vue'

import equipmentApi from '@/api/equipment'
import type { Equipment, EquipmentDetail } from '@/types/domain'

export const useEquipmentStore = defineStore('equipment', () => {
  const items = ref<Equipment[]>([])
  const total = ref(0)
  const loading = ref(false)
  const current = ref<EquipmentDetail | null>(null)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await equipmentApi.list(params)
      items.value = data.results || []
      total.value = data.count || items.value.length
    } finally {
      loading.value = false
    }
  }

  async function fetchDetail(id: string | number) {
    loading.value = true
    try {
      const { data } = await equipmentApi.get(id)
      current.value = data
    } finally {
      loading.value = false
    }
  }

  return { items, total, loading, current, fetchList, fetchDetail }
})
