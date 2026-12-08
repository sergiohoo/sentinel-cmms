import type { AxiosError } from 'axios'

import apiClient from '@/api/client'
import workOrdersApi from '@/api/workOrders'
import type { ApiError, EquipmentDetail, SparePart, WorkOrder } from '@/types/domain'
import type {
    OfflineAiFeedbackPayload,
    OfflineAlertRecord,
    OfflineChecklistSavePayload,
    OfflineLubricationExecutionPayload,
    OfflineLubricationPointRecord,
    OfflineLubricationRouteRecord,
    OfflineMeasurementPointRecord,
    OfflineMeterReadingQueuePayload,
    OfflinePredictiveReadingPayload,
    OfflinePredictiveRouteRecord,
    OfflineWorkOrderStatusPayload,
    StoredSyncQueueItem,
    SyncActivityRecord,
    SyncQueuePayload,
    SyncResult,
} from '@/types/offline'

import db from './db'

type DownloadDataPackage = {
  work_orders?: WorkOrder[]
  equipment?: EquipmentDetail[]
  spare_parts?: SparePart[]
  failure_codes?: Record<string, unknown>[]
  cause_codes?: Record<string, unknown>[]
  remedy_codes?: Record<string, unknown>[]
  downloaded_at?: string
  schema_version?: number
  is_delta?: boolean
  since?: string | null
  server_time?: string
  deleted_ids?: Record<string, string[]>
}

/** Bump when the client reader can no longer merge an older server payload. */
const CLIENT_SYNC_SCHEMA_VERSION = 4

const DELETED_IDS_TABLE_MAP = {
  work_orders: 'workOrders',
  equipment: 'equipment',
  spare_parts: 'spareParts',
  failure_codes: 'failureCodes',
  cause_codes: 'causeCodes',
  remedy_codes: 'remedyCodes',
} as const

export const SYNC_STATUS_EVENT_NAME = 'sentinel:sync-status'

const UPSERT_QUEUE_ENTITY_TYPES = new Set(['checklist_response', 'work_order_status'])
const SYNC_ACTIVITY_LIMIT = 200
const RETRY_BACKOFF_MS = [30_000, 120_000, 600_000, 3_600_000, 21_600_000] // 30s, 2m, 10m, 1h, 6h
const MAX_RETRIES = 5
let activeDownloadPromise: Promise<void> | null = null
let activeUploadPromise: Promise<SyncResult> | null = null
let retryTimerId: ReturnType<typeof setTimeout> | null = null

/**
 * Schedule an automatic retry with exponential backoff + jitter.
 * Only one timer runs at a time — subsequent calls reset it to the
 * shortest pending delay so the most-urgent retry wins.
 */
function scheduleRetry(retryNumber: number) {
  const baseDelay = RETRY_BACKOFF_MS[Math.min(retryNumber - 1, RETRY_BACKOFF_MS.length - 1)]
  const jitter = Math.round(baseDelay * 0.2 * (Math.random() - 0.5)) // ±10%
  const delay = baseDelay + jitter

  if (retryTimerId !== null) clearTimeout(retryTimerId)
  retryTimerId = setTimeout(() => {
    retryTimerId = null
    void uploadPendingChanges()
  }, delay)
}

function resolveConflictWithLastWriteWins(localItem: StoredSyncQueueItem, serverPayload: Record<string, unknown> = {}) {
  const localTs = new Date(localItem.client_updated_at || localItem.created_at || 0).getTime()
  const serverTs = new Date(
    String(serverPayload.server_updated_at || serverPayload.updated_at || 0),
  ).getTime()
  return localTs >= serverTs ? 'accept_local' : 'accept_server'
}

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  return String(error)
}

function isSyncActivityRecord(value: unknown): value is SyncActivityRecord {
  return typeof value === 'object'
    && value !== null
    && typeof (value as SyncActivityRecord).id === 'string'
    && typeof (value as SyncActivityRecord).created_at === 'string'
    && typeof (value as SyncActivityRecord).event === 'string'
    && typeof (value as SyncActivityRecord).level === 'string'
}

function getSyncActivityAction(entityType: string, payload?: SyncQueuePayload | Record<string, unknown>) {
  if (entityType !== 'work_order_status' || !payload || typeof payload !== 'object') {
    return null
  }

  const action = (payload as OfflineWorkOrderStatusPayload).action
  return typeof action === 'string' ? action : null
}

function shouldRecordDetailedActivity(entityType: string) {
  return entityType !== 'checklist_response'
}

async function readSyncActivityLog(): Promise<SyncActivityRecord[]> {
  const activityMeta = await db.syncMeta.get('syncActivityLog')
  if (!Array.isArray(activityMeta?.value)) {
    return []
  }
  return activityMeta.value.filter(isSyncActivityRecord)
}

async function recordSyncActivity(entry: Omit<SyncActivityRecord, 'id' | 'created_at'> & { created_at?: string }) {
  const previousEntries = await readSyncActivityLog()
  const activityEntry: SyncActivityRecord = {
    id: crypto.randomUUID(),
    created_at: entry.created_at || new Date().toISOString(),
    level: entry.level,
    event: entry.event,
    entity_type: entry.entity_type || null,
    entity_id: entry.entity_id || null,
    action: entry.action || null,
    detail: entry.detail || null,
  }

  await db.syncMeta.put({
    key: 'syncActivityLog',
    value: [activityEntry, ...previousEntries].slice(0, SYNC_ACTIVITY_LIMIT),
  })
}

