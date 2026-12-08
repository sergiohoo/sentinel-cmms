<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import dashboardApi from '@/api/dashboard'
import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import { useDashboardSync } from '@/composables/useDashboardSync'
import { useSyncStatus } from '@/composables/useSyncStatus'
import { useAuthStore } from '@/stores/auth'
import { useWorkOrderStore } from '@/stores/workOrders'
import type { WorkOrder } from '@/types/domain'

type TechnicianDashboardData = {
  stats: {
    total_pending: number
    completed_today: number
  }
  today: WorkOrder[]
  this_week: WorkOrder[]
}

const { t } = useI18n()
const router = useRouter()
const { getSyncColor, getSyncLabel } = useSyncStatus()
const authStore = useAuthStore()
const workOrderStore = useWorkOrderStore()
const loading = ref(true)
const data = ref<TechnicianDashboardData | null>(null)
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

function isNetworkError(error: unknown) {
  if (typeof error !== 'object' || error === null) return false
  const axiosLikeError = error as { response?: unknown; request?: unknown; code?: string; message?: string }
  return !axiosLikeError.response && (
    Boolean(axiosLikeError.request)
    || axiosLikeError.code === 'ERR_NETWORK'
    || axiosLikeError.message === 'Network Error'
  )
}

function isSameDay(value: string | null | undefined, target = new Date()) {
  if (!value) return false
  const date = new Date(value)
  return !Number.isNaN(date.getTime()) && date.toDateString() === target.toDateString()
}

function isWithinThisWeek(value: string | null | undefined) {
  if (!value) return false
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return false

  const now = new Date()
  const weekLimit = new Date(now)
  weekLimit.setDate(now.getDate() + 7)
  return date >= now && date <= weekLimit
}

