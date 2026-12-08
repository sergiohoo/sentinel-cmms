<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import { useOnlineStatus } from '@/composables/useOnlineStatus'
import { useSyncStatus } from '@/composables/useSyncStatus'
import { useAuthStore } from '@/stores/auth'
import { useOfflineStore } from '@/stores/offline'
import { useWorkOrderStore } from '@/stores/workOrders'
import type { WorkOrder } from '@/types/domain'

const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const { isOnline } = useOnlineStatus()
const { getSyncColor, getSyncLabel } = useSyncStatus()
const offlineStore = useOfflineStore()
const store = useWorkOrderStore()
const authStore = useAuthStore()
const canCreate = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'].includes(authStore.userRole || ''),
)
const search = ref('')
const syncInProgress = ref(false)
const statusFilter = ref<string | null>(null)
const priorityFilter = ref<string | null>(null)
const oemFilter = ref(false)

const statusOptions = computed(() => [
  { label: t('common.all'), value: null },
  { label: t('status.REQUESTED'), value: 'REQUESTED' },
  { label: t('status.PLANNED'), value: 'PLANNED' },
  { label: t('status.SCHEDULED'), value: 'SCHEDULED' },
  { label: t('status.IN_PROGRESS'), value: 'IN_PROGRESS' },
  { label: t('status.ON_HOLD'), value: 'ON_HOLD' },
  { label: t('status.COMPLETED'), value: 'COMPLETED' },
  { label: t('status.CLOSED'), value: 'CLOSED' },
])

const priorityOptions = computed(() => [
  { label: t('common.all'), value: null },
  { label: t('priority.CRITICAL'), value: 'CRITICAL' },
  { label: t('priority.HIGH'), value: 'HIGH' },
  { label: t('priority.MEDIUM'), value: 'MEDIUM' },
  { label: t('priority.LOW'), value: 'LOW' },
])

const columns = computed(() => [
  { name: 'number', label: t('workOrder.number'), field: 'number', sortable: true, align: 'left' as const },
  { name: 'title', label: t('workOrder.title'), field: 'title', align: 'left' as const, style: 'max-width: 300px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;' },
  { name: 'equipment', label: t('equipment.title'), field: 'equipment_code', align: 'left' as const },
  { name: 'priority', label: t('common.priority'), field: 'priority', align: 'center' as const },
  { name: 'status', label: t('common.status'), field: 'status', align: 'center' as const },
  { name: 'assigned', label: t('workOrder.assignedTo'), field: 'assigned_to_name', align: 'left' as const },
  { name: 'date', label: t('common.date'), field: 'window_ideal', align: 'center' as const },
])

const showOfflineBanner = computed(() => !isOnline.value || store.usingOfflineData)
const staleSnapshot = computed(() => store.usingOfflineData || (!isOnline.value && Boolean(store.lastLoadedAt)))
const hasSyncIssues = computed(() => offlineStore.conflictCount > 0 || offlineStore.failedCount > 0)
const showSyncBanner = computed(() => showOfflineBanner.value || store.pendingSyncCount > 0 || hasSyncIssues.value)
const syncBannerColor = computed(() => hasSyncIssues.value ? 'bg-red-1 text-negative' : 'bg-orange-1 text-orange-10')
const syncBannerIcon = computed(() => hasSyncIssues.value ? 'sync_problem' : 'cloud_off')
const syncBannerMessage = computed(() => staleSnapshot.value ? t('sync.staleData') : (showOfflineBanner.value ? t('dashboard.offlineSnapshot') : t('sync.pendingChanges')))
const syncBannerCaption = computed(() => {
  const parts: string[] = []

  if (staleSnapshot.value && store.lastLoadedAt) {
    parts.push(`${t('sync.lastSync')}: ${formatDateTime(store.lastLoadedAt)}`)
  }
  if (store.pendingSyncCount > 0) {
    parts.push(`${store.pendingSyncCount} ${t('dashboard.pendingSyncNotice')}`)
  }
  if (offlineStore.conflictCount > 0) {
    parts.push(`${offlineStore.conflictCount} ${t('sync.conflicts')}`)
  }
  if (offlineStore.failedCount > 0) {
    parts.push(`${offlineStore.failedCount} ${t('sync.failed')}`)
  }

  return parts.join(' · ')
})

async function loadData() {
  const params: Record<string, unknown> = { search: search.value || undefined }
  if (statusFilter.value) params.status = statusFilter.value
  if (priorityFilter.value) params.priority = priorityFilter.value
  if (oemFilter.value) params.requires_oem = true

  try {
    await store.fetchList(params)
  } catch {
    $q.notify({
      type: 'negative',
      message: store.loadError || t('common.error'),
    })
  }
}

function formatDate(iso?: string | null) {
  if (!iso) return ''
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(iso).toLocaleDateString(localeCode, { day: '2-digit', month: 'short' })
}