function emitSyncStatusEvent(detail: Record<string, unknown>) {
  if (typeof window === 'undefined' || typeof window.dispatchEvent !== 'function') {
    return
  }

  window.dispatchEvent(new CustomEvent(SYNC_STATUS_EVENT_NAME, { detail }))
}

function extractResults<T>(data?: T[] | { results?: T[] } | null): T[] {
  if (!data) return []
  return Array.isArray(data) ? data : data.results || []
}

function shouldReplaceQueuedItem(entityType: string) {
  return UPSERT_QUEUE_ENTITY_TYPES.has(entityType)
}

async function findQueuedItemToReplace(entityType: string, entityId: string, payload: SyncQueuePayload) {
  const existingItems = await db.syncQueue.where('entity_type').equals(entityType).toArray() as StoredSyncQueueItem[]

  return [...existingItems]
    .reverse()
    .find((item) => {
      if (item.entity_id !== entityId || !['PENDING', 'FAILED'].includes(item.sync_status)) {
        return false
      }

      if (entityType !== 'checklist_response') {
        return true
      }

      const existingPayload = item.payload as OfflineChecklistSavePayload
      const nextPayload = payload as OfflineChecklistSavePayload
      return existingPayload.template_id === nextPayload.template_id
    })
}

async function _readLastSyncAt(): Promise<string | null> {
  const entry = await db.syncMeta.get('lastSyncAt')
  return typeof entry?.value === 'string' ? entry.value : null
}

function _estimateResponseBytes(
  response: { data: unknown, headers?: Record<string, unknown> },
): number {
  const header = response.headers
    ? response.headers['content-length'] ?? response.headers['Content-Length']
    : null
  if (typeof header === 'string') {
    const parsed = Number.parseInt(header, 10)
    if (Number.isFinite(parsed) && parsed >= 0) return parsed
  }
  try {
    return new TextEncoder().encode(JSON.stringify(response.data ?? {})).byteLength
  } catch {
    return 0
  }
}

export async function downloadDataPackage(): Promise<void> {
  if (activeDownloadPromise) return activeDownloadPromise

  activeDownloadPromise = (async () => {
    const storedSchemaEntry = await db.syncMeta.get('syncSchemaVersion')
    const storedSchemaVersion = typeof storedSchemaEntry?.value === 'number'
      ? storedSchemaEntry.value
      : null

    let sinceParam = await _readLastSyncAt()
    if (storedSchemaVersion !== null && storedSchemaVersion !== CLIENT_SYNC_SCHEMA_VERSION) {
      sinceParam = null
    }

    const performRequest = (cursor: string | null) =>
      apiClient.get<DownloadDataPackage>('/sync/download/', {
        params: cursor ? { since: cursor } : undefined,
      })

    let response = await performRequest(sinceParam)
    let data = response.data
    const serverSchemaVersion = typeof data?.schema_version === 'number'
      ? data.schema_version
      : null

    if (
      sinceParam
      && serverSchemaVersion !== null
      && storedSchemaVersion !== null
      && serverSchemaVersion !== storedSchemaVersion
    ) {
      // Server schema moved under us while we were mid-cursor — refetch full.
      sinceParam = null
      response = await performRequest(null)
      data = response.data
    }

    const isDelta = Boolean(data?.is_delta) && sinceParam !== null
    const snapshotWorkOrders = extractResults(data?.work_orders)
    const snapshotEquipment = extractResults(data?.equipment)
    const snapshotSpareParts = extractResults(data?.spare_parts)

    if (isDelta) {
      if (data?.deleted_ids) {
        await _applyDeletedIds(data.deleted_ids)
      }
      if (snapshotWorkOrders.length > 0) {
        await _mergeDownloadedWorkOrders(snapshotWorkOrders)
      }
      if (snapshotEquipment.length > 0) {
        await _mergeDownloadedEquipment(snapshotEquipment)
      }
      if (snapshotSpareParts.length > 0) {
        await _mergeDownloadedSpareParts(snapshotSpareParts)
      }
      if (
        (data?.failure_codes && data.failure_codes.length > 0)
        || (data?.cause_codes && data.cause_codes.length > 0)
        || (data?.remedy_codes && data.remedy_codes.length > 0)
      ) {
        await _mergeDownloadedCodes(data.failure_codes, data.cause_codes, data.remedy_codes)
      }
    } else {
      if (snapshotWorkOrders.length > 0) {
        await _storeDownloadedWorkOrders(snapshotWorkOrders)
      } else {
        await _downloadWorkOrders()
      }

      if (snapshotEquipment.length > 0) {
        await _storeDownloadedEquipment(snapshotEquipment)
      }

      if (snapshotSpareParts.length > 0) {
        await _storeDownloadedSpareParts(snapshotSpareParts)
      } else {
        await _downloadSpareParts()
      }

      if (data?.failure_codes || data?.cause_codes || data?.remedy_codes) {
        await _storeDownloadedCodes(data.failure_codes, data.cause_codes, data.remedy_codes)
      } else {
        await _downloadCodes()
      }
    }

    await _downloadLubrication()
    await _downloadPredictive()
    await _downloadAlerts()

    const downloadedAt = data?.downloaded_at || new Date().toISOString()
    const nextCursor = data?.server_time || downloadedAt
    const payloadBytes = _estimateResponseBytes(response)
    const wasEmptyDelta = isDelta
      && snapshotWorkOrders.length === 0
      && snapshotEquipment.length === 0
      && snapshotSpareParts.length === 0
      && (data?.failure_codes?.length ?? 0) === 0
      && (data?.cause_codes?.length ?? 0) === 0
      && (data?.remedy_codes?.length ?? 0) === 0
      && _deletedIdsIsEmpty(data?.deleted_ids)

    await db.syncMeta.put({ key: 'lastDownload', value: downloadedAt })
    await db.syncMeta.put({ key: 'lastSyncAt', value: nextCursor })
    await db.syncMeta.put({ key: 'lastSyncBytes', value: payloadBytes })
    await db.syncMeta.put({ key: 'lastSyncWasDelta', value: isDelta })
    await db.syncMeta.put({ key: 'lastSyncWasEmpty', value: wasEmptyDelta })
    if (serverSchemaVersion !== null) {
      await db.syncMeta.put({ key: 'syncSchemaVersion', value: serverSchemaVersion })
    }

    await recordSyncActivity({
      level: 'success',
      event: 'download_completed',
      detail: isDelta
        ? (wasEmptyDelta
          ? 'Delta sync: no changes since last check'
          : `Delta sync: ${snapshotWorkOrders.length} work orders refreshed`)
        : (snapshotWorkOrders.length > 0
          ? `${snapshotWorkOrders.length} cached work orders refreshed`
          : 'Offline snapshot refreshed from live endpoints'),
    })
    emitSyncStatusEvent({
      type: 'download-completed',
      workOrderCount: snapshotWorkOrders.length,
      isDelta,
      payloadBytes,
    })
  })()

  try {
    await activeDownloadPromise
  } finally {
    activeDownloadPromise = null
  }
}

