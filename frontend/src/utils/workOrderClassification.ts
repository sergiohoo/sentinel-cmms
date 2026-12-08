export type MaintenanceType =
  | 'PM_TIME'
  | 'PM_USAGE'
  | 'PM_CONDITION'
  | 'CM_PLANNED'
  | 'CM_EMERGENCY'
  | 'PDM'
  | 'IMPROVEMENT'

export interface ClassificationState {
  failure_code: string | null | undefined
  cause_code: string | null | undefined
  remedy_code: string | null | undefined
}

export interface WorkOrderClassificationInput extends ClassificationState {
  maintenance_type: MaintenanceType | string | null | undefined
}

export function isCorrective(maintenanceType: string | null | undefined): boolean {
  return !!maintenanceType && String(maintenanceType).startsWith('CM_')
}

export function requiresClassification(wo: { maintenance_type?: string | null }): boolean {
  return isCorrective(wo.maintenance_type)
}

export function hasFullClassification(state: ClassificationState): boolean {
  return Boolean(state.failure_code) && Boolean(state.cause_code) && Boolean(state.remedy_code)
}

export function canSubmitCompletion(wo: WorkOrderClassificationInput): boolean {
  if (!isCorrective(wo.maintenance_type)) return true
  return hasFullClassification(wo)
}
