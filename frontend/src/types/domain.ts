export interface Equipment {
  id: string
  code: string
  name: string
  brand?: string | null
  model?: string | null
  photo?: string | null
  status?: string
  criticality?: string
  area_name?: string | null
  division_name?: string | null
}

export interface EquipmentComponent {
  id: string
  code: string
  name: string
  part_number?: string | null
}

export interface EquipmentMeter {
  id: string
  name: string
  unit?: string | null
  current_reading?: number | string | null
  last_reading_date?: string | null
}

export interface EquipmentKpis {
  availability_pct?: number | null
  pm_compliance_pct?: number | null
  mtbf_hours?: number | null
  mttr_hours?: number | null
  failure_count?: number | null
}

export interface EquipmentDetail extends Equipment {
  serial_number?: string | null
  division_name?: string | null
  year_manufactured?: number | string | null
  rated_power?: string | null
  rated_capacity?: string | null
  description?: string | null
  operating_conditions?: string | null
  qr_code?: string | null
  system_category?: {
    name: string
  } | null
  components?: EquipmentComponent[]
  meters?: EquipmentMeter[]
}

export interface ShutdownSummary {
  id: string
  code: string
  name: string
  status: string
  shutdown_type?: string | null
  division_name?: string | null
  coordinator_name?: string | null
  planned_start?: string | null
  planned_end?: string | null
  planned_duration_hours?: number | string | null
  equipment_count?: number | string | null
  estimated_man_hours?: number | string | null
}

export interface ShutdownResource {
  id: string
  description: string
  resource_type?: string | null
  provider_name?: string | null
  required_from?: string | null
  required_until?: string | null
  confirmed?: boolean
  cost_estimate?: number | string | null
}

export interface ShutdownGanttTask {
  id: string
  status: string
  planned_start: string
  planned_end: string
  estimated_hours?: number | string | null
  wo_number?: string | null
  is_critical_path?: boolean
}

export interface ShutdownGanttPhase {
  id: string
  name: string
  status: string
  planned_start: string
  planned_end: string
  children: ShutdownGanttTask[]
}

export interface ShutdownReadinessCategory {
  name: string
  label: string
  detail?: string | null
  ready: boolean
}

export interface ShutdownReadiness {
  overall_ready: boolean
  categories: ShutdownReadinessCategory[]
}

export interface ShutdownDetail extends ShutdownSummary {
  actual_man_hours?: number | string | null
  actual_cost?: number | string | null
  resources?: ShutdownResource[]
  equipment_list?: Array<Pick<Equipment, 'id' | 'code' | 'name'>>
}

export interface ComplianceReportPlan {
  plan_code: string
  plan_name: string
  total?: number | string | null
  on_time?: number | string | null
  late?: number | string | null
  pending?: number | string | null
  compliance_pct?: number | string | null
}

export interface ComplianceReportData {
  plans: ComplianceReportPlan[]
}

export interface CostReportLaborRow {
  maintenance_type: string
  count?: number | string | null
  total_hours?: number | string | null
}

export interface CostReportEquipmentRow {
  equipment_id: string
  equipment_code: string
  equipment_name?: string | null
  total_cost?: number | string | null
}

export interface CostReportData {
  labor_by_type: CostReportLaborRow[]
  by_equipment: CostReportEquipmentRow[]
}

export type PredictiveCondition = 'NORMAL' | 'WARNING' | 'ALERT' | 'CRITICAL'

export interface PredictiveRouteSummary {
  id: string
  code: string
  name: string
  technique_name?: string | null
  division_name?: string | null
  point_count?: number | string | null
  frequency_days?: number | string | null
  assigned_to_name?: string | null
}

export interface PredictiveDashboardTechnique {
  code: string
  name?: string | null
}

export interface PredictiveDashboardEquipment {
  equipment_id: string
  equipment_code: string
  equipment_name?: string | null
  techniques: Record<string, PredictiveCondition | null | undefined>
}

export interface PredictiveDashboardData {
  techniques: PredictiveDashboardTechnique[]
  equipment: PredictiveDashboardEquipment[]
}

export interface PredictiveAlert {
  id: string
  condition?: PredictiveCondition | string | null
  point_code?: string | null
  point_name?: string | null
  equipment_code?: string | null
  value?: number | string | null
  unit?: string | null
  reading_date?: string | null
  wo_number?: string | null
}