async function _mergeDownloadedWorkOrders(wos: WorkOrder[]) {
  // Merge semantics: never clear the table so work orders deleted locally
  // (or simply absent from this delta window) remain untouched.
  for (const wo of wos) {
    await db.workOrders.put({
      id: wo.id,
      number: wo.number,
      title: wo.title,
      description: wo.description,
      status: wo.status,
      priority: wo.priority,
      maintenance_type: wo.maintenance_type,
      division: typeof wo.division === 'string' ? wo.division : null,
      division_name: typeof wo.division_name === 'string' ? wo.division_name : null,
      assigned_to: wo.assigned_to,
      assigned_to_name: wo.assigned_to_name,
      equipment_id: wo.equipment,
      equipment_code: wo.equipment_code,
      equipment_name: wo.equipment_name,
      window_start: wo.window_start,
      window_ideal: wo.window_ideal,
      window_end: wo.window_end,
      window_status: wo.window_status,
      required_ppe: Array.isArray(wo.required_ppe) ? wo.required_ppe : (wo.procedure_snapshot_detail?.required_ppe || []),
      checklist_progress: wo.checklist_progress || null,
      requires_oem: Boolean(wo.requires_oem),
      estimated_hours: wo.estimated_hours,
      actual_hours: wo.actual_hours,
      started_at: wo.started_at,
      completed_at: wo.completed_at,
      updated_at: typeof wo.updated_at === 'string' ? wo.updated_at : null,
      created_at: String(wo.created_at || ''),
      _raw: wo,
    })

    if (wo.procedure_snapshot_detail) {
      const snap = wo.procedure_snapshot_detail
      await db.procedures.put({
        id: snap.procedure_id,
        name: snap.name,
        estimated_duration_minutes: snap.estimated_duration_minutes,
        required_ppe: snap.required_ppe,
        safety_permits: snap.safety_permits,
        required_tools: snap.required_tools,
        _raw: snap as unknown as Record<string, unknown>,
      })
      for (const step of snap.steps || []) {
        await db.checklistTemplates.put({
          id: step.id,
          procedure_id: snap.procedure_id,
          order: step.order,
          description: step.description,
          step_type: step.step_type,
          min_value: step.min_value,
          max_value: step.max_value,
          unit: step.unit,
          options: step.options,
          is_required: step.is_required,
          safety_note: step.safety_note,
          depends_on: step.depends_on,
          can_generate_work_order: step.can_generate_work_order,
          wo_generation_condition: step.wo_generation_condition,
          wo_template_title: step.wo_template_title,
          wo_template_priority: step.wo_template_priority,
          wo_template_type: step.wo_template_type,
          estimated_duration_minutes: step.estimated_duration_minutes,
          group_name: step.group_name,
        })
      }
    }

    for (const resp of wo.checklist_responses || []) {
      await db.checklistResponses.put({
        id: resp.id || `${wo.id}_${resp.template?.id || resp.template_id}`,
        work_order_id: wo.id,
        template_id: resp.template?.id || resp.template_id,
        value_check: resp.value_check,
        value_numeric: resp.value_numeric,
        value_text: resp.value_text,
        value_photo: resp.value_photo ?? null,
        notes: resp.notes,
        started_at: resp.started_at,
        duration_minutes: resp.duration_minutes,
        completed_at: resp.completed_at,
        is_within_spec: resp.is_within_spec,
        synced: true,
      })
    }
  }
}

