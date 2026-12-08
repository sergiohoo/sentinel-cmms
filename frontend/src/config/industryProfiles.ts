/**
 * Mapping de módulos habilitados por `Company.industry_profile`.
 *
 * Si en el futuro hay variabilidad dentro de un mismo profile (ej. una
 * sanitaria SÍ quiere lubricación), migrar a feature flags por Company.
 * Por ahora, mapping fijo por profile.
 *
 * Los módulos "core" (dashboard, equipment, work_orders, settings) NO van
 * acá — siempre están habilitados. Solo se listan los **opcionales**.
 */

export type ModuleKey =
  | 'lubrication'
  | 'shutdowns'
  | 'predictive'
  | 'inventory'
  | 'reports'
  | 'taxonomy'
  | 'plans'
  | 'procedures'

const ALL_MODULES: ModuleKey[] = [
  'lubrication',
  'shutdowns',
  'predictive',
  'inventory',
  'reports',
  'taxonomy',
  'plans',
  'procedures',
]

const PROFILE_MODULES: Record<string, ModuleKey[]> = {
  MINING_CRUSHING: ALL_MODULES,
  MINING_GRINDING: ALL_MODULES,
  MINING_GENERAL: ALL_MODULES,
  // Sanitaria: lubricación se trata como paso de checklist en OTs preventivas
  // (no como módulo formal). Paradas mayores son raras en sanitaria — las
  // paradas cortas se modelan como OTs correctivas de emergencia.
  WATER_UTILITY: [
    'predictive',
    'inventory',
    'reports',
    'taxonomy',
    'plans',
    'procedures',
  ],
  // Facility management (aeropuerto, hospital, edificio comercial):
  // lubricación va dentro de OTs PM (no módulo formal). Shutdowns sí
  // existe — un aeropuerto tiene mantenciones anuales programadas tipo
  // shutdown (chillers, generadores, sistema CI). Decidido con owner.
  FACILITY_MANAGEMENT: [
    'shutdowns',
    'predictive',
    'inventory',
    'reports',
    'taxonomy',
    'plans',
    'procedures',
  ],
  OTHER: ALL_MODULES,
}

/**
 * Devuelve true si el módulo está habilitado para el profile dado.
 *
 * - Profile undefined o desconocido → todos los módulos habilitados
 *   (backward compat con tenants existentes).
 * - Profile conocido → consulta el mapping.
 */
export function isModuleEnabled(
  profile: string | undefined | null,
  module: ModuleKey,
): boolean {
  if (!profile) return true
  const enabled = PROFILE_MODULES[profile] ?? ALL_MODULES
  return enabled.includes(module)
}

/**
 * Configuración del banner de industria del Superintendent dashboard.
 *
 * El banner muestra título + subtítulo + 4 KPIs (MTBF, MTTR, % no programado,
 * # equipos). Los KPIs son universales — los devuelve el backend para todos
 * los profiles. Lo único industria-específico son los textos y las metas
 * mostradas debajo de cada KPI.
 *
 * Profile sin entrada en este mapping → no se muestra banner (compat con
 * tenants pre-existentes que pueden tener industry_profile vacío o desconocido).
 */
export type IndustryBannerConfig = {
  icon: string
  titleKey: string
  subtitleKey: string
  breakdownKey: string
  kpiTargets: {
    mtbfKey: string
    mttrKey: string
    unscheduledKey: string
  }
}

const INDUSTRY_BANNERS: Record<string, IndustryBannerConfig> = {
  MINING_CRUSHING: {
    icon: 'precision_manufacturing',
    titleKey: 'mining.crushing.title',
    subtitleKey: 'mining.crushing.subtitle',
    breakdownKey: 'mining.crushing.breakdown',
    kpiTargets: {
      mtbfKey: 'mining.kpiTargets.mtbf',
      mttrKey: 'mining.kpiTargets.mttr',
      unscheduledKey: 'mining.kpiTargets.unscheduled',
    },
  },
  WATER_UTILITY: {
    icon: 'water_drop',
    titleKey: 'water.utility.title',
    subtitleKey: 'water.utility.subtitle',
    breakdownKey: 'water.utility.breakdown',
    kpiTargets: {
      mtbfKey: 'water.kpiTargets.mtbf',
      mttrKey: 'water.kpiTargets.mttr',
      unscheduledKey: 'water.kpiTargets.unscheduled',
    },
  },
  FACILITY_MANAGEMENT: {
    icon: 'apartment',
    titleKey: 'facility.title',
    subtitleKey: 'facility.subtitle',
    breakdownKey: 'facility.breakdown',
    kpiTargets: {
      mtbfKey: 'facility.kpiTargets.mtbf',
      mttrKey: 'facility.kpiTargets.mttr',
      unscheduledKey: 'facility.kpiTargets.unscheduled',
    },
  },
}

export function getIndustryBanner(
  profile: string | undefined | null,
): IndustryBannerConfig | null {
  if (!profile) return null
  return INDUSTRY_BANNERS[profile] ?? null
}