export interface PredictiveReadingSummary {
  value?: number | string | null
  condition?: PredictiveCondition | string | null
}

export type MeasurementAlarmType = 'UPPER' | 'LOWER' | 'RANGE'

export interface PredictiveMeasurementPoint {
  id?: string
  code: string
  name: string
  equipment?: string
  equipment_code?: string | null
  equipment_name?: string | null
  technique?: string
  technique_code?: string | null
  technique_name?: string | null
  parameter?: string | null
  unit?: string | null
  direction?: string | null
  normal_min?: number | string | null
  normal_max?: number | string | null
  warning_value?: number | string | null
  critical_value?: number | string | null
  warning_low?: number | string | null
  warning_high?: number | string | null
  critical_low?: number | string | null
  critical_high?: number | string | null
  alarm_type?: MeasurementAlarmType | string | null
  measurement_frequency_days?: number | null
  is_active?: boolean
  latest_reading?: PredictiveReadingSummary | null
}

export type ScadaAlarmType = 'HIGH' | 'LOW' | 'HIGH_HIGH' | 'LOW_LOW'

export type UnitCategory =
  | 'TEMPERATURE' | 'PRESSURE' | 'VIBRATION' | 'FLOW' | 'LEVEL'
  | 'CURRENT' | 'VOLTAGE' | 'POWER' | 'ROTATIONAL_SPEED' | 'LENGTH'
  | 'MASS' | 'TIME' | 'FREQUENCY' | 'ENERGY' | 'DENSITY'
  | 'VISCOSITY' | 'CONCENTRATION' | 'ANGLE' | 'PERCENTAGE'
  | 'DIMENSIONLESS' | 'OTHER'

export interface UnitOfMeasure {
  id: string
  code: string
  symbol: string
  name: string
  category: UnitCategory
  description?: string
  is_active: boolean
  created_at?: string
  updated_at?: string
}

export type ScadaProtocol =
  | 'OPC_UA' | 'OPC_DA' | 'MODBUS_TCP' | 'MODBUS_RTU'
  | 'ETHERNET_IP' | 'PROFINET' | 'REST' | 'MQTT' | 'OSI_PI' | 'OTHER'

export interface ScadaSourceSystem {
  id: string
  code: string
  name: string
  vendor?: string
  protocol: ScadaProtocol
  host?: string
  input_port?: number | null
  output_port?: number | null
  description?: string
  is_active: boolean
  tag_count?: number
  created_at?: string
  updated_at?: string
}

export type ScadaMeasurementType =
  | 'TEMPERATURE' | 'PRESSURE' | 'VIBRATION' | 'FLOW' | 'LEVEL'
  | 'CURRENT' | 'VOLTAGE' | 'POWER' | 'SPEED' | 'POSITION'
  | 'STATUS' | 'OTHER'

export interface ScadaTag {
  id: string
  equipment: string
  equipment_code?: string | null
  equipment_name?: string | null
  source_system: string
  source_system_code?: string | null
  source_system_name?: string | null
  tag_name: string
  description?: string
  measurement_type: ScadaMeasurementType
  unit_of_measure?: string | null
  unit_symbol?: string
  unit_name?: string
  is_active: boolean
  alarm_count?: number
  created_at?: string
  updated_at?: string
}

export interface ScadaAlarmConfig {
  id: string
  equipment: string
  equipment_code?: string | null
  equipment_name?: string | null
  scada_tag: string
  tag_name?: string | null
  parameter: string
  description: string
  alarm_value: number | string
  trip_value?: number | string | null
  alarm_type: ScadaAlarmType | string
  unit_of_measure?: string | null
  unit: string
  unit_symbol?: string
  source_system?: string | null
  source_system_id?: string | null
  is_active: boolean
}

export interface PredictiveRoutePoint {
  id: string
  order?: number | string | null
  point: PredictiveMeasurementPoint
}

export interface PredictiveRouteDetail extends PredictiveRouteSummary {
  technique?: {
    name: string
  } | null
  estimated_duration_minutes?: number | string | null
  route_points?: PredictiveRoutePoint[]
}

