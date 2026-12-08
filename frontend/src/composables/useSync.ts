import { computed, onMounted, onUnmounted, watch } from 'vue'

import { useOfflineStore } from '@/stores/offline'
import { useOnlineStatus } from './useOnlineStatus'

/**
 * Composable that handles automatic sync when connection is restored.
 * Mount this in the root layout so it runs for the entire session.
 */
export function useSync() {
  const offlineStore = useOfflineStore()
  const { isOnline } = useOnlineStatus()
  let syncInterval: ReturnType<typeof setInterval> | null = null
  let statusInterval: ReturnType<typeof setInterval> | null = null

  const hasSyncIssues = computed(() =>
    offlineStore.conflictCount > 0 || offlineStore.failedCount > 0,
  )

  const hasStaleData = computed(() => {
    if (!offlineStore.lastSync) return false
    const ageMs = Date.now() - new Date(offlineStore.lastSync).getTime()
    return ageMs > 24 * 60 * 60 * 1000
  })

  const syncSummary = computed(() => ({
    pendingCount: offlineStore.pendingCount,
    conflictCount: offlineStore.conflictCount,
    failedCount: offlineStore.failedCount,
    hasStaleData: hasStaleData.value,
  }))

  async function runAutoSync(force = false) {
    if (!isOnline.value || offlineStore.syncing) {
      return
    }

    try {
      if (force || offlineStore.pendingCount > 0 || hasStaleData.value || !offlineStore.lastSync) {
        await offlineStore.doFullSync()
      } else {
        await offlineStore.refreshStatus()
      }
    } catch {
      // Silent fail — the next interval or manual sync can retry.
    }
  }

  watch(isOnline, async (online, wasOnline) => {
    if (online && !wasOnline) {
      await runAutoSync(true)
    }
  })

  onMounted(async () => {
    await offlineStore.refreshStatus()
    await runAutoSync(!offlineStore.lastSync || hasStaleData.value)

    syncInterval = setInterval(() => {
      void runAutoSync()
    }, 5 * 60 * 1000)

    statusInterval = setInterval(() => {
      void offlineStore.refreshStatus()
    }, 60 * 1000)
  })

  onUnmounted(() => {
    if (syncInterval) clearInterval(syncInterval)
    if (statusInterval) clearInterval(statusInterval)
  })

  return {
    isOnline,
    offlineStore,
    syncSummary,
    hasSyncIssues,
    hasStaleData,
  }
}
