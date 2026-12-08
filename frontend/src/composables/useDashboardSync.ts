import { useQuasar } from 'quasar'
import { computed, onMounted, onUnmounted, ref, watch, type Ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { useOnlineStatus } from '@/composables/useOnlineStatus'
import { SYNC_STATUS_EVENT_NAME } from '@/offline/syncEngine'
import { useOfflineStore } from '@/stores/offline'
import { useWorkOrderStore } from '@/stores/workOrders'

type UseDashboardSyncOptions = {
  usingOfflineData: Ref<boolean>
  lastLoadedAt: Ref<string | null>
  reload: () => Promise<unknown>
}

type SyncStatusEventDetail = {
  type?: string
}

export function useDashboardSync({ usingOfflineData, lastLoadedAt, reload }: UseDashboardSyncOptions) {
  const { t, locale } = useI18n()
  const $q = useQuasar()
  const router = useRouter()
  const { isOnline } = useOnlineStatus()
  const offlineStore = useOfflineStore()
  const workOrderStore = useWorkOrderStore()
  const syncInProgress = ref(false)

  function formatDateTime(value?: string | null) {
    if (!value) return '—'
    const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
    return new Date(value).toLocaleString(localeCode, {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    })
  }

  const staleSnapshot = computed(() => usingOfflineData.value || (!isOnline.value && Boolean(lastLoadedAt.value)))
  const hasSyncIssues = computed(() => offlineStore.conflictCount > 0 || offlineStore.failedCount > 0)
  const showSyncBanner = computed(() => staleSnapshot.value || workOrderStore.pendingSyncCount > 0 || hasSyncIssues.value)
  const syncBannerColor = computed(() => hasSyncIssues.value ? 'bg-red-1 text-negative' : 'bg-orange-1 text-orange-10')
  const syncBannerIcon = computed(() => hasSyncIssues.value ? 'sync_problem' : 'cloud_off')
  const syncBannerMessage = computed(() => {
    if (hasSyncIssues.value) return t('sync.syncError')
    if (staleSnapshot.value) return t('sync.staleData')
    if (usingOfflineData.value || !isOnline.value) return t('dashboard.offlineSnapshot')
    return t('sync.pendingChanges')
  })
  const syncBannerCaption = computed(() => {
    const parts: string[] = []
    const referenceSyncTime = offlineStore.lastSync || lastLoadedAt.value

    if (referenceSyncTime) {
      parts.push(`${t('sync.lastSync')}: ${formatDateTime(referenceSyncTime)}`)
    }
    if (workOrderStore.pendingSyncCount > 0) {
      parts.push(`${workOrderStore.pendingSyncCount} ${t('dashboard.pendingSyncNotice')}`)
    }
    if (offlineStore.conflictCount > 0) {
      parts.push(`${offlineStore.conflictCount} ${t('sync.conflicts')}`)
    }
    if (offlineStore.failedCount > 0) {
      parts.push(`${offlineStore.failedCount} ${t('sync.failed')}`)
    }

    return parts.join(' · ')
  })
  const loadSummary = computed(() => {
    const parts: string[] = []
    const referenceSyncTime = offlineStore.lastSync || lastLoadedAt.value

    if (referenceSyncTime) {
      parts.push(`${t('sync.lastSync')}: ${formatDateTime(referenceSyncTime)}`)
    }

    parts.push(staleSnapshot.value ? t('sync.staleData') : (usingOfflineData.value ? t('dashboard.offlineSnapshot') : t('sync.online')))
    return parts.join(' · ')
  })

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
      await reload()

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

  async function refreshStatus() {
    await offlineStore.refreshStatus()
  }

  async function handleSyncEvent(event: Event) {
    const detail = (event as CustomEvent<SyncStatusEventDetail>).detail || {}
    if (!['item-synced', 'item-sync-issue', 'sync-completed', 'sync-failed', 'download-completed'].includes(String(detail.type || ''))) {
      return
    }

    await refreshStatus()

    if (['sync-completed', 'download-completed', 'item-sync-issue'].includes(String(detail.type || ''))) {
      await reload()
    }
  }

  watch(isOnline, (online, previous) => {
    if (online && !previous && (usingOfflineData.value || workOrderStore.pendingSyncCount > 0 || hasSyncIssues.value)) {
      void reload()
    }
  })

  onMounted(() => {
    void refreshStatus()
    if (typeof window !== 'undefined') {
      window.addEventListener(SYNC_STATUS_EVENT_NAME, handleSyncEvent)
    }
  })

  onUnmounted(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener(SYNC_STATUS_EVENT_NAME, handleSyncEvent)
    }
  })

  return {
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
  }
}
