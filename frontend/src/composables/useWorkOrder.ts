import { useQuasar } from 'quasar'
import { computed, onMounted, onUnmounted, ref, unref, watch, type Ref } from 'vue'
import { useI18n } from 'vue-i18n'

import workOrdersApi from '@/api/workOrders'
import { useOnlineStatus } from '@/composables/useOnlineStatus'
import { usePermissions } from '@/composables/usePermissions'
import { SYNC_STATUS_EVENT_NAME } from '@/offline/syncEngine'
import { useOfflineStore } from '@/stores/offline'
import type { ChecklistResponse, WorkOrder, WorkOrderAction } from '@/types/domain'
import type { OfflineChecklistSavePayload } from '@/types/offline'

type WorkOrderSource = Ref<WorkOrder | null> | WorkOrder | null

type ChecklistSubmitOptions = {
  notifySuccess?: boolean
  successMessage?: string
}

type SyncStatusEventDetail = {
  type?: string
  entityType?: string
  entityId?: string
}

const successKeyByAction: Record<WorkOrderAction, string> = {
  start: 'started',
  pause: 'paused',
  complete: 'completed',
  close: 'closed',
}

const statusAfterAction: Partial<Record<WorkOrderAction, string>> = {
  start: 'IN_PROGRESS',
  pause: 'ON_HOLD',
  complete: 'COMPLETED',
  close: 'CLOSED',
}

const statusColors: Record<string, string> = {
  REQUESTED: 'blue-grey',
  PLANNED: 'blue',
  SCHEDULED: 'indigo',
  IN_PROGRESS: 'orange',
  ON_HOLD: 'amber-9',
  COMPLETED: 'green',
  VERIFIED: 'cyan-7',
  CLOSED: 'grey-9',
  RESCHEDULED: 'purple',
  CANCELLED: 'red',
}

const STALE_DATA_AFTER_MINUTES = 30

function getErrorMessage(error: unknown, fallback: string) {
  if (typeof error === 'object' && error !== null) {
    const responseDetail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
    if (responseDetail) return responseDetail
  }

  if (error instanceof Error && error.message) {
    return error.message
  }

  return fallback
}

function isConflictError(error: unknown) {
  return typeof error === 'object'
    && error !== null
    && (error as { response?: { status?: number } }).response?.status === 409
}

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