export interface PredictiveTrendProjection {
  trend?: 'INCREASING' | 'DECREASING' | 'STABLE' | 'INSUFFICIENT_DATA' | string | null
  days_to_warning?: number | string | null
  days_to_critical?: number | string | null
}

export interface PredictiveTrendReading {
  date: string
  value?: number | string | null
  condition?: PredictiveCondition | string | null
}

export interface PredictiveTrendPoint {
  point_id: string
  point_code: string
  point_name: string
  technique?: string | null
  parameter?: string | null
  unit?: string | null
  readings: PredictiveTrendReading[]
  trend?: PredictiveTrendProjection | null
  alarm_type?: MeasurementAlarmType | string | null
  normal_min?: number | string | null
  normal_max?: number | string | null
  warning_value?: number | string | null
  critical_value?: number | string | null
  warning_low?: number | string | null
  warning_high?: number | string | null
  critical_low?: number | string | null
  critical_high?: number | string | null
}

export interface LubricationComplianceData {
  compliance_pct?: number | string | null
  total_points?: number | string | null
}

export interface LubricationRouteSummary {
  id: string
  code: string
  name: string
  division_name?: string | null
  point_count?: number | string | null
  estimated_duration_minutes?: number | string | null
  frequency_type?: string | null
  assigned_to_name?: string | null
}

export interface LubricationOverduePoint {
  point_id: string
  point_code?: string | null
  point_name?: string | null
  equipment_code?: string | null
  equipment_name?: string | null
  lubricant_name?: string | null
  days_overdue?: number | string | null
  last_execution?: string | null
}

export interface LubricationPointDetail {
  id: string
  name: string
  equipment_code?: string | null
  lubricant?: string | null
  lubricant_brand?: string | null
  lubricant_name?: string | null
  quantity?: number | string | null
  quantity_unit?: string | null
  method?: string | null
  requires_equipment_stopped?: boolean
}

export interface LubricationRoutePoint {
  id: string
  order?: number | string | null
  point: LubricationPointDetail
  special_instructions?: string | null
}

export interface LubricationRouteDetail extends LubricationRouteSummary {
  route_points?: LubricationRoutePoint[]
}

export interface OilAnalysisThreshold {
  parameter: string
  warning_max?: number | string | null
  critical_max?: number | string | null
  warning_min?: number | string | null
  critical_min?: number | string | null
}

export interface SparePart {
  id: string
  sku: string
  external_id?: string | null
  sku_erp?: string | null
  part_number?: string | null
  name: string
  category?: string | null
  unit_of_measure?: string | null
  criticality?: string | null
  unit_cost?: number | string | null
  photo?: string | null
}

export interface StockAlert {
  spare_part_id: string
  spare_part_sku: string
  spare_part_name: string
  spare_part_criticality?: string | null
  warehouse_name: string
  quantity_on_hand: number | string
  min_stock: number | string
  reorder_point?: number | string | null
}

export interface SyncQueueItem {
  localId?: number
  entity_type: string
  entity_id: string
  sync_status: 'PENDING' | 'SYNCED' | 'CONFLICT' | 'FAILED'
  created_at?: string
  synced_at?: string | null
  client_updated_at?: string | null
  retry_count?: number
  last_error?: string | null
  payload?: unknown
  conflict_resolution?: Record<string, unknown> | null
}

export interface ChecklistTemplate {
  id: string
  order: number
  description: string
  step_type: string
  min_value?: number | string | null
  max_value?: number | string | null
  unit?: string | null
  options?: string[] | null
  is_required?: boolean
  safety_note?: string | null
  depends_on?: string | null
  can_generate_work_order?: boolean
  wo_generation_condition?: string | null
  wo_template_title?: string | null
  wo_template_priority?: string | null
  wo_template_type?: string | null
  estimated_duration_minutes?: number | null
  group_name?: string | null
}

export interface ChecklistResponse {
  id?: string
  template?: ChecklistTemplate
  template_id?: string
  value_check?: boolean | null
  value_numeric?: number | string | null
  value_text?: string | null
  value_photo?: File | Blob | string | null
  notes?: string | null
  completed_at?: string | null
  started_at?: string | null
  duration_minutes?: number | null
  client_updated_at?: string | null
  synced?: boolean
  is_within_spec?: boolean | null
  generated_wo_number?: string | null
}

export interface WorkOrderProgress {
  total: number
  completed: number
  required: number
  required_completed: number
  is_complete: boolean
}

