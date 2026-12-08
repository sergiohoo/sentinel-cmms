import Dexie, { type Table } from 'dexie'

import type { SparePart } from '@/types/domain'
import type {
    OfflineAiFeedbackRecord,
    OfflineAlertRecord,
    OfflineChecklistResponseRecord,
    OfflineChecklistTemplateRecord,
    OfflineEquipmentRecord,
    OfflineLubricationExecutionRecord,
    OfflineLubricationPointRecord,
    OfflineLubricationRouteRecord,
    OfflineMeasurementPointRecord,
    OfflineMeterReadingRecord,
    OfflinePhotoRecord,
    OfflinePredictiveReadingRecord,
    OfflinePredictiveRouteRecord,
    OfflineProcedureRecord,
    OfflineShutdownRecord,
    OfflineWorkOrderRecord,
    SyncMetaRecord,
    SyncQueueRecord,
} from '@/types/offline'

const schema = {
  workOrders: 'id, status, assigned_to, equipment_id, window_start, number',
  equipment: 'id, code, area_id, qr_code',
  procedures: 'id, plan_id',
  checklistTemplates: 'id, procedure_id, order',
  checklistResponses: 'id, work_order_id, template_id, synced',
  spareParts: 'id, sku, *compatible_equipment',
  meterReadings: 'id, meter_id, synced',
  failureCodes: 'id, code',
  causeCodes: 'id, code',
  remedyCodes: 'id, code',
  syncQueue: '++localId, entity_type, entity_id, sync_status, created_at, client_updated_at',
  syncMeta: 'key',
  lubricationRoutes: 'id, code, division_id',
  lubricationPoints: 'id, code, equipment_id',
  lubricationExecutions: 'id, point_id, synced',
  lubricantCatalog: 'id',
  predictiveRoutes: 'id, code, technique_id',
  measurementPoints: 'id, code, equipment_id, technique_id',
  predictiveReadings: 'id, point_id, synced',
  shutdowns: 'id, code, status',
  alerts: 'id, category, severity, is_resolved',
  aiFeedback: 'id, created_at, synced',
  offlinePhotos: 'id, work_order_id, template_id, created_at',
} as const

class SentinelOfflineDatabase extends Dexie {
  workOrders!: Table<OfflineWorkOrderRecord, string>
  equipment!: Table<OfflineEquipmentRecord, string>
  procedures!: Table<OfflineProcedureRecord, string>
  checklistTemplates!: Table<OfflineChecklistTemplateRecord, string>
  checklistResponses!: Table<OfflineChecklistResponseRecord, string>
  spareParts!: Table<SparePart, string>
  meterReadings!: Table<OfflineMeterReadingRecord, string>
  failureCodes!: Table<Record<string, unknown>, string>
  causeCodes!: Table<Record<string, unknown>, string>
  remedyCodes!: Table<Record<string, unknown>, string>
  syncQueue!: Table<SyncQueueRecord, number>
  syncMeta!: Table<SyncMetaRecord, string>
  lubricationRoutes!: Table<OfflineLubricationRouteRecord, string>
  lubricationPoints!: Table<OfflineLubricationPointRecord, string>
  lubricationExecutions!: Table<OfflineLubricationExecutionRecord, string>
  lubricantCatalog!: Table<Record<string, unknown>, string>
  predictiveRoutes!: Table<OfflinePredictiveRouteRecord, string>
  measurementPoints!: Table<OfflineMeasurementPointRecord, string>
  predictiveReadings!: Table<OfflinePredictiveReadingRecord, string>
  shutdowns!: Table<OfflineShutdownRecord, string>
  alerts!: Table<OfflineAlertRecord, string>
  aiFeedback!: Table<OfflineAiFeedbackRecord, string>
  offlinePhotos!: Table<OfflinePhotoRecord, string>

  constructor() {
    super('SentinelOffline')
    this.version(2).stores(schema)
    this.version(3).stores(schema)
  }
}

const db = new SentinelOfflineDatabase()

export default db
