<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useOnlineStatus } from '@/composables/useOnlineStatus'
import { useAuthStore } from '@/stores/auth'
import { useOfflineStore } from '@/stores/offline'
import type { SyncActivityRecord, SyncQueueRecord, SyncResolutionStrategy } from '@/types/offline'

const { t, locale } = useI18n()
const $q = useQuasar()
const { isOnline } = useOnlineStatus()
const authStore = useAuthStore()
const offlineStore = useOfflineStore()

const selectedLang = ref(locale.value)
const syncing = ref(false)
const loadingIssues = ref(false)
const syncIssues = ref<SyncQueueRecord[]>([])

const languages = [
  { label: 'Español', value: 'es' },
  { label: 'English', value: 'en' },
  { label: 'Português', value: 'pt' },
]

function changeLanguage(lang: string) {
  locale.value = lang
  localStorage.setItem('locale', lang)
}

function formatTimestamp(value?: string | null) {
  return value ? new Date(value).toLocaleString(locale.value) : t('settings.never')
}

function formatEntityType(entityType?: string | null) {
  if (!entityType) return '—'
  const key = `sync.entityTypes.${entityType}`
  const translated = t(key)
  return translated.startsWith('sync.entityTypes.') ? entityType : translated
}

function getActivityColor(level?: SyncActivityRecord['level']) {
  if (level === 'error') return 'negative'
  if (level === 'warning') return 'orange'
  if (level === 'success') return 'positive'
  return 'primary'
}

function getActivityIcon(item: SyncActivityRecord) {
  switch (item.event) {
    case 'queued':
      return 'cloud_queue'
    case 'upload_success':
      return 'cloud_done'
    case 'upload_failed':
      return 'sync_problem'
    case 'conflict_detected':
      return 'warning'
    case 'download_completed':
      return 'download_done'
    case 'conflict_resolved':
      return 'task_alt'
    default:
      return 'sync'
  }
}

function getActivityTitle(item: SyncActivityRecord) {
  switch (item.event) {
    case 'queued':
      return t('sync.activity.queued')
    case 'upload_success':
      return t('sync.activity.uploadSuccess')
    case 'upload_failed':
      return t('sync.activity.uploadFailed')
    case 'conflict_detected':
      return t('sync.activity.conflictDetected')
    case 'download_completed':
      return t('sync.activity.downloadCompleted')
    case 'conflict_resolved':
      return t('sync.activity.conflictResolved')
    default:
      return t('sync.activity.syncCompleted')
  }
}

function getActivityCaption(item: SyncActivityRecord) {
  const target = item.entity_type
    ? `${formatEntityType(item.entity_type)}${item.entity_id ? ` #${item.entity_id}` : ''}`
    : ''

  if (target && item.detail) return `${target} · ${item.detail}`
  if (target) return target
  return item.detail || '—'
}

async function loadSyncIssues() {
  loadingIssues.value = true
  try {
    await offlineStore.refreshStatus()
    syncIssues.value = await offlineStore.getSyncIssues()
  } finally {
    loadingIssues.value = false
  }
}

async function doSync() {
  syncing.value = true
  try {
    const result = await offlineStore.doFullSync()
    await loadSyncIssues()
    const hasIssues = (result.failCount || 0) > 0 || (result.conflictCount || 0) > 0
    $q.notify({
      type: hasIssues ? 'warning' : 'positive',
      message: hasIssues
        ? `${t('settings.syncComplete')} · ${result.successCount || 0} ${t('settings.uploaded')} · ${result.failCount || 0} ${t('sync.failed')}`
        : `${t('settings.syncComplete')} (${result.successCount || 0} ${t('settings.uploaded')})`,
    })
  } catch {
    await loadSyncIssues()
    $q.notify({ type: 'negative', message: offlineStore.syncError || t('settings.syncError') })
  } finally {
    syncing.value = false
  }
}

