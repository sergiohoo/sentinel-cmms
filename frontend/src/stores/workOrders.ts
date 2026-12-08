import { defineStore } from 'pinia'
import { ref } from 'vue'

import workOrdersApi from '@/api/workOrders'
import db from '@/offline/db'
import { SYNC_STATUS_EVENT_NAME } from '@/offline/syncEngine'
import type { WorkOrder } from '@/types/domain'
import type { SyncQueueRecord } from '@/types/offline'

type WorkOrderListParams = Record<string, unknown> & {
  search?: string
  status?: string | string[] | null
  priority?: string | string[] | null
  requires_oem?: boolean
  assigned_to?: string | null
  division?: string | null
}

type SyncStatusEventDetail = {
  type?: string
}

const SYNC_STATUS_PRIORITY: Record<'PENDING' | 'FAILED' | 'CONFLICT', number> = {
  PENDING: 1,
  FAILED: 2,
  CONFLICT: 3,
}

let syncListenerRegistered = false

function isNetworkError(error: unknown) {
  if (typeof error !== 'object' || error === null) return false
  const axiosLikeError = error as {
    response?: unknown
    request?: unknown
    code?: string
    message?: string
  }
  return !axiosLikeError.response && (
    Boolean(axiosLikeError.request)
    || axiosLikeError.code === 'ERR_NETWORK'
    || axiosLikeError.message === 'Network Error'
  )
}

function matchesFilter(value: string | null | undefined, filterValue: unknown) {
  if (!filterValue) return true
  if (Array.isArray(filterValue)) {
    return filterValue.map(String).includes(String(value || ''))
  }
  return String(value || '') === String(filterValue)
}

function getErrorMessage(error: unknown) {
  if (typeof error === 'object' && error !== null) {
    const responseDetail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
    if (responseDetail) return responseDetail
  }

  if (error instanceof Error && error.message) {
    return error.message
  }

  return 'Unable to load work orders'
}

async function decorateWithSyncState(rows: WorkOrder[]) {
  const syncItems = await db.syncQueue
    .where('sync_status')
    .anyOf(['PENDING', 'FAILED', 'CONFLICT'])
    .toArray() as SyncQueueRecord[]

  const syncStatusByWorkOrder = new Map<string, 'PENDING' | 'FAILED' | 'CONFLICT'>()

  for (const item of syncItems) {
    if (!['work_order_status', 'checklist_response'].includes(item.entity_type)) continue

    const workOrderId = String(item.entity_id)
    const nextStatus = item.sync_status
    if (!['PENDING', 'FAILED', 'CONFLICT'].includes(nextStatus)) continue

    const narrowedStatus = nextStatus as 'PENDING' | 'FAILED' | 'CONFLICT'
    const currentStatus = syncStatusByWorkOrder.get(workOrderId)

    if (!currentStatus || SYNC_STATUS_PRIORITY[narrowedStatus] > SYNC_STATUS_PRIORITY[currentStatus]) {
      syncStatusByWorkOrder.set(workOrderId, narrowedStatus)
    }
  }

  return {
    rows: rows.map((row) => ({
      ...row,
      has_pending_sync: syncStatusByWorkOrder.has(String(row.id)),
      offline_sync_status: syncStatusByWorkOrder.get(String(row.id)) || null,
    })),
    pendingSyncCount: syncStatusByWorkOrder.size,
  }
}

async function getOfflineFilteredWorkOrders(params: WorkOrderListParams = {}) {
  const rawItems = await db.workOrders.toArray()
  const searchTerm = String(params.search || '').trim().toLowerCase()

  const filtered = rawItems
    .filter((item) => matchesFilter(item.status || null, params.status))
    .filter((item) => matchesFilter(item.priority || null, params.priority))
    .filter((item) => !params.requires_oem || Boolean(item.requires_oem))
    .filter((item) => !params.assigned_to || String(item.assigned_to || '') === String(params.assigned_to))
    .filter((item) => !params.division || String(item.division || '') === String(params.division))
    .filter((item) => {
      if (!searchTerm) return true
      return [
        item.number,
        item.title,
        item.description,
        item.equipment_code,
        item.equipment_name,
        item.assigned_to_name,
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(searchTerm))
    })
    .sort((a, b) => {
      const aTime = new Date(String(a.window_ideal || a.window_start || a.created_at || 0)).getTime()
      const bTime = new Date(String(b.window_ideal || b.window_start || b.created_at || 0)).getTime()
      return bTime - aTime
    }) as WorkOrder[]

  return decorateWithSyncState(filtered)
}