export function useWorkOrder(workOrderSource: WorkOrderSource = null) {
  const { t, locale } = useI18n()
  const $q = useQuasar()
  const perms = usePermissions()
  const { isOnline } = useOnlineStatus()
  const offlineStore = useOfflineStore()
  const currentWorkOrder = computed(() => unref(workOrderSource))

  const actionInProgress = ref<WorkOrderAction | null>(null)
  const syncInProgress = ref(false)
  const executionElapsedMinutes = ref(0)
  const loadedFromOffline = ref(false)
  const lastLoadedAt = ref<string | null>(null)
  const freshnessTick = ref(Date.now())
  const syncIssueCount = ref(0)
  const syncIssueDetail = ref<string | null>(null)
  const syncStatus = computed<WorkOrder['offline_sync_status']>(() => currentWorkOrder.value?.offline_sync_status || (currentWorkOrder.value?.has_pending_sync ? 'PENDING' : null))
  const isSyncBlocked = computed(() => ['FAILED', 'CONFLICT'].includes(syncStatus.value || ''))
  const lastKnownUpdateAt = computed(() => {
    const candidate = currentWorkOrder.value?.updated_at
    return typeof candidate === 'string' && candidate ? candidate : null
  })
  const dataAgeMinutes = computed(() => {
    const reference = lastKnownUpdateAt.value || lastLoadedAt.value
    if (!reference) return 0

    const ageMs = freshnessTick.value - new Date(reference).getTime()
    return Number.isFinite(ageMs) ? Math.max(0, Math.round(ageMs / 60000)) : 0
  })
  const isDataStale = computed(() =>
    Boolean(syncStatus.value)
    || loadedFromOffline.value
    || (!isOnline.value && Boolean(currentWorkOrder.value))
    || dataAgeMinutes.value >= STALE_DATA_AFTER_MINUTES,
  )
  const canSyncNow = computed(() =>
    isOnline.value && Boolean(currentWorkOrder.value?.id) && (
      Boolean(syncStatus.value)
      || offlineStore.pendingCount > 0
      || offlineStore.failedCount > 0
      || offlineStore.conflictCount > 0
      || loadedFromOffline.value
    ),
  )

  function formatSyncTimestamp(value?: string | null) {
    if (!value) return '—'
    const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
    return new Date(value).toLocaleString(localeCode, {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  const freshnessCaption = computed(() => {
    const parts: string[] = []

    if (loadedFromOffline.value) {
      parts.push(t('dashboard.offlineSnapshot'))
    }
    if (lastLoadedAt.value) {
      parts.push(`${t('sync.lastSync')}: ${formatSyncTimestamp(lastLoadedAt.value)}`)
    }
    if (lastKnownUpdateAt.value) {
      parts.push(`${t('workOrder.details.lastStatusUpdate')}: ${formatSyncTimestamp(lastKnownUpdateAt.value)}`)
    }
    if (!loadedFromOffline.value && dataAgeMinutes.value >= STALE_DATA_AFTER_MINUTES) {
      parts.push(t('sync.staleData'))
    }

    return parts.join(' · ')
  })

  const syncBanner = computed(() => {
    if (syncStatus.value === 'CONFLICT') {
      return {
        color: 'bg-orange-1 text-orange-10',
        icon: 'sync_problem',
        message: t('sync.staleData'),
        caption: syncIssueDetail.value || freshnessCaption.value || `${t('sync.conflicts')} · ${t('settings.issueSummary')}`,
      }
    }

    if (syncStatus.value === 'FAILED') {
      return {
        color: 'bg-red-1 text-negative',
        icon: 'cloud_off',
        message: t('sync.syncError'),
        caption: syncIssueDetail.value || freshnessCaption.value || `${t('sync.failed')} · ${t('settings.issueSummary')}`,
      }
    }

    if (syncStatus.value === 'PENDING' || !isOnline.value) {
      return {
        color: 'bg-orange-1 text-orange-10',
        icon: 'cloud_off',
        message: !isOnline.value && loadedFromOffline.value ? t('sync.staleData') : (!isOnline.value ? t('sync.offline') : t('sync.pendingChanges')),
        caption: freshnessCaption.value || t('workOrder.notifications.queued'),
      }
    }

    if (isDataStale.value && freshnessCaption.value) {
      return {
        color: 'bg-amber-1 text-orange-10',
        icon: 'schedule',
        message: t('sync.staleData'),
        caption: freshnessCaption.value,
      }
    }

    return null
  })
  let timerId: ReturnType<typeof setInterval> | null = null
  let freshnessTimerId: ReturnType<typeof setInterval> | null = null

  function getSyncBaseTimestamp(workOrder?: WorkOrder | null) {
    const candidate = workOrder?.updated_at
    return typeof candidate === 'string' && candidate ? candidate : null
  }

  async function refreshWorkOrderSyncIssues(workOrderId?: string | number | null) {
    if (!workOrderId) {
      syncIssueCount.value = 0
      syncIssueDetail.value = null
      return
    }

    try {
      const issues = await offlineStore.getWorkOrderSyncIssues(String(workOrderId))
      const latestIssue = issues[0]
      const rawConflictError = latestIssue?.conflict_resolution
        && typeof latestIssue.conflict_resolution === 'object'
        && 'error' in latestIssue.conflict_resolution
        ? latestIssue.conflict_resolution.error
        : null

      syncIssueCount.value = issues.length
      syncIssueDetail.value = typeof rawConflictError === 'string'
        ? rawConflictError
        : latestIssue?.last_error || null
    } catch {
      syncIssueCount.value = 0
      syncIssueDetail.value = null
    }
  }

  async function refreshCurrentWorkOrder(workOrderId: string) {
    const latest = await loadWorkOrder(workOrderId)
    if (currentWorkOrder.value && latest) {
      Object.assign(currentWorkOrder.value, latest)
    }
    return latest
  }

  async function queueTransitionOffline(
    workOrderId: string,
    action: WorkOrderAction,
    payload?: string | Record<string, unknown>,
  ) {
    const workOrder = currentWorkOrder.value?.id === workOrderId ? currentWorkOrder.value : null
    const offlinePayload: Record<string, unknown> = {}
    const syncBaseTimestamp = getSyncBaseTimestamp(workOrder)

    if (action === 'pause' && typeof payload === 'string' && payload) {
      offlinePayload.reason = payload
    } else if (action === 'complete' && payload && typeof payload === 'object') {
      Object.assign(offlinePayload, payload)
    }
    if (syncBaseTimestamp) {
      offlinePayload.client_updated_at = syncBaseTimestamp
    }

    await offlineStore.saveWorkOrderStatus(workOrderId, action, offlinePayload)
    $q.notify({
      icon: 'cloud_off',
      type: 'warning',
      message: t('sync.pendingChanges'),
      caption: t('workOrder.notifications.queued'),
    })

    return {
      ...(workOrder || { id: workOrderId }),
      status: statusAfterAction[action] || workOrder?.status,
      updated_at: new Date().toISOString(),
      has_pending_sync: true,
      offline_sync_status: 'PENDING',
    } as WorkOrder
  }

  const canVerify = computed(() =>
    currentWorkOrder.value?.status === 'COMPLETED' && perms.canCloseWO.value,
  )

  const canClose = computed(() =>
    ['COMPLETED', 'VERIFIED'].includes(currentWorkOrder.value?.status || '') && perms.canCloseWO.value,
  )

  async function loadWorkOrder(id: string | number) {
    const loadedAt = new Date().toISOString()

    try {
      const { data } = await workOrdersApi.get(id)
      loadedFromOffline.value = false
      lastLoadedAt.value = loadedAt
      freshnessTick.value = Date.now()
      return data as WorkOrder
    } catch (error) {
      if (!isOnline.value || isNetworkError(error)) {
        const cachedWorkOrder = await offlineStore.getWorkOrder(String(id))
        if (cachedWorkOrder) {
          loadedFromOffline.value = true
          lastLoadedAt.value = loadedAt
          freshnessTick.value = Date.now()
          return cachedWorkOrder as WorkOrder
        }
      }
      throw error
    }
  }

  function getStatusColor(status?: string | null) {
    if (!status) return 'grey'
    return statusColors[status] || 'grey'
  }

  function getStatusLabel(status?: string | null) {
    if (!status) return '—'
    return t(`status.${status}`)
  }

  function canTransition(workOrder: WorkOrder | null, action: WorkOrderAction) {
    if (!workOrder) return false

    if (action === 'close') {
      return ['COMPLETED', 'VERIFIED'].includes(workOrder.status) && perms.canCloseWO.value
    }

    if (!perms.canExecuteWO.value) return false

    if (action === 'start') {
      return ['SCHEDULED', 'ON_HOLD'].includes(workOrder.status)
    }
    if (action === 'pause') {
      return workOrder.status === 'IN_PROGRESS'
    }
    if (action === 'complete') {
      return workOrder.status === 'IN_PROGRESS'
    }

    return false
  }

  function startExecutionTimer(startedAt?: string | null) {
    stopExecutionTimer()
    if (!startedAt) {
      executionElapsedMinutes.value = 0
      return
    }

    const startedAtMs = new Date(startedAt).getTime()
    const tick = () => {
      executionElapsedMinutes.value = Math.max(0, Math.round((Date.now() - startedAtMs) / 60000))
    }

    tick()
    timerId = setInterval(tick, 60 * 1000)
  }

  function stopExecutionTimer() {
    if (timerId) {
      clearInterval(timerId)
      timerId = null
    }
  }

  function startFreshnessTimer() {
    stopFreshnessTimer()
    freshnessTick.value = Date.now()
    freshnessTimerId = setInterval(() => {
      freshnessTick.value = Date.now()
    }, 60 * 1000)
  }

  function stopFreshnessTimer() {
    if (freshnessTimerId) {
      clearInterval(freshnessTimerId)
      freshnessTimerId = null
    }
  }

  function notifySyncBlockedState() {
    const isConflictState = syncStatus.value === 'CONFLICT'
    $q.notify({
      icon: 'sync_problem',
      type: 'warning',
      message: isConflictState ? t('sync.staleData') : t('sync.syncError'),
      caption: syncIssueDetail.value || (isConflictState
        ? `${t('sync.conflicts')} · ${t('settings.issueSummary')}`
        : `${t('sync.failed')} · ${t('settings.issueSummary')}`),
    })
  }

  async function syncNow() {
    const workOrder = currentWorkOrder.value
    if (!workOrder?.id) return

    if (!isOnline.value) {
      $q.notify({
        icon: 'cloud_off',
        type: 'warning',
        message: t('sync.offline'),
        caption: t('workOrder.notifications.queued'),
      })
      return
    }

    syncInProgress.value = true

    try {
      const result = await offlineStore.doFullSync()
      await refreshWorkOrderSyncIssues(workOrder.id)
      await refreshCurrentWorkOrder(workOrder.id)

      const hasIssues = (result.failCount || 0) > 0 || (result.conflictCount || 0) > 0
      $q.notify({
        type: hasIssues ? 'warning' : 'positive',
        message: hasIssues ? t('sync.syncError') : t('settings.syncComplete'),
        caption: hasIssues
          ? (syncIssueDetail.value || `${result.failCount || 0} ${t('sync.failed')}`)
          : `${result.successCount || 0} ${t('settings.uploaded')}`,
      })
    } catch (error) {
      await refreshWorkOrderSyncIssues(workOrder.id)
      $q.notify({
        type: 'negative',
        message: getErrorMessage(error, t('sync.syncError')),
      })
    } finally {
      syncInProgress.value = false
    }
  }

  async function handleSyncStatusChange(event: Event) {
    const detail = (event as CustomEvent<SyncStatusEventDetail>).detail || {}
    const workOrder = currentWorkOrder.value

    if (!workOrder?.id) return
    if (!['item-synced', 'item-sync-issue', 'sync-completed', 'sync-failed', 'download-completed'].includes(String(detail.type || ''))) {
      return
    }

    const matchesCurrentWorkOrder = !detail.entityId || String(detail.entityId) === String(workOrder.id)
    const affectsWorkOrders = !detail.entityType || ['work_order_status', 'checklist_response'].includes(String(detail.entityType))

    if (!matchesCurrentWorkOrder && !['sync-completed', 'download-completed'].includes(String(detail.type || ''))) {
      return
    }
    if (!affectsWorkOrders) return

    try {
      await refreshCurrentWorkOrder(workOrder.id)
      await refreshWorkOrderSyncIssues(workOrder.id)
    } catch {
      await refreshWorkOrderSyncIssues(workOrder.id)
      // Best effort only — the user can still refresh manually.
    }
  }

  async function runTransition(
    workOrderId: string,
    action: WorkOrderAction,
    payload?: string | Record<string, unknown>,
  ) {
    if (isSyncBlocked.value) {
      notifySyncBlockedState()
      throw new Error(syncStatus.value === 'CONFLICT' ? t('sync.staleData') : t('sync.syncError'))
    }

    actionInProgress.value = action
    $q.loading.show({ message: t(`workOrder.loading.${action}`) })

    try {
      if (!isOnline.value) {
        return await queueTransitionOffline(workOrderId, action, payload)
      }

      const workOrder = currentWorkOrder.value?.id === workOrderId ? currentWorkOrder.value : null
      const requestData: Record<string, unknown> = {}
      const syncBaseTimestamp = getSyncBaseTimestamp(workOrder)
      if (syncBaseTimestamp) {
        requestData.client_updated_at = syncBaseTimestamp
      }

      let response
      if (action === 'start') response = await workOrdersApi.start(workOrderId, requestData)
      else if (action === 'pause') response = await workOrdersApi.pause(workOrderId, { ...requestData, reason: typeof payload === 'string' ? payload : '' })
      else if (action === 'complete') {
        const extra = payload && typeof payload === 'object' ? payload : {}
        response = await workOrdersApi.complete(workOrderId, { ...requestData, ...extra })
      }
      else response = await workOrdersApi.close(workOrderId, requestData)

      $q.notify({
        type: 'positive',
        message: t(`workOrder.notifications.${successKeyByAction[action]}`),
      })
      return {
        ...(response?.data as WorkOrder),
        has_pending_sync: false,
        offline_sync_status: null,
      } as WorkOrder
    } catch (error: unknown) {
      if (isConflictError(error)) {
        await refreshCurrentWorkOrder(workOrderId)
        $q.notify({
          icon: 'sync_problem',
          type: 'warning',
          message: t('sync.staleData'),
          caption: getErrorMessage(error, t('common.error')),
        })
      } else if (isNetworkError(error)) {
        return await queueTransitionOffline(workOrderId, action, payload)
      } else {
        $q.notify({
          type: 'negative',
          message: getErrorMessage(error, t('common.error')),
        })
      }
      throw error
    } finally {
      actionInProgress.value = null
      $q.loading.hide()
    }
  }

  async function submitChecklistItems(
    workOrderId: string,
    items: ChecklistResponse[],
    options: ChecklistSubmitOptions = {},
  ) {
    if (isSyncBlocked.value) {
      notifySyncBlockedState()
      throw new Error(syncStatus.value === 'CONFLICT' ? t('sync.staleData') : t('sync.syncError'))
    }

    const workOrder = currentWorkOrder.value?.id === workOrderId ? currentWorkOrder.value : null
    const syncBaseTimestamp = getSyncBaseTimestamp(workOrder)
    const normalizedItems = items.map((item) => ({
      ...item,
      client_updated_at: item.client_updated_at || syncBaseTimestamp,
    }))

    const queueItemsOffline = async () => {
      for (const item of normalizedItems) {
        await offlineStore.saveChecklistResponse(workOrderId, item as OfflineChecklistSavePayload)
      }
      if (workOrder) {
        workOrder.has_pending_sync = true
        workOrder.offline_sync_status = 'PENDING'
        workOrder.updated_at = new Date().toISOString()
      }
      $q.notify({
        icon: 'cloud_off',
        type: 'warning',
        message: t('sync.pendingChanges'),
        caption: t('workOrder.notifications.queued'),
      })
      return normalizedItems
    }

    try {
      if (!isOnline.value) {
        return await queueItemsOffline()
      }

      const response = await workOrdersApi.submitChecklist(workOrderId, normalizedItems)
      if (options.notifySuccess !== false) {
        $q.notify({
          type: 'positive',
          message: options.successMessage || t('checklist.submitted'),
        })
      }
      return Array.isArray(response.data) ? response.data : [response.data]
    } catch (error: unknown) {
      if (isConflictError(error)) {
        await refreshCurrentWorkOrder(workOrderId)
        $q.notify({
          icon: 'sync_problem',
          type: 'warning',
          message: t('sync.staleData'),
          caption: getErrorMessage(error, t('common.error')),
        })
      } else if (isNetworkError(error)) {
        return await queueItemsOffline()
      } else {
        $q.notify({
          type: 'negative',
          message: getErrorMessage(error, t('common.error')),
        })
      }
      throw error
    }
  }

  async function transition(action: WorkOrderAction, data: Record<string, unknown> = {}) {
    const workOrder = currentWorkOrder.value
    if (!workOrder?.id) return false

    try {
      const nextPayload = action === 'pause' ? String(data.reason || '') : undefined
      const updatedWorkOrder = await runTransition(workOrder.id, action, nextPayload)
      if (updatedWorkOrder) {
        Object.assign(workOrder, updatedWorkOrder)
      }
      return true
    } catch {
      return false
    }
  }

  watch(currentWorkOrder, (workOrder) => {
    void refreshWorkOrderSyncIssues(workOrder?.id)

    if (workOrder?.status === 'IN_PROGRESS') {
      startExecutionTimer(workOrder.started_at)
      return
    }

    stopExecutionTimer()
  }, { immediate: true })

  onMounted(() => {
    startFreshnessTimer()
    if (typeof window !== 'undefined') {
      window.addEventListener(SYNC_STATUS_EVENT_NAME, handleSyncStatusChange)
    }
  })

  onUnmounted(() => {
    stopExecutionTimer()
    stopFreshnessTimer()
    if (typeof window !== 'undefined') {
      window.removeEventListener(SYNC_STATUS_EVENT_NAME, handleSyncStatusChange)
    }
  })

  return {
    perms,
    isOnline,
    actionInProgress,
    syncInProgress,
    executionElapsedMinutes,
    loadedFromOffline,
    lastLoadedAt,
    syncStatus,
    syncBanner,
    isSyncBlocked,
    canSyncNow,
    isDataStale,
    freshnessCaption,
    canVerify,
    canClose,
    loadWorkOrder,
    getStatusColor,
    getStatusLabel,
    canTransition,
    transition,
    runTransition,
    syncNow,
    submitChecklistItems,
    startExecutionTimer,
    stopExecutionTimer,
  }
}