function buildOfflineDashboardSnapshot(workOrders: WorkOrder[]): TechnicianDashboardData {
  const visibleWorkOrders = workOrders
    .filter((wo) => !authStore.user?.id || String(wo.assigned_to || '') === String(authStore.user.id))
    .filter((wo) => !['CLOSED', 'CANCELLED'].includes(wo.status))

  const today = visibleWorkOrders
    .filter((wo) => isSameDay(wo.window_ideal || wo.window_start || wo.window_end))
    .map((wo) => ({
      ...wo,
      is_overdue: Boolean(wo.window_end && new Date(wo.window_end) < new Date() && !['COMPLETED', 'CLOSED'].includes(wo.status)),
    }))

  const thisWeek = visibleWorkOrders.filter((wo) => {
    const referenceDate = wo.window_ideal || wo.window_start || wo.window_end
    return !isSameDay(referenceDate) && isWithinThisWeek(referenceDate)
  })

  return {
    stats: {
      total_pending: visibleWorkOrders.filter((wo) => ['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'PLANNED'].includes(wo.status)).length,
      completed_today: visibleWorkOrders.filter((wo) => wo.status === 'COMPLETED' && isSameDay(wo.completed_at)).length,
    },
    today,
    this_week: thisWeek,
  }
}

async function loadDashboard() {
  loading.value = true
  try {
    const resp = await dashboardApi.technician()
    data.value = resp.data as TechnicianDashboardData
    usingOfflineData.value = false
    lastLoadedAt.value = new Date().toISOString()
  } catch (error) {
    if (!isNetworkError(error)) throw error

    await workOrderStore.fetchList({ assigned_to: authStore.user?.id || undefined })
    data.value = buildOfflineDashboardSnapshot(workOrderStore.items)
    usingOfflineData.value = true
    lastLoadedAt.value = new Date().toISOString()
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadDashboard()
})

function navigateToWO(wo: WorkOrder) {
  void router.push({ name: 'work-order-detail', params: { id: wo.id } })
}

const priorityIcon: Record<string, string> = {
  CRITICAL: 'error',
  HIGH: 'warning',
  MEDIUM: 'remove_circle_outline',
  LOW: 'arrow_downward',
}
</script>

<template>
  <div>
    <div class="text-h5 text-weight-bold q-mb-lg">{{ t('nav.dashboard') }}</div>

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

      <!-- Stats bar -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-6">
          <q-card class="bg-primary text-white">
            <q-card-section class="row items-center">
              <q-icon name="pending_actions" size="36px" class="q-mr-md" />
              <div>
                <div class="text-h4 text-weight-bold">{{ data.stats.total_pending }}</div>
                <div class="text-caption">{{ t('dashboard.pendingTasks') }}</div>
              </div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6">
          <q-card class="bg-positive text-white">
            <q-card-section class="row items-center">
              <q-icon name="check_circle" size="36px" class="q-mr-md" />
              <div>
                <div class="text-h4 text-weight-bold">{{ data.stats.completed_today }}</div>
                <div class="text-caption">{{ t('dashboard.completedToday') }}</div>
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Today's tasks -->
      <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('dashboard.myTasksToday') }}</div>
      <div class="column q-gutter-y-sm q-mb-lg">
        <q-card
          v-for="wo in data.today"
          :key="wo.id"
          clickable
          @click="navigateToWO(wo)"
          class="task-card"
          :class="{ 'border-left-overdue': wo.is_overdue }"
        >
          <q-card-section>
            <div class="row items-center q-mb-sm">
              <q-icon :name="priorityIcon[wo.priority] || 'remove'" size="20px" class="q-mr-sm" />
              <StatusBadge :status="wo.priority" type="priority" size="sm" />
              <q-space />
              <div class="row items-center q-gutter-xs">
                <StatusBadge :status="wo.status" size="sm" />
                <q-icon
                  v-if="wo.offline_sync_status"
                  name="cloud_off"
                  :color="getSyncColor(wo.offline_sync_status)"
                  size="18px"
                >
                  <q-tooltip>{{ getSyncLabel(wo.offline_sync_status) }}</q-tooltip>
                </q-icon>
              </div>
            </div>

            <div class="text-subtitle1 text-weight-medium q-mb-xs">{{ wo.equipment_name }}</div>
            <div class="text-body2 text-grey-7 q-mb-sm">{{ wo.title }}</div>

            <!-- Safety info -->
            <div v-if="wo.required_ppe?.length" class="row q-gutter-x-xs q-mb-xs">
              <q-chip
                v-for="ppe in wo.required_ppe"
                :key="ppe"
                dense
                color="amber-1"
                text-color="warning"
                size="sm"
                icon="shield"
              >
                {{ $t('ppe.' + ppe, ppe) }}
              </q-chip>
            </div>

            <div class="row items-center text-caption text-grey-6">
              <q-icon name="schedule" size="14px" class="q-mr-xs" />
              <span v-if="wo.estimated_hours">~{{ wo.estimated_hours }}h</span>
              <q-space />
              <span v-if="wo.checklist_progress">
                {{ wo.checklist_progress.completed }}/{{ wo.checklist_progress.total }} pasos
              </span>
            </div>
          </q-card-section>
        </q-card>

        <div v-if="!data.today.length" class="text-grey-5 text-center q-pa-lg">
          {{ t('dashboard.noTasksToday') }}
        </div>
      </div>

      <!-- This week -->
      <div v-if="data.this_week.length" class="q-mb-lg">
        <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('dashboard.thisWeek') }}</div>
        <div class="column q-gutter-y-sm">
          <q-card
            v-for="wo in data.this_week"
            :key="wo.id"
            clickable
            @click="navigateToWO(wo)"
            class="task-card"
          >
            <q-card-section class="q-py-sm">
              <div class="row items-center">
                <div class="col">
                  <div class="text-body2 text-weight-medium">{{ wo.equipment_name }}</div>
                  <div class="text-caption text-grey-7">{{ wo.title }}</div>
                </div>
                <StatusBadge :status="wo.priority" type="priority" size="sm" />
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.task-card {
  transition: box-shadow 0.2s;
  min-height: 48px;
}
.task-card:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}
.border-left-overdue {
  border-left: 4px solid #C62828;
}
</style>