export const useWorkOrderStore = defineStore('workOrders', () => {
  const items = ref<WorkOrder[]>([])
  const total = ref(0)
  const loading = ref(false)
  const current = ref<WorkOrder | null>(null)
  const usingOfflineData = ref(false)
  const pendingSyncCount = ref(0)
  const lastLoadedAt = ref<string | null>(null)
  const loadError = ref<string | null>(null)
  const lastParams = ref<WorkOrderListParams>({})
  let refreshTimer: ReturnType<typeof setTimeout> | null = null

  async function refreshSyncState() {
    const [decoratedItems, decoratedCurrent] = await Promise.all([
      items.value.length > 0 ? decorateWithSyncState(items.value) : Promise.resolve({ rows: [] as WorkOrder[], pendingSyncCount: 0 }),
      current.value ? decorateWithSyncState([current.value]) : Promise.resolve({ rows: [] as WorkOrder[], pendingSyncCount: 0 }),
    ])

    pendingSyncCount.value = Math.max(decoratedItems.pendingSyncCount, decoratedCurrent.pendingSyncCount)

    if (items.value.length > 0) {
      items.value = decoratedItems.rows
    }

    if (current.value && decoratedCurrent.rows.length > 0) {
      current.value = {
        ...current.value,
        ...decoratedCurrent.rows[0],
      }
    }
  }

  async function fetchList(params: WorkOrderListParams = {}) {
    loading.value = true
    loadError.value = null
    lastParams.value = { ...params }

    try {
      const { data } = await workOrdersApi.list(params)
      const apiRows = Array.isArray(data?.results) ? data.results : []
      const decorated = await decorateWithSyncState(apiRows)
      items.value = decorated.rows
      total.value = typeof data?.count === 'number' ? data.count : decorated.rows.length
      pendingSyncCount.value = decorated.pendingSyncCount
      usingOfflineData.value = false
      lastLoadedAt.value = new Date().toISOString()
      return items.value
    } catch (error) {
      if (!isNetworkError(error)) {
        loadError.value = getErrorMessage(error)
        throw error
      }

      const offlineData = await getOfflineFilteredWorkOrders(params)
      items.value = offlineData.rows
      total.value = offlineData.rows.length
      pendingSyncCount.value = offlineData.pendingSyncCount
      usingOfflineData.value = true
      lastLoadedAt.value = new Date().toISOString()
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function reloadCurrentList() {
    return fetchList({ ...lastParams.value })
  }

  function scheduleReloadFromSync() {
    if (!lastLoadedAt.value) return

    if (refreshTimer) {
      clearTimeout(refreshTimer)
    }

    refreshTimer = setTimeout(() => {
      refreshTimer = null
      void reloadCurrentList()
    }, 250)
  }

  async function fetchDetail(id: string | number) {
    loading.value = true
    loadError.value = null

    try {
      const { data } = await workOrdersApi.get(id)
      current.value = data
      usingOfflineData.value = false
      lastLoadedAt.value = new Date().toISOString()
      return current.value
    } catch (error) {
      if (!isNetworkError(error)) {
        loadError.value = getErrorMessage(error)
        throw error
      }

      current.value = await db.workOrders.get(String(id)) as WorkOrder | null
      usingOfflineData.value = Boolean(current.value)
      lastLoadedAt.value = new Date().toISOString()
      return current.value
    } finally {
      loading.value = false
    }
  }

  async function startWO(id: string | number, data: Record<string, unknown> = {}) {
    const response = await workOrdersApi.start(id, data)
    current.value = response.data
    return response.data
  }

  async function pauseWO(id: string | number, reasonOrData?: string | Record<string, unknown>) {
    const response = await workOrdersApi.pause(id, reasonOrData)
    current.value = response.data
    return response.data
  }

  async function completeWO(id: string | number, data: Record<string, unknown> = {}) {
    const response = await workOrdersApi.complete(id, data)
    current.value = response.data
    return response.data
  }

  async function closeWO(id: string | number, data: Record<string, unknown> = {}) {
    const response = await workOrdersApi.close(id, data)
    current.value = response.data
    return response.data
  }

  if (typeof window !== 'undefined' && !syncListenerRegistered) {
    syncListenerRegistered = true
    window.addEventListener(SYNC_STATUS_EVENT_NAME, (event) => {
      const detail = (event as CustomEvent<SyncStatusEventDetail>).detail || {}
      void refreshSyncState()

      if (['item-synced', 'item-sync-issue', 'sync-completed', 'sync-failed', 'download-completed'].includes(String(detail.type || ''))) {
        scheduleReloadFromSync()
      }
    })
  }

  return {
    items,
    total,
    loading,
    current,
    usingOfflineData,
    pendingSyncCount,
    lastLoadedAt,
    loadError,
    refreshSyncState,
    fetchList,
    reloadCurrentList,
    fetchDetail,
    startWO,
    pauseWO,
    completeWO,
    closeWO,
  }
})
