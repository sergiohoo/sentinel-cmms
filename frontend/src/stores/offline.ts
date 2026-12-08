import { defineStore } from 'pinia'
import { ref } from 'vue'

import syncApi from '@/api/sync'
import db from '@/offline/db'
import {
    appendSyncActivity,
    downloadDataPackage,
    enqueue,
    fullSync,
    getLastSyncAttemptTime,
    getLastSyncBytes,
    getLastSyncTime,
    getLastSyncWasDelta,
    getLastSyncWasEmpty,
    getPendingCount,
    getSyncActivityLog,
    resetDeltaCursor,
    uploadPendingChanges,
} from '@/offline/syncEngine'
import type { SparePart, WorkOrderAction } from '@/types/domain'
import type {
    OfflineAiFeedbackPayload,
    OfflineAlertRecord,
    OfflineChecklistSavePayload,
    OfflineEquipmentRecord,
    OfflineLubricationExecutionPayload,
    OfflineLubricationPointRecord,
    OfflineLubricationRouteRecord,
    OfflineMeasurementPointRecord,
    OfflineMeterReadingPayload,
    OfflinePredictiveReadingPayload,
    OfflinePredictiveRouteRecord,
    OfflineWorkOrderRecord,
    SyncActivityRecord,
    SyncQueueRecord,
    SyncResolutionStrategy,
    SyncResult,
} from '@/types/offline'

