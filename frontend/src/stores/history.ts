import { defineStore } from 'pinia'
import { ref } from 'vue'

import historyApi, {
  type ChecklistHistoryFilters,
  type ChecklistResponseHistoryItem,
  type PredictiveRouteExecutionItem,
  type RouteExecutionFilters,
  type StatusLogFilters,
  type WorkOrderStatusLogItem,
} from '@/api/history'

function unwrap<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[]
  const envelope = data as { results?: T[] } | null
  return envelope?.results || []
}

export const useHistoryStore = defineStore('history', () => {
  const checklistResponses = ref<ChecklistResponseHistoryItem[]>([])
  const statusLogs = ref<WorkOrderStatusLogItem[]>([])
  const routeExecutions = ref<PredictiveRouteExecutionItem[]>([])
  const totalChecklistResponses = ref(0)
  const totalRouteExecutions = ref(0)
  const loading = ref(false)

  async function fetchChecklistResponses(filters: ChecklistHistoryFilters = {}) {
    loading.value = true
    try {
      const { data } = await historyApi.listChecklistResponses(filters)
      checklistResponses.value = unwrap<ChecklistResponseHistoryItem>(data)
      const envelope = data as { count?: number } | null
      totalChecklistResponses.value = envelope?.count ?? checklistResponses.value.length
      return checklistResponses.value
    } finally {
      loading.value = false
    }
  }

  async function fetchStatusLogs(filters: StatusLogFilters = {}) {
    const { data } = await historyApi.listStatusLogs(filters)
    statusLogs.value = unwrap<WorkOrderStatusLogItem>(data)
    return statusLogs.value
  }

  async function fetchRouteExecutions(filters: RouteExecutionFilters = {}) {
    const { data } = await historyApi.listRouteExecutions(filters)
    routeExecutions.value = unwrap<PredictiveRouteExecutionItem>(data)
    const envelope = data as { count?: number } | null
    totalRouteExecutions.value = envelope?.count ?? routeExecutions.value.length
    return routeExecutions.value
  }

  return {
    checklistResponses,
    statusLogs,
    routeExecutions,
    totalChecklistResponses,
    totalRouteExecutions,
    loading,
    fetchChecklistResponses,
    fetchStatusLogs,
    fetchRouteExecutions,
  }
})