async function retrySyncItem(item: SyncQueueRecord) {
  if (item?.localId == null) return
  await offlineStore.retrySyncItem(item.localId)
  try {
    await offlineStore.doUpload()
  } catch {
    // keep issue visible if retry still fails
  }
  await loadSyncIssues()
  $q.notify({ type: 'info', message: t('settings.retrySuccess') })
}

async function resolveSyncIssue(item: SyncQueueRecord, resolution: SyncResolutionStrategy) {
  if (item?.localId == null) return

  await offlineStore.resolveSyncConflict(item.localId, resolution)
  await loadSyncIssues()

  $q.notify({
    type: resolution === 'accept_server' ? 'warning' : 'positive',
    message: resolution === 'accept_server' ? t('sync.acceptServer') : t('sync.acceptLocal'),
  })
}

function discardSyncItem(item: SyncQueueRecord) {
  if (item?.localId == null) return

  $q.dialog({
    title: t('sync.discard'),
    message: t('settings.discardConfirm'),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    await offlineStore.discardSyncItem(item.localId)
    await loadSyncIssues()
    $q.notify({ type: 'warning', message: t('settings.discarded') })
  })
}

async function clearOfflineData() {
  $q.dialog({
    title: t('settings.clearData'),
    message: t('settings.clearDataConfirm'),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    const { default: db } = await import('@/offline/db')
    await db.delete()
    syncIssues.value = []
    await offlineStore.refreshStatus()
    $q.notify({ type: 'info', message: t('settings.dataCleared') })
  })
}

const roleDisplay = computed(() => {
  const translated = t(`roles.${authStore.userRole}`)
  return translated.startsWith('roles.') ? authStore.userRole : translated
})

const canManageCatalogs = computed(() => {
  const role = authStore.userRole
  return role === 'SUPERINTENDENT' || role === 'PLANNER'
})

const catalogCards = [
  {
    name: 'settings-predictive-techniques',
    icon: 'science',
    titleKey: 'settings.catalogs.predictiveTechniques',
    descKey: 'settings.catalogs.predictiveTechniquesDesc',
  },
  {
    name: 'settings-system-categories',
    icon: 'category',
    titleKey: 'settings.catalogs.systemCategories',
    descKey: 'settings.catalogs.systemCategoriesDesc',
  },
  {
    name: 'settings-providers',
    icon: 'business_center',
    titleKey: 'settings.catalogs.providers',
    descKey: 'settings.catalogs.providersDesc',
  },
  {
    name: 'settings-scada-sources',
    icon: 'hub',
    titleKey: 'settings.catalogs.scadaSources',
    descKey: 'settings.catalogs.scadaSourcesDesc',
  },
  {
    name: 'settings-scada-tags',
    icon: 'label',
    titleKey: 'settings.catalogs.scadaTags',
    descKey: 'settings.catalogs.scadaTagsDesc',
  },
] as const

const isDataStale = computed(() => {
  if (!offlineStore.lastSync) return false
  return Date.now() - new Date(offlineStore.lastSync).getTime() > 24 * 60 * 60 * 1000
})

const syncHealthState = computed<'healthy' | 'warning' | 'degraded' | 'offline'>(() => {
  if (!isOnline.value) return 'offline'
  if (offlineStore.failedCount > 0 || offlineStore.syncError) return 'degraded'
  if (offlineStore.conflictCount > 0 || offlineStore.pendingCount > 0 || isDataStale.value) return 'warning'
  return 'healthy'
})

const syncHealthColor = computed(() => {
  if (syncHealthState.value === 'degraded') return 'negative'
  if (syncHealthState.value === 'warning') return 'warning'
  return syncHealthState.value === 'healthy' ? 'positive' : 'grey-7'
})

const syncHealthIcon = computed(() => {
  if (syncHealthState.value === 'degraded') return 'sync_problem'
  if (syncHealthState.value === 'warning') return 'warning'
  return syncHealthState.value === 'healthy' ? 'verified' : 'cloud_off'
})