async function _mergeDownloadedEquipment(equipmentList: EquipmentDetail[]) {
  for (const eq of equipmentList) {
    await db.equipment.put({
      id: eq.id,
      code: eq.code,
      name: eq.name,
      brand: eq.brand,
      model: eq.model,
      status: eq.status,
      criticality: eq.criticality,
      area_id: null,
      area_name: eq.area_name,
      qr_code: eq.qr_code,
      _raw: eq as unknown as Record<string, unknown>,
    })
  }
}

async function _mergeDownloadedSpareParts(spareParts: SparePart[]) {
  for (const sp of spareParts) {
    await db.spareParts.put({
      id: sp.id,
      sku: sp.sku,
      part_number: sp.part_number,
      name: sp.name,
      category: sp.category,
      unit_of_measure: sp.unit_of_measure,
      unit_cost: sp.unit_cost,
    })
  }
}

async function _mergeDownloadedCodes(
  failureCodes: Record<string, unknown>[] = [],
  causeCodes: Record<string, unknown>[] = [],
  remedyCodes: Record<string, unknown>[] = [],
) {
  for (const item of failureCodes) await db.failureCodes.put(item)
  for (const item of causeCodes) await db.causeCodes.put(item)
  for (const item of remedyCodes) await db.remedyCodes.put(item)
}

async function _applyDeletedIds(deleted: Record<string, string[]>) {
  for (const [payloadKey, ids] of Object.entries(deleted)) {
    const tableName = (DELETED_IDS_TABLE_MAP as Record<string, keyof typeof db>)[payloadKey]
    if (!tableName || !Array.isArray(ids) || ids.length === 0) continue
    const table = (db as unknown as Record<string, { bulkDelete?: (k: string[]) => Promise<unknown>, delete: (k: string) => Promise<unknown> }>)[tableName]
    if (!table) continue
    if (typeof table.bulkDelete === 'function') {
      await table.bulkDelete(ids)
    } else {
      for (const id of ids) await table.delete(id)
    }
  }
}

function _deletedIdsIsEmpty(deleted?: Record<string, string[]>): boolean {
  if (!deleted) return true
  for (const ids of Object.values(deleted)) {
    if (Array.isArray(ids) && ids.length > 0) return false
  }
  return true
}

async function _storeDownloadedWorkOrders(wos: WorkOrder[]) {
  await db.workOrders.clear()
  await db.procedures.clear()
  await db.checklistTemplates.clear()
  await db.checklistResponses.clear()

  for (const wo of wos) {
    await db.workOrders.put({
      id: wo.id,
      number: wo.number,
      title: wo.title,
      description: wo.description,
      status: wo.status,
      priority: wo.priority,
      maintenance_type: wo.maintenance_type,
      division: typeof wo.division === 'string' ? wo.division : null,
      division_name: typeof wo.division_name === 'string' ? wo.division_name : null,
      assigned_to: wo.assigned_to,
      assigned_to_name: wo.assigned_to_name,
      equipment_id: wo.equipment,
      equipment_code: wo.equipment_code,
      equipment_name: wo.equipment_name,
      window_start: wo.window_start,
      window_ideal: wo.window_ideal,
      window_end: wo.window_end,
      window_status: wo.window_status,
      required_ppe: Array.isArray(wo.required_ppe) ? wo.required_ppe : (wo.procedure_snapshot_detail?.required_ppe || []),
      checklist_progress: wo.checklist_progress || null,
      requires_oem: Boolean(wo.requires_oem),
      estimated_hours: wo.estimated_hours,
      actual_hours: wo.actual_hours,
      started_at: wo.started_at,
      completed_at: wo.completed_at,
      updated_at: typeof wo.updated_at === 'string' ? wo.updated_at : null,
      created_at: String(wo.created_at || ''),
      _raw: wo,
    })

    if (wo.procedure_snapshot_detail) {
      const snap = wo.procedure_snapshot_detail
      await db.procedures.put({
        id: snap.procedure_id,
        name: snap.name,
        estimated_duration_minutes: snap.estimated_duration_minutes,
        required_ppe: snap.required_ppe,
        safety_permits: snap.safety_permits,
        required_tools: snap.required_tools,
        _raw: snap as unknown as Record<string, unknown>,
      })

      for (const step of snap.steps || []) {
        await db.checklistTemplates.put({
          id: step.id,
          procedure_id: snap.procedure_id,
          order: step.order,
          description: step.description,
          step_type: step.step_type,
          min_value: step.min_value,
          max_value: step.max_value,
          unit: step.unit,
          options: step.options,
          is_required: step.is_required,
          safety_note: step.safety_note,
          depends_on: step.depends_on,
          can_generate_work_order: step.can_generate_work_order,
          wo_generation_condition: step.wo_generation_condition,
          wo_template_title: step.wo_template_title,
          wo_template_priority: step.wo_template_priority,
          wo_template_type: step.wo_template_type,
          estimated_duration_minutes: step.estimated_duration_minutes,
          group_name: step.group_name,
        })
      }
    }

    for (const resp of wo.checklist_responses || []) {
      await db.checklistResponses.put({
        id: resp.id || `${wo.id}_${resp.template?.id || resp.template_id}`,
        work_order_id: wo.id,
        template_id: resp.template?.id || resp.template_id,
        value_check: resp.value_check,
        value_numeric: resp.value_numeric,
        value_text: resp.value_text,
        value_photo: resp.value_photo ?? null,
        notes: resp.notes,
        started_at: resp.started_at,
        duration_minutes: resp.duration_minutes,
        completed_at: resp.completed_at,
        is_within_spec: resp.is_within_spec,
        synced: true,
      })
    }
  }
}

