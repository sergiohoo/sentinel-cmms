import type {
    ChecklistResponse,
    ChecklistTemplate,
    EquipmentDetail,
    SparePart,
    SyncQueueItem,
    WorkOrder,
    WorkOrderAction,
} from './domain'

export interface SyncResult {
  successCount: number
  failCount: number
  total: number
  conflictCount?: number
  lastError?: string | null
}

export type SyncResolutionStrategy = 'accept_local' | 'accept_server'
export type SyncActivityLevel = 'info' | 'success' | 'warning' | 'error'
export type SyncActivityEvent =
  | 'queued'
  | 'upload_success'
  | 'upload_failed'
  | 'conflict_detected'
  | 'download_completed'
  | 'sync_completed'
  | 'conflict_resolved'

export interface SyncActivityRecord {
  id: string
  created_at: string
  level: SyncActivityLevel
  event: SyncActivityEvent
  entity_type?: string | null
  entity_id?: string | null
  action?: string | null
  detail?: string | null
}

export interface SyncConflictResolution {
  strategy?: string
  suggested_resolution?: SyncResolutionStrategy
  resolution?: SyncResolutionStrategy
  server_payload?: Record<string, unknown> | null
  error?: string | null
  [key: string]: unknown
}

export type SyncMetaValue = string | number | boolean | SyncActivityRecord[] | Record<string, unknown> | null

export interface SyncMetaRecord {
  key: string
  value: SyncMetaValue
}

export interface OfflineChecklistSavePayload {
  template_id: string
  value_check?: boolean | null
  value_numeric?: number | string | null
  value_text?: string | null
  value_photo?: File | Blob | string | null
  notes?: string | null
  started_at?: string | null
  duration_minutes?: number | null
  client_updated_at?: string | null
  force_override?: boolean | null
}

export interface OfflineWorkOrderStatusPayload {
  action: WorkOrderAction
  data?: Record<string, unknown>
  client_updated_at?: string | null
  force_override?: boolean | null
}

export interface OfflineMeterReadingPayload {
  meter?: string
  value: number | string
  reading_date?: string
  client_updated_at?: string | null
}

export interface OfflineMeterReadingQueuePayload {
  equipment_id: string
  data: OfflineMeterReadingPayload
  client_updated_at?: string | null
}

export interface OfflineLubricationExecutionPayload {
  point: string
  executed_at?: string
  status?: string
  quantity_applied?: number | string | null
  client_updated_at?: string | null
}

export interface OfflinePredictiveReadingPayload {
  point: string
  value: number | string
  reading_date?: string
  client_updated_at?: string | null
}

export interface OfflineAiFeedbackPayload {
  user_message?: string
  assistant_message?: string
  correction?: string
  is_online?: boolean
  locale?: string
  created_at?: string
  client_updated_at?: string | null
}

export type SyncQueuePayload =
  | OfflineChecklistSavePayload
  | OfflineWorkOrderStatusPayload
  | OfflineMeterReadingQueuePayload
  | OfflineLubricationExecutionPayload
  | OfflinePredictiveReadingPayload
  | OfflineAiFeedbackPayload

export interface OfflineProcedureRecord {
  id: string
  plan_id?: string | null
  name?: string
  estimated_duration_minutes?: number | null
  required_ppe?: string[]
  safety_permits?: string[]
  required_tools?: string | null
  _raw?: Record<string, unknown>
}

export interface OfflineChecklistTemplateRecord extends ChecklistTemplate {
  procedure_id: string
}

export interface OfflineChecklistResponseRecord extends ChecklistResponse {
  id: string
  work_order_id: string
  template_id?: string
  client_updated_at?: string | null
  synced?: boolean
}

export interface OfflineWorkOrderRecord extends Partial<WorkOrder> {
  id: string
  number?: string
  status?: string
  assigned_to?: string | null
  equipment_id?: string | null
  assigned_to_name?: string | null
  equipment_code?: string | null
  equipment_name?: string | null
  client_updated_at?: string | null
  updated_at?: string | null
  _raw?: Record<string, unknown>
}

export interface OfflineEquipmentRecord extends Partial<EquipmentDetail> {
  id: string
  code?: string
  area_id?: string | null
  qr_code?: string | null
  _raw?: Record<string, unknown>
}

export interface OfflineMeterReadingRecord {
  id: string
  meter_id: string
  value: number | string
  reading_date: string
  client_updated_at?: string | null
  synced?: boolean
}

export interface OfflineLubricationExecutionRecord {
  id: string
  point_id: string
  executed_at: string
  status?: string
  quantity_applied?: number | string | null
  synced?: boolean
}

export interface OfflinePredictiveReadingRecord {
  id: string
  point_id: string
  value: number | string
  reading_date: string
  synced?: boolean
}

export interface OfflineLubricationRouteRecord {
  id: string
  code?: string
  name?: string
  division_id?: string | null
  point_count?: number | string | null
  [key: string]: unknown
}

export interface OfflineLubricationPointRecord {
  id: string
  code?: string
  name?: string
  equipment_id?: string | null
  [key: string]: unknown
}

export interface OfflinePredictiveRouteRecord {
  id: string
  code?: string
  name?: string
  technique_id?: string | null
  [key: string]: unknown
}

export interface OfflineMeasurementPointRecord {
  id: string
  code?: string
  name?: string
  equipment_id?: string | null
  technique_id?: string | null
  unit?: string | null
  latest_reading?: {
    value?: number | string | null
    condition?: string | null
  } | null
  [key: string]: unknown
}

export interface OfflineShutdownRecord {
  id: string
  code?: string
  name?: string
  status?: string | null
  [key: string]: unknown
}

export interface OfflineAlertRecord {
  id: string
  category?: string | null
  severity?: string | null
  title?: string | null
  message?: string | null
  equipment_code?: string | null
  is_resolved?: boolean | number
  [key: string]: unknown
}

export interface OfflinePhotoRecord {
  id: string
  work_order_id: string
  template_id: string
  photo: File | Blob | string
  created_at: string
}

export interface OfflineAiFeedbackRecord {
  id: string
  user_message?: string
  assistant_message?: string
  correction?: string
  is_online?: boolean
  locale?: string
  created_at: string
  synced?: boolean
}

export interface SyncUploadResponse {
  processed: number
  results: Array<{
    id: string | null
    status: 'ok' | 'error'
    detail?: string
  }>
}

export interface SyncQueueRecord extends SyncQueueItem {
  localId?: number
  payload: SyncQueuePayload
  conflict_resolution?: SyncConflictResolution | Record<string, unknown> | null
}

export type StoredSyncQueueItem = SyncQueueRecord & {
  localId: number
}

export type CatalogRecord = SparePart | Record<string, unknown>
