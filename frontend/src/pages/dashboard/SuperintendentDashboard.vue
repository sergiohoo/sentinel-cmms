<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import dashboardApi from '@/api/dashboard'
import KPIGauge from '@/components/common/KPIGauge.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import ComplianceTrendChart from '@/components/dashboard/ComplianceTrendChart.vue'
import DivisionCostsChart from '@/components/dashboard/DivisionCostsChart.vue'
import WOStatusDonut from '@/components/dashboard/WOStatusDonut.vue'
import { useDashboardSync } from '@/composables/useDashboardSync'
import { useSyncStatus } from '@/composables/useSyncStatus'
import { getIndustryBanner } from '@/config/industryProfiles'
import { useFailureModeReportStore } from '@/stores/failureModeReport'
import { useWorkOrderStore } from '@/stores/workOrders'
import type { WorkOrder } from '@/types/domain'

type DivisionKpi = {
  division_id: string
  division_name: string
  equipment_count: number
  backlog_hours: number
  overdue_count: number
  pm_compliance_pct: number
  avg_availability_pct: number
  preventive_count?: number
  corrective_count?: number
  total_work_orders?: number
}

type TopFailureItem = {
  equipment__id: string
  equipment__code: string
  equipment__name: string
  failure_count: number
}

type UpcomingShutdownItem = {
  id: string
  code: string
  name: string
  days_until: number
}

type MonthlyCompliancePoint = {
  month: string
  compliance_pct: number
  total: number
}

type CompanyProfile = {
  id: string
  name: string
  industry: string
  industry_profile: 'MINING_CRUSHING' | 'MINING_GRINDING' | 'MINING_GENERAL' | 'WATER_UTILITY' | 'OTHER'
}

type SuperintendentDashboardData = {
  company?: CompanyProfile
  kpis: {
    avg_availability_pct: number
    pm_compliance_pct: number
    corrective_ratio_pct: number
    backlog_hours: number
    overdue_count: number
    divisions: DivisionKpi[]
    top_failures: TopFailureItem[]
    // Mining-specific KPIs (only present when industry_profile is set)
    avg_mtbf_hours?: number
    avg_mttr_hours?: number
    unscheduled_maintenance_pct?: number
    equipment_count?: number
  }
  low_stock_count: number
  lubrication_compliance?: {
    compliance_pct: number
  } | null
  predictive_summary?: {
    alert_count: number
    monitored_equipment: number
  } | null
  upcoming_shutdowns: UpcomingShutdownItem[]
  monthly_compliance: MonthlyCompliancePoint[]
  critical_work_orders: WorkOrder[]
}

const { t, locale } = useI18n()
const router = useRouter()
const { getSyncColor, getSyncLabel } = useSyncStatus()
const workOrderStore = useWorkOrderStore()
const failureModeReportStore = useFailureModeReportStore()
const loading = ref(true)
const data = ref<SuperintendentDashboardData | null>(null)
const usingOfflineData = ref(false)
const lastLoadedAt = ref<string | null>(null)
const {
  syncInProgress,
  showSyncBanner,
  syncBannerColor,
  syncBannerIcon,
  syncBannerMessage,
  syncBannerCaption,
  loadSummary,
  hasSyncIssues,
  isOnline,
  syncNow,
  goToSyncIssues,
} = useDashboardSync({ usingOfflineData, lastLoadedAt, reload: loadDashboard })

const industryBanner = computed(
  () => getIndustryBanner(data.value?.company?.industry_profile),
)

function formatHours(value: number | undefined | null) {
  if (value === undefined || value === null) return '—'
  if (value >= 1000) return `${(value / 1000).toFixed(1)}k h`
  return `${Math.round(value)} h`
}

function isNetworkError(error: unknown) {
  if (typeof error !== 'object' || error === null) return false
  const axiosLikeError = error as { response?: unknown; request?: unknown; code?: string; message?: string }
  return !axiosLikeError.response && (
    Boolean(axiosLikeError.request)
    || axiosLikeError.code === 'ERR_NETWORK'
    || axiosLikeError.message === 'Network Error'
  )
}

