import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import notificationsApi, { type AppNotification } from '@/api/notifications'
import { useNotificationsStore } from '@/stores/notifications'

vi.mock('@/api/notifications', () => ({
  default: {
    list: vi.fn(),
    markRead: vi.fn(),
    markAllRead: vi.fn(),
  },
}))

const mocked = vi.mocked(notificationsApi, true)

function buildNotification(overrides: Partial<AppNotification> = {}): AppNotification {
  return {
    id: 'n-1',
    kind: 'WO_ASSIGNED',
    title: 'OT asignada',
    body: '',
    link: '/work-orders/1/',
    is_read: false,
    created_at: '2026-04-29T10:00:00Z',
    read_at: null,
    related_work_order_id: 'wo-1',
    related_proposal_id: null,
    ...overrides,
  }
}

describe('useNotificationsStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('fetchList populates items and unreadCount', async () => {
    mocked.list.mockResolvedValue({
      data: { results: [buildNotification(), buildNotification({ id: 'n-2' })],
              unread_count: 2 },
    } as never)
    const store = useNotificationsStore()
    await store.fetchList()
    expect(store.items).toHaveLength(2)
    expect(store.unreadCount).toBe(2)
  })

  it('markRead decrements unreadCount and updates item', async () => {
    const store = useNotificationsStore()
    store.items = [buildNotification(), buildNotification({ id: 'n-2' })]
    store.unreadCount = 2
    mocked.markRead.mockResolvedValue({
      data: buildNotification({ id: 'n-1', is_read: true,
                                 read_at: '2026-04-29T10:30:00Z' }),
    } as never)
    await store.markRead('n-1')
    expect(store.unreadCount).toBe(1)
    expect(store.items[0].is_read).toBe(true)
  })

  it('markAllRead zeroes unreadCount and flips items', async () => {
    const store = useNotificationsStore()
    store.items = [buildNotification(), buildNotification({ id: 'n-2' })]
    store.unreadCount = 2
    mocked.markAllRead.mockResolvedValue({ data: { updated: 2 } } as never)
    await store.markAllRead()
    expect(store.unreadCount).toBe(0)
    expect(store.items.every(n => n.is_read)).toBe(true)
  })

  it('startPolling/stopPolling toggles the flag without throwing', () => {
    vi.useFakeTimers()
    const store = useNotificationsStore()
    mocked.list.mockResolvedValue({
      data: { results: [], unread_count: 0 },
    } as never)
    store.startPolling()
    expect(store.polling).toBe(true)
    vi.advanceTimersByTime(30_000)
    store.stopPolling()
    expect(store.polling).toBe(false)
    vi.useRealTimers()
  })
})