async function _storeDownloadedEquipment(equipmentList: EquipmentDetail[]) {
  await db.equipment.clear()
  for (const eq of equipmentList) {
    await db.equipment.put({
      id: eq.id,
      code: eq.code,
      name: eq.name,
      brand: eq.brand,
      model: eq.model,
      status: eq.status,
      criticality: eq.criticality,
      area_id: null,
      area_name: eq.area_name,
      qr_code: eq.qr_code,
      _raw: eq as unknown as Record<string, unknown>,
    })
  }
}

async function _storeDownloadedSpareParts(spareParts: SparePart[]) {
  await db.spareParts.clear()
  for (const sp of spareParts) {
    await db.spareParts.put({
      id: sp.id,
      sku: sp.sku,
      part_number: sp.part_number,
      name: sp.name,
      category: sp.category,
      unit_of_measure: sp.unit_of_measure,
      unit_cost: sp.unit_cost,
    })
  }
}

async function _storeDownloadedCodes(
  failureCodes: Record<string, unknown>[] = [],
  causeCodes: Record<string, unknown>[] = [],
  remedyCodes: Record<string, unknown>[] = [],
) {
  await db.failureCodes.clear()
  await db.causeCodes.clear()
  await db.remedyCodes.clear()

  for (const item of failureCodes) await db.failureCodes.put(item)
  for (const item of causeCodes) await db.causeCodes.put(item)
  for (const item of remedyCodes) await db.remedyCodes.put(item)
}

async function _downloadWorkOrders() {
  const { data } = await apiClient.get('/work-orders/', {
    params: { page_size: 100 },
  })

  const wos = extractResults<WorkOrder>(data as WorkOrder[] | { results?: WorkOrder[] })
  await db.workOrders.clear()

  for (const wo of wos) {
    await db.workOrders.put({
      id: wo.id,
      number: wo.number,
      title: wo.title,
      description: wo.description,
      status: wo.status,
      priority: wo.priority,
      maintenance_type: wo.maintenance_type,
      division: typeof wo.division === 'string' ? wo.division : null,
      division_name: typeof wo.division_name === 'string' ? wo.division_name : null,
      assigned_to: wo.assigned_to,
      assigned_to_name: wo.assigned_to_name,
      equipment_id: wo.equipment,
      equipment_code: wo.equipment_code,
      equipment_name: wo.equipment_name,
      window_start: wo.window_start,
      window_ideal: wo.window_ideal,
      window_end: wo.window_end,
      window_status: wo.window_status,
      required_ppe: Array.isArray(wo.required_ppe) ? wo.required_ppe : (wo.procedure_snapshot_detail?.required_ppe || []),
      checklist_progress: wo.checklist_progress || null,
      requires_oem: Boolean(wo.requires_oem),
      estimated_hours: wo.estimated_hours,
      updated_at: typeof wo.updated_at === 'string' ? wo.updated_at : null,
      created_at: wo.created_at,
      _raw: wo,
    })

    try {
      const { data: detail } = await apiClient.get(`/work-orders/${wo.id}/`)
      if (detail.procedure_snapshot_detail) {
        const snap = detail.procedure_snapshot_detail
        await db.procedures.put({
          id: snap.procedure_id,
          plan_id: detail.plan,
          name: snap.name,
          estimated_duration_minutes: snap.estimated_duration_minutes,
          required_ppe: snap.required_ppe,
          safety_permits: snap.safety_permits,
          required_tools: snap.required_tools,
          _raw: snap as unknown as Record<string, unknown>,
        })
        for (const step of snap.steps || []) {
          await db.checklistTemplates.put({
            id: step.id,
            procedure_id: snap.procedure_id,
            order: step.order,
            description: step.description,
            step_type: step.step_type,
            min_value: step.min_value,
            max_value: step.max_value,
            unit: step.unit,
            options: step.options,
            is_required: step.is_required,
            safety_note: step.safety_note,
          })
        }
      }
      for (const resp of detail.checklist_responses || []) {
        await db.checklistResponses.put({
          id: resp.id,
          work_order_id: wo.id,
          template_id: resp.template?.id,
          value_check: resp.value_check,
          value_numeric: resp.value_numeric,
          value_text: resp.value_text,
          is_within_spec: resp.is_within_spec,
          completed_at: resp.completed_at,
          synced: true,
        })
      }
    } catch {
      // Keep the list data even if a detail request fails.
    }
  }

  const equipmentIds = [...new Set(wos.map(wo => wo.equipment).filter(Boolean))] as string[]
  await db.equipment.clear()
  for (const eqId of equipmentIds) {
    try {
      const { data: eq } = await apiClient.get(`/equipment/${eqId}/`)
      await db.equipment.put({
        id: eq.id,
        code: eq.code,
        name: eq.name,
        brand: eq.brand,
        model: eq.model,
        status: eq.status,
        criticality: eq.criticality,
        area_id: eq.area,
        area_name: eq.area_name,
        qr_code: eq.qr_code,
        _raw: eq as Record<string, unknown>,
      })
    } catch {
      // Skip broken equipment fetches.
    }
  }
}