function toNumber(value: unknown) {
  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? numericValue : 0
}

function isOverdue(workOrder: WorkOrder) {
  if (!workOrder.window_end) return false
  return new Date(workOrder.window_end) < new Date() && !['COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'].includes(workOrder.status)
}

function buildMonthlyCompliance(workOrders: WorkOrder[]): MonthlyCompliancePoint[] {
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  const buckets = new Map<string, { label: string; timestamp: number; pmTotal: number; pmCompleted: number; total: number }>()

  for (const wo of workOrders) {
    const sourceDate = typeof wo.window_start === 'string'
      ? wo.window_start
      : typeof wo.created_at === 'string'
        ? wo.created_at
        : null
    if (!sourceDate) continue
    const parsed = new Date(sourceDate)
    if (Number.isNaN(parsed.getTime())) continue

    const monthKey = `${parsed.getFullYear()}-${String(parsed.getMonth() + 1).padStart(2, '0')}`
    const bucket = buckets.get(monthKey) || {
      label: parsed.toLocaleDateString(localeCode, { month: 'short' }),
      timestamp: parsed.getTime(),
      pmTotal: 0,
      pmCompleted: 0,
      total: 0,
    }

    bucket.total += 1
    if (String(wo.maintenance_type || '').startsWith('PM_')) {
      bucket.pmTotal += 1
      if (['COMPLETED', 'VERIFIED', 'CLOSED'].includes(wo.status)) {
        bucket.pmCompleted += 1
      }
    }

    buckets.set(monthKey, bucket)
  }

  return [...buckets.values()]
    .sort((a, b) => a.timestamp - b.timestamp)
    .slice(-6)
    .map((bucket) => ({
      month: bucket.label,
      compliance_pct: bucket.pmTotal ? Math.round((bucket.pmCompleted / bucket.pmTotal) * 100) : 0,
      total: bucket.total,
    }))
}

function buildDivisionSummaries(workOrders: WorkOrder[]): DivisionKpi[] {
  const groups = new Map<string, { summary: DivisionKpi; equipmentIds: Set<string> }>()

  for (const wo of workOrders) {
    const divisionId = String(wo.division || wo.division_name || 'unassigned')
    const divisionName = wo.division_name || t('common.unassigned')
    const group = groups.get(divisionId) || {
      summary: {
        division_id: divisionId,
        division_name: divisionName,
        equipment_count: 0,
        backlog_hours: 0,
        overdue_count: 0,
        pm_compliance_pct: 0,
        avg_availability_pct: 100,
        preventive_count: 0,
        corrective_count: 0,
        total_work_orders: 0,
      },
      equipmentIds: new Set<string>(),
    }

    if (wo.equipment) {
      group.equipmentIds.add(String(wo.equipment))
    }

    if (!['COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'].includes(wo.status)) {
      group.summary.backlog_hours += toNumber(wo.estimated_hours)
    }

    if (wo.is_overdue || isOverdue(wo)) {
      group.summary.overdue_count += 1
    }

    groups.set(divisionId, group)
  }

  for (const [divisionId, group] of groups.entries()) {
    const divisionWorkOrders = workOrders.filter((wo) => String(wo.division || wo.division_name || 'unassigned') === divisionId)
    const pmWorkOrders = divisionWorkOrders.filter((wo) => String(wo.maintenance_type || '').startsWith('PM_'))
    const correctiveWorkOrders = divisionWorkOrders.filter((wo) => !String(wo.maintenance_type || '').startsWith('PM_'))
    const pmCompleted = pmWorkOrders.filter((wo) => ['COMPLETED', 'VERIFIED', 'CLOSED'].includes(wo.status)).length

    group.summary.equipment_count = group.equipmentIds.size
    group.summary.backlog_hours = Math.round(group.summary.backlog_hours)
    group.summary.preventive_count = pmWorkOrders.length
    group.summary.corrective_count = correctiveWorkOrders.length
    group.summary.total_work_orders = divisionWorkOrders.length
    group.summary.pm_compliance_pct = pmWorkOrders.length ? Math.round((pmCompleted / pmWorkOrders.length) * 100) : 0
    group.summary.avg_availability_pct = divisionWorkOrders.length
      ? Math.max(0, Math.round(((divisionWorkOrders.length - group.summary.overdue_count) / divisionWorkOrders.length) * 100))
      : 100
  }

  return [...groups.values()]
    .map(({ summary }) => summary)
    .sort((a, b) => b.overdue_count - a.overdue_count)
}

