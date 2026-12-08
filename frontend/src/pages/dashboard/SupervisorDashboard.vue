<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import dashboardApi from '@/api/dashboard'
import KPIGauge from '@/components/common/KPIGauge.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import { useDashboardSync } from '@/composables/useDashboardSync'
import { useSyncStatus } from '@/composables/useSyncStatus'
import { useAuthStore } from '@/stores/auth'
import { useWorkOrderStore } from '@/stores/workOrders'
import type { WorkOrder } from '@/types/domain'

type SupervisorTeamMember = {
  id: string
  name: string
  employee_code?: string | null
  assigned_count: number
  status: 'working' | 'available'
}

type SupervisorDashboardData = {
  division?: { name?: string | null } | null
  kpis: {
    pm_compliance_pct: number
    avg_availability_pct: number
  }
  alerts: {
    overdue_count: number
    unassigned_count: number
  }
  pending_approval_count: number
  team: SupervisorTeamMember[]
  work_orders: WorkOrder[]
}

const { t, locale } = useI18n()
const router = useRouter()
const { getSyncColor, getSyncLabel } = useSyncStatus()
const authStore = useAuthStore()
const workOrderStore = useWorkOrderStore()
const loading = ref(true)
const data = ref<SupervisorDashboardData | null>(null)
const usingOfflineData = ref(false)
const lastLoadedAt = ref<string | null>(null)
const viewMode = ref<'kanban' | 'list'>('kanban')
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

function isNetworkError(error: unknown) {
  if (typeof error !== 'object' || error === null) return false
  const axiosLikeError = error as { response?: unknown; request?: unknown; code?: string; message?: string }
  return !axiosLikeError.response && (
    Boolean(axiosLikeError.request)
    || axiosLikeError.code === 'ERR_NETWORK'
    || axiosLikeError.message === 'Network Error'
  )
}

function isOverdue(wo: WorkOrder) {
  if (!wo.window_end) return false
  return new Date(wo.window_end) < new Date() && !['COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'].includes(wo.status)
}

function buildOfflineSupervisorSnapshot(workOrders: WorkOrder[]): SupervisorDashboardData {
  const sameDivision = authStore.user?.division_id
    ? workOrders.filter((wo) => String(wo.division || '') === String(authStore.user?.division_id))
    : workOrders

  const scopedWorkOrders = (sameDivision.length > 0 ? sameDivision : workOrders).map((wo) => ({
    ...wo,
    is_overdue: isOverdue(wo),
  }))

  const pmWorkOrders = scopedWorkOrders.filter((wo) => String(wo.maintenance_type || '').startsWith('PM_'))
  const pmCompleted = pmWorkOrders.filter((wo) => ['COMPLETED', 'VERIFIED', 'CLOSED'].includes(wo.status)).length
  const overdueCount = scopedWorkOrders.filter((wo) => wo.is_overdue).length
  const unassignedCount = scopedWorkOrders.filter((wo) => !wo.assigned_to).length

  const teamMap = new Map<string, SupervisorTeamMember>()
  for (const wo of scopedWorkOrders) {
    const techId = String(wo.assigned_to || `unassigned-${wo.id}`)
    const techName = wo.assigned_to_name || t('common.unassigned')
    const existing = teamMap.get(techId) || {
      id: techId,
      name: techName,
      employee_code: null,
      assigned_count: 0,
      status: 'available' as const,
    }
    existing.assigned_count += 1
    if (wo.status === 'IN_PROGRESS') {
      existing.status = 'working'
    }
    teamMap.set(techId, existing)
  }

  return {
    division: { name: authStore.user?.division_name || null },
    kpis: {
      pm_compliance_pct: pmWorkOrders.length ? Math.round((pmCompleted / pmWorkOrders.length) * 100) : 0,
      avg_availability_pct: scopedWorkOrders.length
        ? Math.max(0, Math.round(((scopedWorkOrders.length - overdueCount) / scopedWorkOrders.length) * 100))
        : 100,
    },
    alerts: {
      overdue_count: overdueCount,
      unassigned_count: unassignedCount,
    },
    pending_approval_count: scopedWorkOrders.filter((wo) => wo.status === 'COMPLETED').length,
    team: [...teamMap.values()].sort((a, b) => b.assigned_count - a.assigned_count),
    work_orders: scopedWorkOrders,
  }
}

