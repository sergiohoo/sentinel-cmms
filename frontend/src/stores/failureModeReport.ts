import { defineStore } from 'pinia'
import { ref } from 'vue'

import reportsApi, {
  type FailureModeReport,
  type FailureModeReportFilters,
} from '@/api/reports'

export const useFailureModeReportStore = defineStore('failureModeReport', () => {
  const data = ref<FailureModeReport | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function fetch(filters: FailureModeReportFilters = {}) {
    loading.value = true
    error.value = null
    try {
      const { data: payload } = await reportsApi.failureModes(filters)
      data.value = payload
      return payload
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Error'
      throw err
    } finally {
      loading.value = false
    }
  }

  function reset() {
    data.value = null
    error.value = null
  }

  return {
    data,
    loading,
    error,
    fetch,
    reset,
  }
})