function buildTopFailures(workOrders: WorkOrder[]): TopFailureItem[] {
  const failures = new Map<string, TopFailureItem>()

  for (const wo of workOrders) {
    const maintenanceType = String(wo.maintenance_type || '')
    if (maintenanceType.startsWith('PM_')) continue
    const equipmentId = String(wo.equipment || wo.equipment_code || wo.id)
    const existing = failures.get(equipmentId) || {
      equipment__id: equipmentId,
      equipment__code: wo.equipment_code || wo.number,
      equipment__name: wo.equipment_name || wo.title,
      failure_count: 0,
    }
    existing.failure_count += 1
    failures.set(equipmentId, existing)
  }

  return [...failures.values()]
    .sort((a, b) => b.failure_count - a.failure_count)
    .slice(0, 10)
}

function buildOfflineSuperintendentSnapshot(workOrders: WorkOrder[]): SuperintendentDashboardData {
  const normalized = workOrders.map((wo) => ({
    ...wo,
    is_overdue: isOverdue(wo),
  }))

  const overdueCount = normalized.filter((wo) => wo.is_overdue).length
  const pmWorkOrders = normalized.filter((wo) => String(wo.maintenance_type || '').startsWith('PM_'))
  const pmCompleted = pmWorkOrders.filter((wo) => ['COMPLETED', 'VERIFIED', 'CLOSED'].includes(wo.status)).length
  const correctiveWorkOrders = normalized.filter((wo) => !String(wo.maintenance_type || '').startsWith('PM_'))
  const backlogHours = normalized.reduce((sum, wo) => {
    if (['COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'].includes(wo.status)) {
      return sum
    }
    return sum + toNumber(wo.estimated_hours)
  }, 0)

  return {
    kpis: {
      avg_availability_pct: normalized.length ? Math.max(0, Math.round(((normalized.length - overdueCount) / normalized.length) * 100)) : 100,
      pm_compliance_pct: pmWorkOrders.length ? Math.round((pmCompleted / pmWorkOrders.length) * 100) : 0,
      corrective_ratio_pct: normalized.length ? Math.round((correctiveWorkOrders.length / normalized.length) * 100) : 0,
      backlog_hours: Math.round(backlogHours),
      overdue_count: overdueCount,
      divisions: buildDivisionSummaries(normalized),
      top_failures: buildTopFailures(normalized),
    },
    low_stock_count: 0,
    lubrication_compliance: null,
    predictive_summary: null,
    upcoming_shutdowns: [],
    monthly_compliance: buildMonthlyCompliance(normalized),
    critical_work_orders: normalized
      .filter((wo) => wo.priority === 'CRITICAL' || wo.is_overdue)
      .sort((a, b) => {
        if (Boolean(b.is_overdue) !== Boolean(a.is_overdue)) {
          return Number(Boolean(b.is_overdue)) - Number(Boolean(a.is_overdue))
        }
        return toNumber(b.estimated_hours) - toNumber(a.estimated_hours)
      })
      .slice(0, 10),
  }
}

function formatUpcomingLabel(days: number) {
  return days > 0 ? `${days}d` : t('common.today')
}