async function _downloadSpareParts() {
  try {
    const { data } = await apiClient.get('/spare-parts/', { params: { page_size: 200 } })
    const spareParts = extractResults<SparePart>(data as SparePart[] | { results?: SparePart[] })
    await db.spareParts.clear()
    for (const sp of spareParts) {
      await db.spareParts.put({
        id: sp.id,
        sku: sp.sku,
        part_number: sp.part_number,
        name: sp.name,
        category: sp.category,
        unit_of_measure: sp.unit_of_measure,
        unit_cost: sp.unit_cost,
      })
    }
  } catch {
    // Non-critical download.
  }
}

async function _downloadCodes() {
  try {
    const [fc, cc, rc] = await Promise.all([
      apiClient.get('/failure-codes/', { params: { page_size: 100 } }),
      apiClient.get('/cause-codes/', { params: { page_size: 100 } }),
      apiClient.get('/remedy-codes/', { params: { page_size: 100 } }),
    ])
    await db.failureCodes.clear()
    await db.causeCodes.clear()
    await db.remedyCodes.clear()
    for (const item of fc.data.results || fc.data) await db.failureCodes.put(item)
    for (const item of cc.data.results || cc.data) await db.causeCodes.put(item)
    for (const item of rc.data.results || rc.data) await db.remedyCodes.put(item)
  } catch {
    // Non-critical download.
  }
}

async function _downloadLubrication() {
  try {
    const [routesResp, pointsResp, lubsResp] = await Promise.all([
      apiClient.get('/lubrication/routes/', { params: { page_size: 50 } }),
      apiClient.get('/lubrication/points/', { params: { page_size: 200 } }),
      apiClient.get('/lubrication/lubricants/', { params: { page_size: 50 } }),
    ])
    const routes = extractResults<OfflineLubricationRouteRecord>(routesResp.data as OfflineLubricationRouteRecord[] | { results?: OfflineLubricationRouteRecord[] })
    const points = extractResults<OfflineLubricationPointRecord>(pointsResp.data as OfflineLubricationPointRecord[] | { results?: OfflineLubricationPointRecord[] })
    const lubricants = extractResults<Record<string, unknown>>(lubsResp.data as Record<string, unknown>[] | { results?: Record<string, unknown>[] })
    await db.lubricationRoutes.clear()
    await db.lubricationPoints.clear()
    await db.lubricantCatalog.clear()
    for (const r of routes) await db.lubricationRoutes.put(r)
    for (const p of points) await db.lubricationPoints.put(p)
    for (const l of lubricants) await db.lubricantCatalog.put(l)
  } catch {
    // Non-critical download.
  }
}

async function _downloadPredictive() {
  try {
    const [routesResp, pointsResp] = await Promise.all([
      apiClient.get('/predictive/routes/', { params: { page_size: 50 } }),
      apiClient.get('/predictive/points/', { params: { page_size: 200 } }),
    ])
    const routes = extractResults<OfflinePredictiveRouteRecord>(routesResp.data as OfflinePredictiveRouteRecord[] | { results?: OfflinePredictiveRouteRecord[] })
    const points = extractResults<OfflineMeasurementPointRecord>(pointsResp.data as OfflineMeasurementPointRecord[] | { results?: OfflineMeasurementPointRecord[] })
    await db.predictiveRoutes.clear()
    await db.measurementPoints.clear()
    for (const r of routes) await db.predictiveRoutes.put(r)
    for (const p of points) await db.measurementPoints.put(p)
  } catch {
    // Non-critical download.
  }
}

async function _downloadAlerts() {
  try {
    const { data } = await apiClient.get('/alerts/', { params: { is_resolved: false, page_size: 100 } })
    const alerts = extractResults<OfflineAlertRecord>(data as OfflineAlertRecord[] | { results?: OfflineAlertRecord[] })
    await db.alerts.clear()
    for (const a of alerts) await db.alerts.put(a)
  } catch {
    // Non-critical download.
  }
}

