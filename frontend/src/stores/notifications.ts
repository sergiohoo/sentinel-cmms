import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import notificationsApi, { type AppNotification } from '@/api/notifications'

const POLL_INTERVAL_MS = 30_000

export const useNotificationsStore = defineStore('notifications', () => {
  const items = ref<AppNotification[]>([])
  const unreadCount = ref(0)
  const loading = ref(false)
  const polling = ref(false)
  let pollTimer: ReturnType<typeof setInterval> | null = null

  const unreadItems = computed(() => items.value.filter(n => !n.is_read))

  async function fetchList(opts: { unreadOnly?: boolean; limit?: number } = {}) {
    loading.value = true
    try {
      const { data } = await notificationsApi.list({
        unread: opts.unreadOnly,
        limit: opts.limit,
      })
      items.value = data.results
      unreadCount.value = data.unread_count
      return data
    } finally {
      loading.value = false
    }
  }

  async function markRead(id: string) {
    const { data } = await notificationsApi.markRead(id)
    const idx = items.value.findIndex(n => n.id === id)
    if (idx >= 0) items.value[idx] = data
    if (data.is_read && unreadCount.value > 0) {
      unreadCount.value -= 1
    }
    return data
  }

  async function markAllRead() {
    const { data } = await notificationsApi.markAllRead()
    items.value = items.value.map(n => (
      n.is_read ? n : { ...n, is_read: true, read_at: new Date().toISOString() }
    ))
    unreadCount.value = 0
    return data
  }

  function startPolling() {
    if (polling.value) return
    polling.value = true
    pollTimer = setInterval(() => {
      fetchList().catch(() => undefined)
    }, POLL_INTERVAL_MS)
  }

  function stopPolling() {
    polling.value = false
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  return {
    items,
    unreadCount,
    unreadItems,
    loading,
    polling,
    fetchList,
    markRead,
    markAllRead,
    startPolling,
    stopPolling,
  }
})