async function loadDashboard() {
  loading.value = true
  try {
    const resp = await dashboardApi.supervisor()
    data.value = resp.data as SupervisorDashboardData
    usingOfflineData.value = false
    lastLoadedAt.value = new Date().toISOString()
  } catch (error) {
    try {
      await workOrderStore.fetchList()
      data.value = buildOfflineSupervisorSnapshot(workOrderStore.items)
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
})

const kanbanColumns = computed(() => [
  { key: 'PLANNED', label: t('status.PLANNED'), color: 'blue', icon: 'event_note' },
  { key: 'SCHEDULED', label: t('status.SCHEDULED'), color: 'indigo', icon: 'schedule' },
  { key: 'IN_PROGRESS', label: t('status.IN_PROGRESS'), color: 'primary', icon: 'engineering' },
  { key: 'ON_HOLD', label: t('status.ON_HOLD'), color: 'warning', icon: 'pause_circle' },
  { key: 'COMPLETED', label: t('status.COMPLETED'), color: 'positive', icon: 'check_circle' },
])

const kanbanData = computed<Record<string, WorkOrder[]>>(() => {
  const result: Record<string, WorkOrder[]> = {}
  for (const col of kanbanColumns.value) {
    result[col.key] = data.value?.work_orders.filter((wo) => wo.status === col.key) || []
  }
  return result
})

const priorityColors: Record<string, string> = {
  CRITICAL: 'negative',
  HIGH: 'deep-orange',
  MEDIUM: 'warning',
  LOW: 'grey',
}

function formatDate(iso?: string | null) {
  if (!iso) return ''
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(iso).toLocaleDateString(localeCode, { day: '2-digit', month: 'short' })
}

function navigateToWO(wo: WorkOrder) {
  void router.push({ name: 'work-order-detail', params: { id: wo.id } })
}

</script>

<template>
  <div>
    <div class="row items-center q-mb-lg">
      <div class="text-h4 text-weight-bold">{{ t('nav.dashboard') }}</div>
      <q-space />
      <q-btn-toggle
        v-model="viewMode"
        flat dense
        :options="[
          { value: 'kanban', icon: 'view_kanban' },
          { value: 'list', icon: 'view_list' },
        ]"
        toggle-color="primary"
        class="q-mr-md"
      />
      <q-badge v-if="data" color="primary" class="text-subtitle2 q-pa-sm">
        {{ data.division?.name }}
      </q-badge>
    </div>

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

      <!-- KPI Row -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge :value="data.kpis.pm_compliance_pct" :label="t('kpi.compliance')" unit="%" size="sm" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge :value="data.kpis.avg_availability_pct" :label="t('kpi.availability')" unit="%" size="sm" />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h4 text-weight-bold" :class="data.alerts.overdue_count > 0 ? 'text-negative' : 'text-positive'">
                {{ data.alerts.overdue_count }}
              </div>
              <div class="text-caption text-grey-7">{{ t('dashboard.overdue') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h4 text-weight-bold text-warning">{{ data.pending_approval_count }}</div>
              <div class="text-caption text-grey-7">{{ t('dashboard.toClose') }}</div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <div class="row q-col-gutter-md">
        <!-- Team -->
        <div class="col-12 col-md-3">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('dashboard.myTeam') }}</div>
              <q-list separator>
                <q-item v-for="tech in data.team" :key="tech.id" style="min-height: 48px;">
                  <q-item-section avatar>
                    <q-avatar size="32px" :color="tech.status === 'working' ? 'primary' : 'grey-4'" text-color="white">
                      {{ tech.name[0] }}
                    </q-avatar>
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>{{ tech.name }}</q-item-label>
                    <q-item-label caption>
                      {{ tech.employee_code }} | {{ tech.assigned_count }} {{ t('dashboard.tasks') }}
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <q-badge
                      :color="tech.status === 'working' ? 'primary' : 'grey'"
                      :label="tech.status === 'working' ? t('dashboard.working') : t('dashboard.available')"
                    />
                  </q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>

        <!-- Kanban / List -->
        <div class="col-12 col-md-9">
          <!-- KANBAN VIEW -->
          <div v-if="viewMode === 'kanban'" class="row q-col-gutter-sm kanban-container">
            <div
              v-for="col in kanbanColumns"
              :key="col.key"
              class="col"
              style="min-width: 200px;"
            >
              <div class="kanban-column rounded-borders q-pa-sm" style="background: #F5F5F5; min-height: 400px;">
                <!-- Column header -->
                <div class="row items-center q-mb-sm q-px-xs">
                  <q-icon :name="col.icon" :color="col.color" size="18px" class="q-mr-xs" />
                  <span class="text-caption text-weight-bold text-uppercase">{{ col.label }}</span>
                  <q-space />
                  <q-badge :color="col.color" :label="kanbanData[col.key]?.length || 0" />
                </div>

                <!-- Cards -->
                <div class="column q-gutter-y-xs">
                  <q-card
                    v-for="wo in kanbanData[col.key]"
                    :key="wo.id"
                    class="kanban-card cursor-pointer"
                    flat bordered
                    @click="navigateToWO(wo)"
                  >
                    <q-card-section class="q-pa-sm">
                      <div class="row items-center q-mb-xs">
                        <span class="text-caption text-grey-7">{{ wo.number }}</span>
                        <q-space />
                        <q-icon
                          name="circle"
                          :color="priorityColors[wo.priority]"
                          size="10px"
                        />
                      </div>
                      <div class="text-caption text-weight-medium ellipsis-2-lines q-mb-xs">
                        {{ wo.equipment_name }}
                      </div>
                      <div class="row items-center text-caption text-grey-6">
                        <q-icon v-if="wo.assigned_to_name" name="person" size="12px" class="q-mr-xs" />
                        <span class="ellipsis" style="max-width: 80px;">{{ wo.assigned_to_name || t('common.unassigned') }}</span>
                        <q-space />
                        <q-icon
                          v-if="wo.offline_sync_status"
                          name="cloud_off"
                          :color="getSyncColor(wo.offline_sync_status)"
                          size="16px"
                        >
                          <q-tooltip>{{ getSyncLabel(wo.offline_sync_status) }}</q-tooltip>
                        </q-icon>
                        <span :class="wo.is_overdue ? 'text-negative text-weight-bold' : ''">
                          {{ formatDate(wo.window_ideal) }}
                        </span>
                      </div>
                    </q-card-section>
                    <div
                      :class="`bg-${wo.is_overdue ? 'negative' : col.color}`"
                      style="height: 2px;"
                    />
                  </q-card>
                </div>

                <div v-if="!kanbanData[col.key]?.length" class="text-caption text-grey-5 text-center q-pa-md">
                  {{ t('dashboard.noWOs') }}
                </div>
              </div>
            </div>
          </div>

          <!-- LIST VIEW -->
          <q-card v-else>
            <q-card-section>
              <div class="row items-center q-mb-md">
                <div class="text-subtitle1 text-weight-bold">{{ t('dashboard.weekWOs') }}</div>
                <q-space />
                <q-badge v-if="data.alerts.unassigned_count > 0" color="warning">
                  {{ data.alerts.unassigned_count }} {{ t('common.unassigned') }}
                </q-badge>
              </div>
              <q-list separator>
                <q-item
                  v-for="wo in data.work_orders"
                  :key="wo.id"
                  clickable
                  @click="navigateToWO(wo)"
                  style="min-height: 48px;"
                >
                  <q-item-section avatar>
                    <q-icon
                      name="circle"
                      :color="priorityColors[wo.priority]"
                      size="12px"
                    />
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>
                      <span class="text-weight-medium">{{ wo.number }}</span> — {{ wo.equipment_name }}
                    </q-item-label>
                    <q-item-label caption>
                      {{ wo.title }}
                      <span v-if="wo.assigned_to_name"> | {{ wo.assigned_to_name }}</span>
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <div class="column items-end q-gutter-y-xs">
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
                      <span class="text-caption" :class="wo.is_overdue ? 'text-negative text-weight-bold' : 'text-grey-6'">
                        {{ formatDate(wo.window_ideal) }}
                      </span>
                    </div>
                  </q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.kanban-container {
  overflow-x: auto;
}
.kanban-card {
  transition: box-shadow 0.15s;
}
.kanban-card:hover {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
}
.ellipsis-2-lines {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