function formatDateTime(iso?: string | null) {
  if (!iso) return '—'
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(iso).toLocaleString(localeCode, {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function onRowClick(_evt: Event, row: WorkOrder) {
  void router.push({ name: 'work-order-detail', params: { id: row.id } })
}

function goToSyncIssues() {
  void router.push({ name: 'settings' })
}

async function syncNow() {
  if (!isOnline.value) {
    $q.notify({ type: 'warning', message: t('sync.offline') })
    return
  }

  syncInProgress.value = true

  try {
    const result = await offlineStore.doFullSync()
    await loadData()

    const hasIssues = (result.failCount || 0) > 0 || (result.conflictCount || 0) > 0
    $q.notify({
      type: hasIssues ? 'warning' : 'positive',
      message: hasIssues ? t('sync.syncError') : t('settings.syncComplete'),
      caption: hasIssues
        ? `${result.failCount || 0} ${t('sync.failed')}`
        : `${result.successCount || 0} ${t('settings.uploaded')}`,
    })
  } catch {
    $q.notify({ type: 'negative', message: offlineStore.syncError || t('settings.syncError') })
  } finally {
    syncInProgress.value = false
  }
}

const loadSummary = computed(() => {
  const parts: string[] = []

  if (store.lastLoadedAt) {
    parts.push(`${t('sync.lastSync')}: ${formatDateTime(store.lastLoadedAt)}`)
  }

  parts.push(staleSnapshot.value ? t('sync.staleData') : (store.usingOfflineData ? t('dashboard.offlineSnapshot') : t('sync.online')))
  return parts.join(' · ')
})

watch(isOnline, (online, previous) => {
  if (online && !previous && (store.usingOfflineData || store.pendingSyncCount > 0 || hasSyncIssues.value)) {
    void loadData()
  }
})

onMounted(async () => {
  await offlineStore.refreshStatus()
  await loadData()
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-sm">
      <div class="text-h4 text-weight-bold">{{ t('workOrder.title') }}</div>
      <q-space />
      <q-btn
        v-if="canCreate"
        color="primary"
        icon="add"
        label="Nueva OT"
        no-caps
        class="q-mr-sm"
        :to="{ name: 'work-order-new' }"
      />
      <q-btn
        flat
        round
        dense
        icon="refresh"
        :loading="store.loading"
        @click="loadData"
      />
      <q-badge v-if="store.pendingSyncCount > 0" color="warning" class="text-subtitle2 q-pa-sm q-mr-sm">
        {{ store.pendingSyncCount }}
      </q-badge>
      <q-badge color="blue-grey" class="text-subtitle2 q-pa-sm">{{ t('workOrder.totalCount', { count: store.total }) }}</q-badge>
    </div>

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
      @sync="syncNow"
      @issues="goToSyncIssues"
    />

    <q-banner v-if="store.loadError && !store.items.length" rounded class="bg-red-1 text-negative q-mb-md">
      <div class="row items-center q-gutter-sm">
        <q-icon name="error" size="20px" />
        <div class="col">
          <div>{{ store.loadError }}</div>
          <div class="text-caption">{{ t('sync.retry') }}</div>
        </div>
        <q-btn flat dense no-caps icon="refresh" :label="t('sync.retry')" @click="loadData" />
      </div>
    </q-banner>

    <!-- Filters -->
    <q-card class="q-mb-md">
      <q-card-section class="row q-col-gutter-md items-end">
        <div class="col-12 col-sm-4">
          <q-input
            v-model="search"
            :label="t('common.search')"
            dense outlined
            debounce="400"
            @update:model-value="loadData"
          >
            <template #prepend><q-icon name="search" /></template>
          </q-input>
        </div>
        <div class="col-6 col-sm-3">
          <q-select
            v-model="statusFilter"
            :options="statusOptions"
            :label="t('common.status')"
            dense outlined emit-value map-options
            @update:model-value="loadData"
          />
        </div>
        <div class="col-6 col-sm-3">
          <q-select
            v-model="priorityFilter"
            :options="priorityOptions"
            :label="t('common.priority')"
            dense outlined emit-value map-options
            @update:model-value="loadData"
          />
        </div>
        <div class="col-6 col-sm-2 flex items-center">
          <q-toggle
            v-model="oemFilter"
            :label="t('provider.requiresOEM')"
            dense
            @update:model-value="loadData"
          />
        </div>
      </q-card-section>
    </q-card>

    <!-- Loading -->
    <div v-if="store.loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="40px" />
    </div>

    <!-- Table -->
    <q-table
      v-else
      :rows="store.items"
      :columns="columns"
      row-key="id"
      flat bordered
      :rows-per-page-options="[25, 50]"
      @row-click="onRowClick"
      class="cursor-pointer"
    >
      <template #body-cell-priority="props">
        <q-td :props="props">
          <StatusBadge :status="props.value" type="priority" size="sm" />
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props">
          <div class="row items-center justify-center q-gutter-xs no-wrap">
            <StatusBadge :status="props.value" size="sm" />
            <q-icon
              v-if="props.row.offline_sync_status"
              name="cloud_off"
              :color="getSyncColor(props.row.offline_sync_status)"
              size="18px"
            >
              <q-tooltip>{{ getSyncLabel(props.row.offline_sync_status) }}</q-tooltip>
            </q-icon>
          </div>
        </q-td>
      </template>
      <template #body-cell-date="props">
        <q-td :props="props">
          {{ formatDate(props.value) }}
        </q-td>
      </template>
    </q-table>
  </div>
</template>