const syncHealthLabel = computed(() => {
  if (syncHealthState.value === 'degraded') return t('settings.healthDegraded')
  if (syncHealthState.value === 'warning') return t('settings.healthAttention')
  if (syncHealthState.value === 'offline') return t('settings.healthOffline')
  return t('settings.healthHealthy')
})

const recentActivity = computed(() => offlineStore.activityLog.slice(0, 8))
const latestActivity = computed(() => recentActivity.value[0] || null)

onMounted(async () => {
  await offlineStore.refreshStatus()
  await loadSyncIssues()
})
</script>

<template>
  <div>
    <div class="text-h4 text-weight-bold q-mb-lg">{{ t('nav.settings') }}</div>

    <q-card class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('settings.profile') }}</div>
        <q-list>
          <q-item>
            <q-item-section avatar>
              <q-avatar color="primary" text-color="white" size="48px">
                {{ authStore.user?.first_name?.[0] || 'U' }}
              </q-avatar>
            </q-item-section>
            <q-item-section>
              <q-item-label class="text-weight-medium text-subtitle1">
                {{ authStore.user?.first_name }} {{ authStore.user?.last_name }}
              </q-item-label>
              <q-item-label caption>{{ authStore.user?.email }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-separator />
          <q-item>
            <q-item-section>
              <q-item-label caption>{{ t('settings.role') }}</q-item-label>
              <q-item-label>{{ roleDisplay }}</q-item-label>
            </q-item-section>
            <q-item-section side>
              <q-badge color="primary">{{ authStore.user?.employee_code }}</q-badge>
            </q-item-section>
          </q-item>
          <q-item v-if="authStore.user?.division_name">
            <q-item-section>
              <q-item-label caption>{{ t('equipment.division') }}</q-item-label>
              <q-item-label>{{ authStore.user?.division_name }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item v-if="authStore.user?.company_name">
            <q-item-section>
              <q-item-label caption>{{ t('settings.company') }}</q-item-label>
              <q-item-label>{{ authStore.user?.company_name }}</q-item-label>
            </q-item-section>
          </q-item>
        </q-list>
      </q-card-section>
    </q-card>

    <q-card class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('settings.language') }}</div>
        <q-option-group
          v-model="selectedLang"
          :options="languages"
          type="radio"
          @update:model-value="changeLanguage"
        />
      </q-card-section>
    </q-card>

    <q-card class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('settings.offlineSync') }}</div>

        <div class="row q-col-gutter-md q-mb-md">
          <div class="col-12 col-sm-6 col-lg-3">
            <q-card flat bordered>
              <q-card-section>
                <div class="text-caption text-grey-6">{{ t('settings.syncHealth') }}</div>
                <div class="row items-center q-gutter-sm q-mt-xs">
                  <q-icon :name="syncHealthIcon" :color="syncHealthColor" size="24px" />
                  <div class="text-subtitle1 text-weight-medium">{{ syncHealthLabel }}</div>
                </div>
              </q-card-section>
            </q-card>
          </div>
          <div class="col-12 col-sm-6 col-lg-3">
            <q-card flat bordered>
              <q-card-section>
                <div class="text-caption text-grey-6">{{ t('settings.lastAttempt') }}</div>
                <div class="text-subtitle2 text-weight-medium q-mt-xs">{{ formatTimestamp(offlineStore.lastSyncAttempt) }}</div>
              </q-card-section>
            </q-card>
          </div>
          <div class="col-12 col-sm-6 col-lg-3">
            <q-card flat bordered>
              <q-card-section>
                <div class="text-caption text-grey-6">{{ t('settings.issueSummary') }}</div>
                <div class="text-subtitle1 text-weight-medium q-mt-xs">
                  {{ offlineStore.pendingCount + offlineStore.conflictCount + offlineStore.failedCount }}
                </div>
                <div class="text-caption text-grey-7">
                  {{ offlineStore.pendingCount }} {{ t('sync.pendingChanges') }} · {{ offlineStore.conflictCount }} {{ t('sync.conflicts') }} · {{ offlineStore.failedCount }} {{ t('sync.failed') }}
                </div>
              </q-card-section>
            </q-card>
          </div>
          <div class="col-12 col-sm-6 col-lg-3">
            <q-card flat bordered>
              <q-card-section>
                <div class="text-caption text-grey-6">{{ t('settings.latestEvent') }}</div>
                <div class="text-subtitle2 text-weight-medium q-mt-xs">{{ latestActivity ? getActivityTitle(latestActivity) : t('settings.noRecentActivity') }}</div>
                <div v-if="latestActivity" class="text-caption text-grey-7">{{ formatTimestamp(latestActivity.created_at) }}</div>
              </q-card-section>
            </q-card>
          </div>
        </div>

        <q-list>
          <q-item>
            <q-item-section>
              <q-item-label>{{ t('sync.lastSync') }}</q-item-label>
              <q-item-label caption>
                {{ formatTimestamp(offlineStore.lastSync) }}
              </q-item-label>
            </q-item-section>
            <q-item-section side class="items-end q-gutter-xs">
              <q-badge v-if="offlineStore.pendingCount > 0" color="warning">
                {{ offlineStore.pendingCount }} {{ t('sync.pendingChanges') }}
              </q-badge>
              <q-badge v-if="offlineStore.conflictCount > 0" color="orange">
                {{ offlineStore.conflictCount }} {{ t('sync.conflicts') }}
              </q-badge>
              <q-badge v-if="offlineStore.failedCount > 0" color="negative">
                {{ offlineStore.failedCount }} {{ t('sync.failed') }}
              </q-badge>
            </q-item-section>
          </q-item>
        </q-list>

        <q-banner v-if="offlineStore.syncError" dense rounded class="bg-red-1 text-negative q-mt-md">
          <div>{{ offlineStore.syncError }}</div>
          <div class="text-caption">{{ t('settings.lastAttempt') }}: {{ formatTimestamp(offlineStore.lastSyncAttempt) }}</div>
        </q-banner>

        <q-banner v-else-if="isDataStale" dense rounded class="bg-orange-1 text-orange-10 q-mt-md">
          <div>{{ t('sync.staleData') }}</div>
          <div class="text-caption">{{ t('settings.lastAttempt') }}: {{ formatTimestamp(offlineStore.lastSyncAttempt) }}</div>
        </q-banner>
      </q-card-section>

      <q-card-actions class="q-px-md q-pb-md">
        <q-btn
          color="primary"
          icon="sync"
          :label="t('sync.syncNow')"
          :loading="syncing"
          @click="doSync"
          style="min-height: 48px;"
        />
        <q-space />
        <q-btn
          flat
          color="negative"
          icon="delete_sweep"
          :label="t('settings.clearData')"
          @click="clearOfflineData"
          style="min-height: 48px;"
        />
      </q-card-actions>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle2 text-weight-medium q-mb-md">{{ t('settings.issueSummary') }}</div>
        <q-list bordered separator>
          <q-item v-if="loadingIssues">
            <q-item-section class="text-grey-6">{{ t('common.loading') }}</q-item-section>
          </q-item>
          <q-item v-else-if="!syncIssues.length">
            <q-item-section class="text-grey-6">{{ t('sync.issuesEmpty') }}</q-item-section>
          </q-item>
          <q-item v-for="item in syncIssues" :key="item.localId || `${item.entity_type}-${item.created_at}`">
            <q-item-section>
              <q-item-label class="text-weight-medium">
                {{ formatEntityType(item.entity_type) }}
                <span v-if="item.entity_id" class="text-grey-7">#{{ item.entity_id }}</span>
              </q-item-label>
              <q-item-label caption>
                {{ formatTimestamp(item.created_at) }}
              </q-item-label>
              <q-item-label caption class="text-negative">
                {{ item.conflict_resolution?.error || item.last_error || t('sync.syncError') }}
              </q-item-label>
              <q-item-label
                v-if="item.sync_status === 'CONFLICT' && item.conflict_resolution?.suggested_resolution"
                caption
                class="text-orange-9"
              >
                {{ t('sync.suggestedResolution') }}: {{ item.conflict_resolution.suggested_resolution === 'accept_local' ? t('sync.acceptLocal') : t('sync.acceptServer') }}
              </q-item-label>
            </q-item-section>
            <q-item-section side top>
              <div class="column items-end q-gutter-xs">
                <q-badge :color="item.sync_status === 'CONFLICT' ? 'orange' : 'negative'">
                  {{ item.sync_status === 'CONFLICT' ? t('sync.conflicts') : t('sync.failed') }}
                </q-badge>
                <div v-if="item.sync_status === 'CONFLICT'" class="column items-end q-gutter-xs">
                  <q-btn dense flat color="primary" icon="publish" :label="t('sync.acceptLocal')" @click="resolveSyncIssue(item, 'accept_local')" />
                  <q-btn dense flat color="secondary" icon="cloud_download" :label="t('sync.acceptServer')" @click="resolveSyncIssue(item, 'accept_server')" />
                </div>
                <div class="row q-gutter-xs">
                  <q-btn dense flat color="primary" icon="refresh" :label="t('sync.retry')" @click="retrySyncItem(item)" />
                  <q-btn dense flat color="negative" icon="delete" :label="t('sync.discard')" @click="discardSyncItem(item)" />
                </div>
              </div>
            </q-item-section>
          </q-item>
        </q-list>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle2 text-weight-medium q-mb-md">{{ t('settings.recentActivity') }}</div>
        <q-list bordered separator>
          <q-item v-if="!recentActivity.length">
            <q-item-section class="text-grey-6">{{ t('settings.noRecentActivity') }}</q-item-section>
          </q-item>
          <q-item v-for="entry in recentActivity" :key="entry.id">
            <q-item-section avatar top>
              <q-icon :name="getActivityIcon(entry)" :color="getActivityColor(entry.level)" />
            </q-item-section>
            <q-item-section>
              <q-item-label class="text-weight-medium">{{ getActivityTitle(entry) }}</q-item-label>
              <q-item-label caption>{{ getActivityCaption(entry) }}</q-item-label>
            </q-item-section>
            <q-item-section side top>
              <q-badge outline :color="getActivityColor(entry.level)">
                {{ formatTimestamp(entry.created_at) }}
              </q-badge>
            </q-item-section>
          </q-item>
        </q-list>
      </q-card-section>
    </q-card>

    <q-card v-if="canManageCatalogs" class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('settings.catalogs.title') }}</div>
        <div class="text-caption text-grey-7 q-mb-md">{{ t('settings.catalogs.subtitle') }}</div>
        <div class="row q-col-gutter-md">
          <div v-for="card in catalogCards" :key="card.name" class="col-12 col-sm-6 col-lg-4">
            <q-card flat bordered class="cursor-pointer full-height" @click="$router.push({ name: card.name })">
              <q-card-section>
                <div class="row items-center q-gutter-sm q-mb-sm">
                  <q-icon :name="card.icon" color="primary" size="28px" />
                  <div class="text-subtitle1 text-weight-medium">{{ t(card.titleKey) }}</div>
                </div>
                <div class="text-caption text-grey-7">{{ t(card.descKey) }}</div>
              </q-card-section>
              <q-card-actions align="right">
                <q-btn flat dense icon="arrow_forward" :label="t('settings.catalogs.openCatalog')" no-caps color="primary" />
              </q-card-actions>
            </q-card>
          </div>
        </div>
      </q-card-section>
    </q-card>

    <q-card>
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('settings.about') }}</div>
        <q-list dense>
          <q-item>
            <q-item-section>
              <q-item-label caption>{{ t('settings.version') }}</q-item-label>
              <q-item-label>Sentinel CMMS v1.0.0</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>{{ t('settings.modules') }}</q-item-label>
              <q-item-label>{{ t('settings.modulesList') }}</q-item-label>
            </q-item-section>
          </q-item>
        </q-list>
      </q-card-section>
    </q-card>
  </div>
</template>
