import { useI18n } from 'vue-i18n'

import type { WorkOrder } from '@/types/domain'

type SyncStatus = WorkOrder['offline_sync_status']

export function useSyncStatus() {
  const { t } = useI18n()

  function getSyncColor(status?: SyncStatus) {
    if (status === 'CONFLICT') return 'orange'
    if (status === 'FAILED') return 'negative'
    return 'warning'
  }

  function getSyncLabel(status?: SyncStatus) {
    if (status === 'CONFLICT') return t('sync.conflicts')
    if (status === 'FAILED') return t('sync.failed')
    return t('sync.pendingChanges')
  }

  return {
    getSyncColor,
    getSyncLabel,
  }
}