function formatDivisionSummary(div: DivisionKpi) {
  return `${t('equipment.itemsCount', { count: div.equipment_count })} | ${t('kpi.backlog')}: ${div.backlog_hours}h | ${div.overdue_count} ${t('dashboard.overdue').toLowerCase()}`
}

function navigateToRoute(name: string, id?: string) {
  void router.push(id ? { name, params: { id } } : { name })
}

async function loadDashboard() {
  loading.value = true
  try {
    const resp = await dashboardApi.superintendent()
    data.value = resp.data as SuperintendentDashboardData
    usingOfflineData.value = false
    lastLoadedAt.value = new Date().toISOString()
  } catch (error) {
    try {
      await workOrderStore.fetchList()
      data.value = buildOfflineSuperintendentSnapshot(workOrderStore.items)
      usingOfflineData.value = true
      lastLoadedAt.value = new Date().toISOString()
    } catch {
      if (!isNetworkError(error)) {
        throw error
      }
      throw error
    }
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadDashboard()
  void failureModeReportStore.fetch({ period: 30 }).catch(() => {
    // Keep the dashboard rendering even if the report endpoint fails offline.
  })
})

const topFailureModes = computed(() => failureModeReportStore.data?.top_failure_modes?.slice(0, 5) ?? [])

const topFailureModesMax = computed(() => {
  const counts = topFailureModes.value.map((mode) => mode.count)
  return counts.length ? Math.max(...counts) : 0
})

function formatMttrShort(value: number | null): string {
  if (value == null) return '—'
  return `${value.toFixed(1)}h`
}

function openFailureModesReport() {
  void router.push({ name: 'reports-failure-modes' })
}
</script>