export const useOfflineStore = defineStore('offline', () => {
  const syncing = ref(false)
  const lastSync = ref<string | null>(null)
  const lastSyncAttempt = ref<string | null>(null)
  const lastSyncBytes = ref<number | null>(null)
  const lastSyncWasDelta = ref(false)
  const lastSyncWasEmpty = ref(false)
  const pendingCount = ref(0)
  const conflictCount = ref(0)
  const failedCount = ref(0)
  const syncError = ref<string | null>(null)
  const activityLog = ref<SyncActivityRecord[]>([])

  async function refreshStatus() {
    const [
      pending,
      conflicts,
      failed,
      lastSyncedAt,
      lastAttemptAt,
      lastSyncErrorMeta,
      recentActivity,
      bytes,
      wasDelta,
      wasEmpty,
    ] = await Promise.all([
      getPendingCount(),
      db.syncQueue.where('sync_status').equals('CONFLICT').count(),
      db.syncQueue.where('sync_status').equals('FAILED').count(),
      getLastSyncTime(),
      getLastSyncAttemptTime(),
      db.syncMeta.get('lastSyncError'),
      getSyncActivityLog(12),
      getLastSyncBytes(),
      getLastSyncWasDelta(),
      getLastSyncWasEmpty(),
    ])

    pendingCount.value = pending
    conflictCount.value = conflicts
    failedCount.value = failed
    lastSync.value = typeof lastSyncedAt === 'string' ? lastSyncedAt : null
    lastSyncAttempt.value = typeof lastAttemptAt === 'string' ? lastAttemptAt : null
    lastSyncBytes.value = bytes
    lastSyncWasDelta.value = wasDelta
    lastSyncWasEmpty.value = wasEmpty
    activityLog.value = recentActivity
    syncError.value = conflicts > 0 || failed > 0
      ? (typeof lastSyncErrorMeta?.value === 'string' ? lastSyncErrorMeta.value : syncError.value)
      : null
  }

  async function forceFullResync(): Promise<SyncResult> {
    await resetDeltaCursor()
    return doFullSync()
  }

  async function doFullSync(): Promise<SyncResult> {
    syncing.value = true
    syncError.value = null
    try {
      const result = await fullSync()
      syncError.value = result.failCount > 0 ? (result.lastError || 'Some sync items still need attention') : null
      await refreshStatus()
      return result
    } catch (err) {
      syncError.value = err instanceof Error ? err.message : 'Sync failed'
      throw err
    } finally {
      syncing.value = false
    }
  }

  async function doDownload() {
    syncing.value = true
    syncError.value = null
    try {
      await downloadDataPackage()
      await refreshStatus()
    } catch (err) {
      syncError.value = err instanceof Error ? err.message : 'Download failed'
      throw err
    } finally {
      syncing.value = false
    }
  }

  async function doUpload(): Promise<SyncResult> {
    syncing.value = true
    syncError.value = null
    try {
      const result = await uploadPendingChanges()
      syncError.value = result.failCount > 0 ? (result.lastError || 'Some sync items still need attention') : null
      await refreshStatus()
      return result
    } catch (err) {
      syncError.value = err instanceof Error ? err.message : 'Upload failed'
      throw err
    } finally {
      syncing.value = false
    }
  }

  async function getWorkOrders(): Promise<OfflineWorkOrderRecord[]> {
    return db.workOrders.orderBy('window_ideal').toArray()
  }

  async function getWorkOrder(id: string): Promise<OfflineWorkOrderRecord | null> {
    const wo = await db.workOrders.get(id)
    if (!wo) return null

    const snapshotProcedureId = (wo._raw?.procedure_snapshot_detail as { procedure_id?: string } | undefined)?.procedure_id
      || (wo._raw?.procedure ? String(wo._raw.procedure) : null)
    if (snapshotProcedureId) {
      const proc = await db.procedures.get(snapshotProcedureId)
      if (proc) {
        const steps = await db.checklistTemplates.where('procedure_id').equals(proc.id).sortBy('order')
        wo.procedure_snapshot_detail = {
          ...(proc._raw || proc),
          procedure_id: proc.id,
          steps,
        } as unknown as OfflineWorkOrderRecord['procedure_snapshot_detail']
      }
    }

    wo.checklist_responses = await db.checklistResponses.where('work_order_id').equals(id).toArray()
    return wo
  }

  async function getEquipment(id: string): Promise<OfflineEquipmentRecord | Record<string, unknown> | undefined> {
    const eq = await db.equipment.get(id)
    return eq?._raw || eq
  }

  async function getEquipmentByQr(qrCode: string): Promise<OfflineEquipmentRecord | undefined> {
    return db.equipment.where('qr_code').equals(qrCode).first()
  }

  async function getSpareParts(): Promise<SparePart[]> {
    return db.spareParts.toArray()
  }

  async function saveChecklistResponse(workOrderId: string, responseData: OfflineChecklistSavePayload) {
    const localUpdatedAt = new Date().toISOString()
    const id = `${responseData.template_id}_${workOrderId}`
    const [existingResponse, workOrder] = await Promise.all([
      db.checklistResponses.get(id),
      db.workOrders.get(workOrderId),
    ])
    const syncBaseUpdatedAt = String(
      responseData.client_updated_at
      || existingResponse?.client_updated_at
      || existingResponse?.completed_at
      || workOrder?.updated_at
      || workOrder?.created_at
      || localUpdatedAt,
    )

    await db.checklistResponses.put({
      id,
      work_order_id: workOrderId,
      template_id: responseData.template_id,
      value_check: responseData.value_check,
      value_numeric: responseData.value_numeric,
      value_text: responseData.value_text,
      value_photo: responseData.value_photo || null,
      notes: responseData.notes,
      started_at: responseData.started_at,
      duration_minutes: responseData.duration_minutes,
      completed_at: localUpdatedAt,
      client_updated_at: localUpdatedAt,
      synced: false,
    })

    if (responseData.value_photo) {
      await db.offlinePhotos.put({
        id,
        work_order_id: workOrderId,
        template_id: responseData.template_id,
        photo: responseData.value_photo,
        created_at: localUpdatedAt,
      })
    }

    await enqueue('checklist_response', workOrderId, {
      ...responseData,
      client_updated_at: syncBaseUpdatedAt,
    })
    await refreshStatus()
  }

  async function saveWorkOrderStatus(workOrderId: string, action: WorkOrderAction, data: Record<string, unknown> = {}) {
    const localUpdatedAt = new Date().toISOString()
    const workOrder = await db.workOrders.get(workOrderId)
    const statusMap: Record<string, string> = {
      start: 'IN_PROGRESS',
      pause: 'ON_HOLD',
      complete: 'COMPLETED',
      close: 'CLOSED',
    }
    const syncBaseUpdatedAt = typeof data.client_updated_at === 'string'
      ? data.client_updated_at
      : String(workOrder?.updated_at || workOrder?.created_at || localUpdatedAt)
    const payloadData = { ...data }
    delete payloadData.client_updated_at

    if (statusMap[action]) {
      const localPatch: Record<string, unknown> = { status: statusMap[action], updated_at: localUpdatedAt }
      if (action === 'start') localPatch.started_at = localUpdatedAt
      if (action === 'complete') localPatch.completed_at = localUpdatedAt
      if (action === 'close') localPatch.closed_at = localUpdatedAt
      await db.workOrders.update(workOrderId, localPatch)
    }

    await enqueue('work_order_status', workOrderId, {
      action,
      data: payloadData,
      client_updated_at: syncBaseUpdatedAt,
    })
    await refreshStatus()
  }

  async function saveMeterReading(equipmentId: string, readingData: OfflineMeterReadingPayload) {
    const id = crypto.randomUUID()
    const clientUpdatedAt = new Date().toISOString()

    await db.meterReadings.put({
      id,
      meter_id: readingData.meter || equipmentId,
      value: readingData.value,
      reading_date: readingData.reading_date || clientUpdatedAt,
      client_updated_at: clientUpdatedAt,
      synced: false,
    })

    await enqueue('meter_reading', id, {
      equipment_id: equipmentId,
      data: readingData,
      client_updated_at: clientUpdatedAt,
    })
    await refreshStatus()
  }

  async function saveLubricationExecution(executionData: OfflineLubricationExecutionPayload) {
    const id = crypto.randomUUID()
    await db.lubricationExecutions.put({
      id,
      point_id: executionData.point,
      executed_at: executionData.executed_at || new Date().toISOString(),
      status: executionData.status,
      quantity_applied: executionData.quantity_applied,
      synced: false,
    })
    await enqueue('lubrication_execution', id, executionData)
    await refreshStatus()
  }

  async function getLubricationRoutes(): Promise<OfflineLubricationRouteRecord[]> {
    return db.lubricationRoutes.toArray()
  }

  async function getLubricationPoints(equipmentId?: string): Promise<OfflineLubricationPointRecord[]> {
    if (equipmentId) {
      return db.lubricationPoints.where('equipment_id').equals(equipmentId).toArray()
    }
    return db.lubricationPoints.toArray()
  }

  async function savePredictiveReading(readingData: OfflinePredictiveReadingPayload) {
    const id = crypto.randomUUID()
    await db.predictiveReadings.put({
      id,
      point_id: readingData.point,
      value: readingData.value,
      reading_date: readingData.reading_date || new Date().toISOString(),
      synced: false,
    })
    await enqueue('predictive_reading', id, readingData)
    await refreshStatus()
  }

  async function getPredictiveRoutes(): Promise<OfflinePredictiveRouteRecord[]> {
    return db.predictiveRoutes.toArray()
  }

  async function getMeasurementPoints(equipmentId?: string): Promise<OfflineMeasurementPointRecord[]> {
    if (equipmentId) {
      return db.measurementPoints.where('equipment_id').equals(equipmentId).toArray()
    }
    return db.measurementPoints.toArray()
  }

  async function getAlerts(): Promise<OfflineAlertRecord[]> {
    return db.alerts.where('is_resolved').equals(0).toArray()
  }

  async function recordAiFeedback(feedbackData: OfflineAiFeedbackPayload): Promise<string> {
    const id = crypto.randomUUID()
    const createdAt = new Date().toISOString()
    await db.aiFeedback.put({
      id,
      ...feedbackData,
      created_at: createdAt,
      synced: false,
    })
    await enqueue('ai_feedback', id, {
      ...feedbackData,
      created_at: createdAt,
    })
    await refreshStatus()
    return id
  }

  async function getSyncIssues(statuses: Array<'CONFLICT' | 'FAILED'> = ['CONFLICT', 'FAILED']): Promise<SyncQueueRecord[]> {
    const issues = await db.syncQueue.where('sync_status').anyOf(statuses).sortBy('created_at')
    return issues.reverse()
  }

  async function getWorkOrderSyncIssues(workOrderId: string): Promise<SyncQueueRecord[]> {
    const issues = await getSyncIssues()
    return issues.filter((item) =>
      ['work_order_status', 'checklist_response'].includes(item.entity_type)
      && String(item.entity_id || '') === String(workOrderId),
    )
  }

  async function retrySyncItem(localId: number) {
    await db.syncQueue.update(localId, {
      sync_status: 'PENDING',
      retry_count: 0,
      last_error: null,
    })
    await refreshStatus()
  }

  async function resolveSyncConflict(localId: number, resolution: SyncResolutionStrategy) {
    const item = await db.syncQueue.get(localId) as SyncQueueRecord | undefined
    if (!item) return

    const serverPayload = item.conflict_resolution?.server_payload
    const backendQueueId = serverPayload && typeof serverPayload === 'object'
      ? (serverPayload as Record<string, unknown>).queue_id
      : null

    if (backendQueueId) {
      try {
        await syncApi.resolveConflict({ queue_id: backendQueueId, resolution })
      } catch {
        // Best effort only — the local resolution remains the source of truth offline.
      }
    }

    if (resolution === 'accept_server') {
      await db.syncQueue.delete(localId)
      await downloadDataPackage()
      syncError.value = null
    } else {
      const nextPayload = {
        ...(item.payload as Record<string, unknown>),
        force_override: true,
      } as Record<string, unknown> & { data?: Record<string, unknown> }

      if (typeof nextPayload.data === 'object' && nextPayload.data !== null) {
        nextPayload.data = {
          ...(nextPayload.data as Record<string, unknown>),
          force_override: true,
        }
      }

      await db.syncQueue.update(localId, {
        payload: nextPayload as SyncQueueRecord['payload'],
        sync_status: 'PENDING',
        retry_count: 0,
        last_error: null,
        conflict_resolution: {
          ...item.conflict_resolution,
          resolution,
          error: null,
        },
      })

      try {
        await doUpload()
      } catch {
        // Keep the issue visible if the retry still fails.
      }
    }

    await appendSyncActivity({
      level: resolution === 'accept_server' ? 'warning' : 'success',
      event: 'conflict_resolved',
      entity_type: item.entity_type,
      entity_id: item.entity_id,
      detail: resolution === 'accept_server'
        ? 'Server version accepted during conflict review'
        : 'Local version kept and requeued for sync',
    })

    await refreshStatus()
  }

  async function discardSyncItem(localId: number) {
    await db.syncQueue.delete(localId)
    await refreshStatus()
  }

  return {
    syncing,
    lastSync,
    lastSyncAttempt,
    lastSyncBytes,
    lastSyncWasDelta,
    lastSyncWasEmpty,
    pendingCount,
    conflictCount,
    failedCount,
    syncError,
    activityLog,
    refreshStatus,
    doFullSync,
    forceFullResync,
    doDownload,
    doUpload,
    getWorkOrders,
    getWorkOrder,
    getEquipment,
    getEquipmentByQr,
    getSpareParts,
    saveChecklistResponse,
    saveWorkOrderStatus,
    saveMeterReading,
    saveLubricationExecution,
    getLubricationRoutes,
    getLubricationPoints,
    savePredictiveReading,
    getPredictiveRoutes,
    getMeasurementPoints,
    getAlerts,
    recordAiFeedback,
    getSyncIssues,
    getWorkOrderSyncIssues,
    retrySyncItem,
    resolveSyncConflict,
    discardSyncItem,
  }
})
