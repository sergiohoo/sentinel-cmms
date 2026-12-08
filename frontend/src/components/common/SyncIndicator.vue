<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { useOnlineStatus } from '@/composables/useOnlineStatus'
import type { SyncActivityRecord } from '@/types/offline'

interface Props {
  pendingCount?: number
  conflictCount?: number
  failedCount?: number
  lastSync?: string | null
  lastSyncAttempt?: string | null
  lastSyncBytes?: number | null
  lastSyncWasDelta?: boolean
  lastSyncWasEmpty?: boolean
  syncError?: string | null
  activityLog?: SyncActivityRecord[]
}

const props = withDefaults(defineProps<Props>(), {
  pendingCount: 0,
  conflictCount: 0,
  failedCount: 0,
  lastSync: null,
  lastSyncAttempt: null,
  lastSyncBytes: null,
  lastSyncWasDelta: false,
  lastSyncWasEmpty: false,
  syncError: null,
  activityLog: () => [],
})

function formatBytes(value: number | null | undefined): string | null {
  if (value === null || value === undefined || !Number.isFinite(value)) return null
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(2)} MB`
}

function relativeMinutes(value?: string | null): string | null {
  if (!value) return null
  const diffMs = Date.now() - new Date(value).getTime()
  if (!Number.isFinite(diffMs) || diffMs < 0) return null
  const minutes = Math.max(0, Math.floor(diffMs / 60000))
  return String(minutes)
}

const { isOnline } = useOnlineStatus()
const { t, locale } = useI18n()

function formatTimestamp(value?: string | null) {
  if (!value) return '—'
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleString(localeCode, {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const hasStaleData = computed(() => {
  if (!props.lastSync) return false
  return Date.now() - new Date(props.lastSync).getTime() > 24 * 60 * 60 * 1000
})

const healthState = computed<'healthy' | 'warning' | 'degraded' | 'offline'>(() => {
  if (!isOnline.value) return 'offline'
  if (props.failedCount > 0 || props.syncError) return 'degraded'
  if (props.conflictCount > 0 || props.pendingCount > 0 || hasStaleData.value) return 'warning'
  return 'healthy'
})

const indicatorColor = computed(() => {
  if (healthState.value === 'degraded') return 'negative'
  if (healthState.value === 'warning') return 'warning'
  return healthState.value === 'healthy' ? 'positive' : 'grey-6'
})

const indicatorIcon = computed(() => {
  if (healthState.value === 'degraded') return 'sync_problem'
  if (healthState.value === 'warning') return 'warning'
  return healthState.value === 'healthy' ? 'cloud_done' : 'cloud_off'
})

const healthLabel = computed(() => {
  if (healthState.value === 'degraded') return t('settings.healthDegraded')
  if (healthState.value === 'warning') return t('settings.healthAttention')
  if (healthState.value === 'offline') return t('settings.healthOffline')
  return t('settings.healthHealthy')
})

const recentActivity = computed(() => props.activityLog.slice(0, 3))

const lastSizeLabel = computed(() => formatBytes(props.lastSyncBytes))
const lastSyncMinutesAgo = computed(() => relativeMinutes(props.lastSync))
const noChangesLabel = computed(() => {
  if (!(props.lastSyncWasDelta && props.lastSyncWasEmpty)) return null
  const minutes = lastSyncMinutesAgo.value
  return minutes === null
    ? t('sync.noChanges')
    : t('sync.noChangesSince', { minutes })
})
</script>

<template>
  <div class="row items-center no-wrap q-gutter-x-xs">
    <q-icon
      :name="indicatorIcon"
      :color="indicatorColor"
      size="20px"
    />
    <span class="text-caption" :class="indicatorColor === 'positive' ? 'text-positive' : indicatorColor === 'negative' ? 'text-negative' : indicatorColor === 'grey-6' ? 'text-grey-5' : 'text-warning'">
      {{ healthState === 'healthy' ? t('sync.online') : healthLabel }}
    </span>
    <q-badge v-if="props.pendingCount > 0" color="warning" :label="props.pendingCount" class="q-ml-xs" />
    <q-tooltip class="bg-white text-dark shadow-4">
      <div class="column q-gutter-y-xs" style="min-width: 240px;">
        <div class="text-subtitle2 text-weight-medium">
          {{ t('settings.syncHealth') }}: {{ healthLabel }}
        </div>
        <div>{{ t('sync.lastSync') }}: {{ formatTimestamp(props.lastSync) }}</div>
        <div>{{ t('settings.lastAttempt') }}: {{ formatTimestamp(props.lastSyncAttempt) }}</div>
        <div v-if="lastSizeLabel">{{ t('sync.lastSize') }}: {{ lastSizeLabel }}<span v-if="props.lastSyncWasDelta"> · {{ t('sync.delta') }}</span></div>
        <div v-if="noChangesLabel" class="text-positive">{{ noChangesLabel }}</div>
        <div v-if="props.pendingCount > 0">{{ t('sync.pendingChanges') }}: {{ props.pendingCount }}</div>
        <div v-if="props.conflictCount > 0">{{ t('sync.conflicts') }}: {{ props.conflictCount }}</div>
        <div v-if="props.failedCount > 0">{{ t('sync.failed') }}: {{ props.failedCount }}</div>
        <div v-if="props.syncError" class="text-negative">{{ props.syncError }}</div>
        <div v-if="recentActivity.length" class="q-mt-xs">
          <div class="text-caption text-grey-7">{{ t('settings.recentActivity') }}</div>
          <div
            v-for="entry in recentActivity"
            :key="entry.id"
            class="text-caption q-mt-xs"
          >
            {{ formatTimestamp(entry.created_at) }} · {{ entry.detail || entry.event }}
          </div>
        </div>
      </div>
    </q-tooltip>
  </div>
</template>