<template>
  <div>
    <div class="text-h4 text-weight-bold q-mb-lg">{{ t('nav.dashboard') }}</div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="data">
      <div class="text-caption text-grey-6 q-mb-md">
        {{ loadSummary }}
      </div>

      <SyncStatusBanner
        v-if="showSyncBanner"
        :color-class="syncBannerColor"
        :icon="syncBannerIcon"
        :message="syncBannerMessage"
        :caption="syncBannerCaption"
        :show-sync-action="true"
        :sync-label="t('sync.syncNow')"
        :sync-loading="syncInProgress"
        :sync-disabled="!isOnline || syncInProgress"
        :show-issues-action="hasSyncIssues"
        :issues-label="t('settings.issueSummary')"
        :show-refresh-action="true"
        @sync="syncNow"
        @issues="goToSyncIssues"
        @refresh="loadDashboard"
      />

      <!-- Industry banner + 4 universal KPIs (MTBF, MTTR, % unscheduled, # equipos).
           Solo se muestra si el industry_profile tiene config en industryProfiles.ts.
           Profile vacío o desconocido → no se muestra (compat con tenants pre-existentes). -->
      <template v-if="industryBanner">
        <div class="row items-center q-mb-md" data-testid="industry-banner">
          <q-icon :name="industryBanner.icon" color="primary" size="28px" class="q-mr-sm" />
          <div>
            <div class="text-h6 text-weight-bold">{{ t(industryBanner.titleKey) }}</div>
            <div class="text-caption text-grey-7">{{ t(industryBanner.subtitleKey) }}</div>
          </div>
        </div>

        <div class="row q-col-gutter-md q-mb-lg">
          <!-- MTBF -->
          <div class="col-12 col-sm-6 col-md-3">
            <q-card class="fit">
              <q-card-section>
                <div class="text-overline text-grey-7">{{ t('kpi.mtbf') }}</div>
                <div class="text-h4 text-weight-bold text-primary">
                  {{ formatHours(data.kpis.avg_mtbf_hours) }}
                </div>
                <div class="text-caption text-grey-6">{{ t('kpi.mtbfLong') }}</div>
                <div class="text-caption text-grey-5">
                  {{ t('kpi.targetLabel') }}: {{ t(industryBanner.kpiTargets.mtbfKey) }}
                </div>
              </q-card-section>
            </q-card>
          </div>
          <!-- MTTR -->
          <div class="col-12 col-sm-6 col-md-3">
            <q-card class="fit">
              <q-card-section>
                <div class="text-overline text-grey-7">{{ t('kpi.mttr') }}</div>
                <div
                  class="text-h4 text-weight-bold"
                  :class="(data.kpis.avg_mttr_hours ?? 0) <= 4 ? 'text-positive' : 'text-warning'"
                >
                  {{ data.kpis.avg_mttr_hours?.toFixed(1) ?? '—' }} h
                </div>
                <div class="text-caption text-grey-6">{{ t('kpi.mttrLong') }}</div>
                <div class="text-caption text-grey-5">
                  {{ t('kpi.targetLabel') }}: {{ t(industryBanner.kpiTargets.mttrKey) }}
                </div>
              </q-card-section>
            </q-card>
          </div>
          <!-- Unscheduled maintenance % -->
          <div class="col-12 col-sm-6 col-md-3">
            <q-card class="fit">
              <q-card-section>
                <div class="text-overline text-grey-7">{{ t('kpi.unscheduled') }}</div>
                <div
                  class="text-h4 text-weight-bold"
                  :class="(data.kpis.unscheduled_maintenance_pct ?? 0) <= 15 ? 'text-positive' : 'text-negative'"
                >
                  {{ data.kpis.unscheduled_maintenance_pct?.toFixed(1) ?? '—' }}%
                </div>
                <div class="text-caption text-grey-6">{{ t('kpi.unscheduledShort') }}</div>
                <div class="text-caption text-grey-5">
                  {{ t('kpi.targetLabel') }}: {{ t(industryBanner.kpiTargets.unscheduledKey) }}
                </div>
              </q-card-section>
            </q-card>
          </div>
          <!-- Equipment under management -->
          <div class="col-12 col-sm-6 col-md-3">
            <q-card class="fit">
              <q-card-section>
                <div class="text-overline text-grey-7">{{ t('kpi.equipmentCount') }}</div>
                <div class="text-h4 text-weight-bold text-primary">
                  {{ data.kpis.equipment_count ?? '—' }}
                </div>
                <div class="text-caption text-grey-6">{{ t(industryBanner.breakdownKey) }}</div>
              </q-card-section>
            </q-card>
          </div>
        </div>
      </template>

      <!-- KPI Gauges -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge :value="data.kpis.avg_availability_pct" :label="t('kpi.availability')" unit="%" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge :value="data.kpis.pm_compliance_pct" :label="t('kpi.compliance')" unit="%" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge
                :value="data.kpis.corrective_ratio_pct" :label="t('dashboard.correctiveTotal')" unit="%"
                :thresholds="{ good: 20, warning: 40 }" inverse
              />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge
                :value="data.kpis.backlog_hours" :label="t('kpi.backlog')" unit="hrs"
                :max="1000" :thresholds="{ good: 200, warning: 500 }" inverse
              />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 160px;">
              <div class="text-h3 text-weight-bold text-negative">{{ data.kpis.overdue_count }}</div>
              <div class="text-body2 text-grey-7 text-center">{{ t('dashboard.overdueWOs') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3 col-md-2">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 160px;">
              <div class="text-h3 text-weight-bold text-warning">{{ data.low_stock_count }}</div>
              <div class="text-body2 text-grey-7 text-center">{{ t('inventory.lowStockAlert') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div v-if="data.lubrication_compliance" class="col-6 col-sm-3 col-md-2">
          <q-card class="fit cursor-pointer" @click="navigateToRoute('lubrication')">
            <q-card-section class="flex flex-center">
              <KPIGauge
                :value="data.lubrication_compliance.compliance_pct"
                :label="t('lubrication.compliance')"
                unit="%"
              />
            </q-card-section>
          </q-card>
        </div>
        <div v-if="data.predictive_summary" class="col-6 col-sm-3 col-md-2">
          <q-card class="fit cursor-pointer" @click="navigateToRoute('predictive')">
            <q-card-section class="column items-center justify-center" style="min-height: 160px;">
              <q-icon name="monitor_heart" size="28px" :color="data.predictive_summary.alert_count > 0 ? 'warning' : 'positive'" class="q-mb-sm" />
              <div class="text-h4 text-weight-bold" :class="data.predictive_summary.alert_count > 0 ? 'text-warning' : 'text-positive'">
                {{ data.predictive_summary.alert_count }}
              </div>
              <div class="text-caption text-grey-7 text-center">{{ t('predictive.alerts') }}</div>
              <div class="text-caption text-grey-5">{{ data.predictive_summary.monitored_equipment }} {{ t('equipment.title').toLowerCase() }}</div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Upcoming Shutdowns -->
      <q-card v-if="data.upcoming_shutdowns?.length" class="q-mb-lg">
        <q-card-section>
          <div class="row items-center q-mb-sm">
            <q-icon name="event_busy" color="primary" size="20px" class="q-mr-sm" />
            <div class="text-subtitle1 text-weight-bold">{{ t('shutdown.upcoming') }}</div>
          </div>
          <q-list dense separator>
            <q-item
              v-for="sd in data.upcoming_shutdowns" :key="sd.id"
              clickable @click="navigateToRoute('shutdown-detail', sd.id)"
              style="min-height: 48px;"
            >
              <q-item-section>
                <q-item-label>
                  <span class="text-weight-medium">{{ sd.code }}</span> — {{ sd.name }}
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <q-badge :color="sd.days_until <= 30 ? 'warning' : 'blue-grey'">
                  {{ formatUpcomingLabel(sd.days_until) }}
                </q-badge>
              </q-item-section>
            </q-item>
          </q-list>
        </q-card-section>
      </q-card>

      <!-- Charts Row -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-12 col-md-8">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('dashboard.complianceTrend') }}</div>
              <ComplianceTrendChart :data="data.monthly_compliance" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-md-4">
          <q-card class="fit">
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('dashboard.woDistribution') }}</div>
              <WOStatusDonut :divisions="data.kpis.divisions" />
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Division Comparison Chart + Semaphore -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-12 col-md-6">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('dashboard.divisionComparison') }}</div>
              <DivisionCostsChart :divisions="data.kpis.divisions" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-md-6">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('dashboard.divisionSemaphore') }}</div>
              <q-list separator>
                <q-item v-for="div in data.kpis.divisions" :key="div.division_id">
                  <q-item-section avatar>
                    <q-icon
                      name="circle"
                      :color="div.pm_compliance_pct >= 80 ? 'positive' : div.pm_compliance_pct >= 60 ? 'warning' : 'negative'"
                      size="16px"
                    />
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>{{ div.division_name }}</q-item-label>
                    <q-item-label caption>
                      {{ formatDivisionSummary(div) }}
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <div class="row q-gutter-x-sm">
                      <q-badge :color="div.pm_compliance_pct >= 80 ? 'positive' : div.pm_compliance_pct >= 60 ? 'warning' : 'negative'">
                        PM {{ div.pm_compliance_pct }}%
                      </q-badge>
                      <q-badge color="blue-grey">
                        Disp. {{ div.avg_availability_pct }}%
                      </q-badge>
                    </div>
                  </q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Failure modes Pareto snapshot -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-12">
          <q-card>
            <q-card-section>
              <div class="row items-center justify-between q-mb-sm">
                <div>
                  <div class="text-subtitle1 text-weight-bold">
                    {{ t('reports.failureModes.dashboardTitle') }}
                  </div>
                  <div class="text-caption text-grey-7">
                    {{ t('reports.failureModes.dashboardSubtitle') }}
                  </div>
                </div>
                <q-btn
                  flat dense
                  color="primary"
                  icon-right="open_in_new"
                  :label="t('reports.failureModes.openReport')"
                  @click="openFailureModesReport"
                />
              </div>
              <q-list dense separator>
                <q-item v-for="(mode, idx) in topFailureModes" :key="mode.failure_code_id">
                  <q-item-section avatar style="min-width: 30px;">
                    <span class="text-caption text-grey-7">{{ idx + 1 }}</span>
                  </q-item-section>
                  <q-item-section>
                    <q-item-label class="text-weight-medium">{{ mode.code }}</q-item-label>
                    <q-item-label caption>{{ mode.description }}</q-item-label>
                    <div class="q-mt-xs" style="height: 6px; background: rgba(0,0,0,0.08); border-radius: 3px;">
                      <div
                        :style="{
                          width: topFailureModesMax ? `${Math.round((mode.count / topFailureModesMax) * 100)}%` : '0%',
                          height: '100%',
                          background: '#1565C0',
                          borderRadius: '3px',
                        }"
                      />
                    </div>
                  </q-item-section>
                  <q-item-section side>
                    <div class="column items-end">
                      <q-badge color="primary">{{ mode.count }}</q-badge>
                      <div class="text-caption text-grey-7 q-mt-xs">
                        MTTR {{ formatMttrShort(mode.mttr_hours) }}
                      </div>
                    </div>
                  </q-item-section>
                </q-item>
                <q-item v-if="!topFailureModes.length">
                  <q-item-section class="text-grey-5 text-center">
                    {{ t('reports.failureModes.empty') }}
                  </q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Top Failures + Critical WOs -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-12 col-md-5">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('dashboard.topFailures') }}</div>
              <q-list separator dense>
                <q-item v-for="(eq, idx) in data.kpis.top_failures" :key="eq.equipment__id">
                  <q-item-section avatar style="min-width: 30px;">
                    <span class="text-caption text-grey-7">{{ idx + 1 }}</span>
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>{{ eq.equipment__code }}</q-item-label>
                    <q-item-label caption>{{ eq.equipment__name }}</q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <q-badge color="negative">{{ eq.failure_count }}</q-badge>
                  </q-item-section>
                </q-item>
                <q-item v-if="!data.kpis.top_failures.length">
                  <q-item-section class="text-grey-5 text-center">{{ t('dashboard.noFailures') }}</q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-md-7">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('dashboard.criticalWOs') }}</div>
              <q-list separator>
                <q-item
                  v-for="wo in data.critical_work_orders"
                  :key="wo.id"
                  clickable
                  @click="navigateToRoute('work-order-detail', wo.id)"
                  style="min-height: 48px;"
                >
                  <q-item-section avatar>
                    <q-icon
                      :name="wo.is_overdue ? 'schedule' : 'priority_high'"
                      :color="wo.is_overdue ? 'negative' : 'warning'"
                    />
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>
                      <span class="text-weight-medium">{{ wo.number }}</span> — {{ wo.title }}
                    </q-item-label>
                    <q-item-label caption>
                      {{ wo.equipment_code }} | {{ wo.division_name }}
                      <span v-if="wo.assigned_to_name"> | {{ wo.assigned_to_name }}</span>
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <div class="column items-end q-gutter-y-xs">
                      <StatusBadge :status="wo.priority" type="priority" size="sm" />
                      <div class="row items-center q-gutter-xs no-wrap">
                        <StatusBadge :status="wo.status" size="sm" />
                        <q-icon
                          v-if="wo.offline_sync_status"
                          name="cloud_off"
                          :color="getSyncColor(wo.offline_sync_status)"
                          size="16px"
                        >
                          <q-tooltip>{{ getSyncLabel(wo.offline_sync_status) }}</q-tooltip>
                        </q-icon>
                      </div>
                    </div>
                  </q-item-section>
                </q-item>
                <q-item v-if="!data.critical_work_orders.length">
                  <q-item-section class="text-grey-5 text-center">{{ t('dashboard.noCriticalWOs') }}</q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </template>
  </div>
</template>