export async function uploadPendingChanges(): Promise<SyncResult> {
  if (activeUploadPromise) return activeUploadPromise

  activeUploadPromise = (async () => {
    const pending = await db.syncQueue.where('sync_status').equals('PENDING').sortBy('created_at') as StoredSyncQueueItem[]

    if (pending.length === 0) {
      return {
        successCount: 0,
        failCount: 0,
        total: 0,
        conflictCount: 0,
        lastError: null,
      }
    }

    const startedAt = new Date().toISOString()
    await db.syncMeta.put({ key: 'lastSyncAttempt', value: startedAt })

    let successCount = 0
    let failCount = 0
    let conflictCount = 0
    let lastError: string | null = null

    for (const item of pending) {
      try {
        await _processQueueItem(item)
        await db.syncQueue.update(item.localId, {
          sync_status: 'SYNCED',
          synced_at: new Date().toISOString(),
          last_error: null,
        })
        if (shouldRecordDetailedActivity(item.entity_type)) {
          await recordSyncActivity({
            level: 'success',
            event: 'upload_success',
            entity_type: item.entity_type,
            entity_id: item.entity_id,
            action: getSyncActivityAction(item.entity_type, item.payload as Record<string, unknown>),
          })
        }
        emitSyncStatusEvent({
          type: 'item-synced',
          entityType: item.entity_type,
          entityId: item.entity_id,
          syncStatus: 'SYNCED',
        })
        successCount += 1
      } catch (err) {
        const axiosError = err as AxiosError<ApiError>
        lastError = axiosError?.response?.data?.detail || getErrorMessage(err)

        if (axiosError?.response?.status === 409) {
          await db.syncQueue.update(item.localId, {
            sync_status: 'CONFLICT',
            conflict_resolution: {
              strategy: 'last-write-wins',
              suggested_resolution: resolveConflictWithLastWriteWins(
                item,
                (axiosError.response?.data || {}) as Record<string, unknown>,
              ),
              server_payload: axiosError.response?.data || null,
              error: lastError,
            },
            last_error: lastError,
          })
          await recordSyncActivity({
            level: 'warning',
            event: 'conflict_detected',
            entity_type: item.entity_type,
            entity_id: item.entity_id,
            action: getSyncActivityAction(item.entity_type, item.payload as Record<string, unknown>),
            detail: lastError,
          })
          emitSyncStatusEvent({
            type: 'item-sync-issue',
            entityType: item.entity_type,
            entityId: item.entity_id,
            syncStatus: 'CONFLICT',
            detail: lastError,
          })
          failCount += 1
          conflictCount += 1
          continue
        }

        const retries = (item.retry_count || 0) + 1
        const nextStatus = retries >= MAX_RETRIES ? 'FAILED' : 'PENDING'
        await db.syncQueue.update(item.localId, {
          sync_status: nextStatus,
          retry_count: retries,
          last_error: lastError,
        })
        if (nextStatus === 'PENDING') {
          scheduleRetry(retries)
        }
        await recordSyncActivity({
          level: 'error',
          event: 'upload_failed',
          entity_type: item.entity_type,
          entity_id: item.entity_id,
          action: getSyncActivityAction(item.entity_type, item.payload as Record<string, unknown>),
          detail: lastError,
        })
        emitSyncStatusEvent({
          type: 'item-sync-issue',
          entityType: item.entity_type,
          entityId: item.entity_id,
          syncStatus: nextStatus,
          detail: lastError,
        })
        failCount += 1
      }
    }

    const completedAt = new Date().toISOString()
    await db.syncMeta.put({ key: 'lastUpload', value: completedAt })
    await db.syncMeta.put({ key: 'lastSyncError', value: failCount > 0 ? lastError : null })
    await recordSyncActivity({
      level: failCount > 0 ? 'warning' : 'success',
      event: 'sync_completed',
      detail: `success=${successCount}, failed=${failCount}, conflicts=${conflictCount}`,
    })
    emitSyncStatusEvent({
      type: 'sync-completed',
      successCount,
      failCount,
      conflictCount,
    })

    return {
      successCount,
      failCount,
      total: pending.length,
      conflictCount,
      lastError,
    }
  })()

  try {
    return await activeUploadPromise
  } finally {
    activeUploadPromise = null
  }
}

async function _processQueueItem(item: StoredSyncQueueItem) {
  switch (item.entity_type) {
    case 'checklist_response': {
      const payload = item.payload as OfflineChecklistSavePayload
      await workOrdersApi.submitChecklist(item.entity_id, [payload])
      if (payload.template_id) {
        await db.checklistResponses
          .where({ work_order_id: item.entity_id, template_id: payload.template_id })
          .modify({ synced: true })
        await db.offlinePhotos.delete(`${payload.template_id}_${item.entity_id}`)
      }
      break
    }

    case 'work_order_status': {
      const payload = item.payload as OfflineWorkOrderStatusPayload
      const requestData: Record<string, unknown> = {
        ...(payload.data || {}),
      }

      if (payload.client_updated_at) {
        requestData.client_updated_at = payload.client_updated_at
      }
      if (payload.force_override || Boolean(payload.data?.force_override)) {
        requestData.force_override = true
      }

      await apiClient.post(
        `/work-orders/${item.entity_id}/${String(payload.action)}/`,
        requestData,
      )
      break
    }

    case 'meter_reading': {
      const payload = item.payload as OfflineMeterReadingQueuePayload
      await apiClient.post(
        `/equipment/${String(payload.equipment_id)}/meters/`,
        payload.data,
      )
      break
    }

    case 'lubrication_execution': {
      const payload = item.payload as OfflineLubricationExecutionPayload
      await apiClient.post('/lubrication/executions/', payload)
      if (payload.point) {
        await db.lubricationExecutions.where('point_id').equals(String(payload.point)).modify({ synced: true })
      }
      break
    }

    case 'predictive_reading': {
      const payload = item.payload as OfflinePredictiveReadingPayload
      await apiClient.post('/predictive/readings/', payload)
      if (payload.point) {
        await db.predictiveReadings.where('point_id').equals(String(payload.point)).modify({ synced: true })
      }
      break
    }

    case 'ai_feedback': {
      const payload = item.payload as OfflineAiFeedbackPayload
      await apiClient.post('/sync/ai-feedback/', payload)
      await db.aiFeedback.update(item.entity_id, { synced: true })
      break
    }

    default:
      throw new Error(`Unknown sync entity type: ${item.entity_type}`)
  }
}