export interface WorkOrderUserDetail {
  id?: string
  username?: string | null
  full_name?: string | null
  first_name?: string | null
  last_name?: string | null
}

export interface WorkOrderCodeDetail {
  id?: string
  code?: string | null
  description?: string | null
}

export interface ExternalProviderDetail {
  id?: string
  name: string
  specialty?: string | null
  contact_name?: string | null
  contact_phone?: string | null
}

export interface WorkOrderStatusLog {
  id: string
  from_status?: string | null
  to_status?: string | null
  changed_at?: string | null
  changed_by_name?: string | null
  reason?: string | null
}

export interface WorkOrderProcedureSpecialty {
  id: string
  code: string
  name: string
}

/**
 * Snapshot inmutable del procedimiento + sus pasos congelados al momento
 * de emitir la OT. Espejea el payload servido por
 * services.build_procedure_snapshot_payload (backend) y por la migration
 * histórica 0010 — si agregás campos al modelo, replicalos en ambos lados.
 */
export interface WorkOrderProcedureSnapshotPayload {
  procedure_id: string
  procedure_version: number
  name: string
  estimated_duration_minutes?: number | null
  required_personnel_count?: number | null
  safety_permits?: string[]
  required_ppe?: string[]
  required_tools?: string | null
  required_specialties?: WorkOrderProcedureSpecialty[]
  steps: ChecklistTemplate[]
}

export interface WorkOrder {
  id: string
  number: string
  title: string
  description: string
  status: string
  priority: string
  maintenance_type: string
  equipment?: string
  division?: string | null
  division_name?: string | null
  assigned_to?: string | null
  assigned_to_name?: string | null
  equipment_code?: string | null
  equipment_name?: string | null
  window_start: string
  window_ideal?: string | null
  window_end: string
  window_status?: string | null
  required_ppe?: string[]
  is_overdue?: boolean
  estimated_hours?: number | string | null
  actual_hours?: number | string | null
  downtime_hours?: number | string | null
  started_at?: string | null
  completed_at?: string | null
  updated_at?: string | null
  requested_by_name?: string | null
  closed_by_name?: string | null
  notes?: string | null
  external_reference?: string | null
  requires_oem?: boolean
  assigned_to_detail?: WorkOrderUserDetail | null
  equipment_detail?: Equipment | null
  procedure_snapshot_detail?: WorkOrderProcedureSnapshotPayload | null
  failure_code_detail?: WorkOrderCodeDetail | null
  cause_code_detail?: WorkOrderCodeDetail | null
  remedy_code_detail?: WorkOrderCodeDetail | null
  external_provider_detail?: ExternalProviderDetail | null
  status_logs?: WorkOrderStatusLog[] | null
  checklist_responses?: ChecklistResponse[]
  checklist_progress?: WorkOrderProgress | null
  has_pending_sync?: boolean
  offline_sync_status?: 'PENDING' | 'FAILED' | 'CONFLICT' | null
  [key: string]: unknown
}

export interface OilSample {
  id: string
  sample_number: string
  overall_condition: string
  status?: string | null
  equipment_code?: string | null
  equipment_name?: string | null
  point_name?: string | null
  lubricant_name?: string | null
  sampled_at?: string | null
  oil_hours?: number | string | null
  equipment_hours?: number | string | null
  thresholds?: OilAnalysisThreshold[]
  action_taken?: string | null
  recommended_action?: string | null
  viscosity?: number | null
  water_content?: number | null
  contamination_index?: number | null
  viscosity_40?: number | string | null
  viscosity_100?: number | string | null
  tan_value?: number | string | null
  tbn_value?: number | string | null
  water_content_pct?: number | string | null
  iso_cleanliness?: string | null
  fe_ppm?: number | string | null
  cu_ppm?: number | string | null
  cr_ppm?: number | string | null
  al_ppm?: number | string | null
  si_ppm?: number | string | null
  pb_ppm?: number | string | null
  sn_ppm?: number | string | null
  ferrography_notes?: string | null
}

export interface PaginatedResponse<T> {
  count: number
  results: T[]
}

export interface ApiError {
  detail?: string
  message?: string
}

export type WorkOrderAction = 'start' | 'pause' | 'complete' | 'close'