export async function enqueue(entityType: string, entityId: string, payload: SyncQueuePayload) {
  const createdAt = new Date().toISOString()
  const clientUpdatedAt = String(payload?.client_updated_at || createdAt)
  const normalizedPayload = {
    ...payload,
    client_updated_at: clientUpdatedAt,
  } as SyncQueuePayload

  if (shouldReplaceQueuedItem(entityType)) {
    const existingItem = await findQueuedItemToReplace(entityType, entityId, normalizedPayload)
    if (existingItem?.localId != null) {
      await db.syncQueue.update(existingItem.localId, {
        payload: normalizedPayload,
        sync_status: 'PENDING',
        client_updated_at: clientUpdatedAt,
        retry_count: 0,
        last_error: null,
      })
      if (shouldRecordDetailedActivity(entityType)) {
        await recordSyncActivity({
          level: 'info',
          event: 'queued',
          entity_type: entityType,
          entity_id: entityId,
          action: getSyncActivityAction(entityType, normalizedPayload as Record<string, unknown>),
          detail: 'Pending local change refreshed before sync',
          created_at: createdAt,
        })
      }
      emitSyncStatusEvent({
        type: 'queue-updated',
        entityType,
        entityId,
        syncStatus: 'PENDING',
      })
      return existingItem.localId
    }
  }

  const localId = await db.syncQueue.add({
    entity_type: entityType,
    entity_id: entityId,
    payload: normalizedPayload,
    sync_status: 'PENDING',
    created_at: createdAt,
    client_updated_at: clientUpdatedAt,
    retry_count: 0,
  })

  if (shouldRecordDetailedActivity(entityType)) {
    await recordSyncActivity({
      level: 'info',
      event: 'queued',
      entity_type: entityType,
      entity_id: entityId,
      action: getSyncActivityAction(entityType, normalizedPayload as Record<string, unknown>),
      detail: 'Saved offline and waiting for synchronization',
      created_at: createdAt,
    })
  }

  emitSyncStatusEvent({
    type: 'queue-updated',
    entityType,
    entityId,
    syncStatus: 'PENDING',
  })

  return localId
}

export async function getPendingCount() {
  return db.syncQueue.where('sync_status').equals('PENDING').count()
}

export async function getLastSyncTime() {
  const [lastSuccessfulSync, lastDownload] = await Promise.all([
    db.syncMeta.get('lastSyncSuccess'),
    db.syncMeta.get('lastDownload'),
  ])
  return lastSuccessfulSync?.value || lastDownload?.value || null
}

export async function getLastSyncAttemptTime() {
  const lastAttempt = await db.syncMeta.get('lastSyncAttempt')
  return lastAttempt?.value || null
}

export async function getLastSyncBytes(): Promise<number | null> {
  const entry = await db.syncMeta.get('lastSyncBytes')
  return typeof entry?.value === 'number' ? entry.value : null
}

export async function getLastSyncWasEmpty(): Promise<boolean> {
  const entry = await db.syncMeta.get('lastSyncWasEmpty')
  return entry?.value === true
}

export async function getLastSyncWasDelta(): Promise<boolean> {
  const entry = await db.syncMeta.get('lastSyncWasDelta')
  return entry?.value === true
}

/** Force the next download to be a full resync. */
export async function resetDeltaCursor() {
  await db.syncMeta.delete('lastSyncAt')
  await db.syncMeta.delete('syncSchemaVersion')
  await db.syncMeta.delete('lastSyncWasDelta')
  await db.syncMeta.delete('lastSyncWasEmpty')
}

export async function getSyncActivityLog(limit = 10) {
  const entries = await readSyncActivityLog()
  return entries.slice(0, Math.max(0, limit))
}

export async function appendSyncActivity(entry: Omit<SyncActivityRecord, 'id' | 'created_at'> & { created_at?: string }) {
  await recordSyncActivity(entry)
}

export async function clearSyncedItems() {
  await db.syncQueue.where('sync_status').equals('SYNCED').delete()
}

export async function fullSync(): Promise<SyncResult> {
  try {
    const uploadResult = await uploadPendingChanges()
    await downloadDataPackage()
    await clearSyncedItems()

    if (uploadResult.failCount === 0) {
      await db.syncMeta.put({
        key: 'lastSyncSuccess',
        value: new Date().toISOString(),
      })
      await db.syncMeta.put({ key: 'lastSyncError', value: null })
    }

    return uploadResult
  } catch (error) {
    const detail = getErrorMessage(error)
    await db.syncMeta.put({ key: 'lastSyncError', value: detail })
    await recordSyncActivity({
      level: 'error',
      event: 'sync_completed',
      detail,
    })
    emitSyncStatusEvent({
      type: 'sync-failed',
      detail,
    })
    throw error
  }
}
