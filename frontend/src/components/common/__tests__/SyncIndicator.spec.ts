import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import type { SyncActivityRecord } from '@/types/offline'

import SyncIndicator from '../SyncIndicator.vue'

vi.mock('@/composables/useOnlineStatus', () => ({
  useOnlineStatus: () => ({
    isOnline: ref(true),
  }),
}))

describe('SyncIndicator', () => {
  it('surfaces attention state details when there are pending changes', () => {
    const activityLog: SyncActivityRecord[] = [
      {
        id: '1',
        created_at: '2026-04-09T10:05:00.000Z',
        level: 'warning',
        event: 'queued',
        detail: 'Queue refreshed',
      },
    ]

    const wrapper = mount(SyncIndicator, {
      props: {
        pendingCount: 2,
        lastSync: '2026-04-09T10:00:00.000Z',
        lastSyncAttempt: '2026-04-09T10:05:00.000Z',
        activityLog,
      },
    })

    expect(wrapper.text()).toContain('Needs attention')
    expect(wrapper.text()).toContain('Sync health')
    expect(wrapper.text()).toContain('Last attempt')
    expect(wrapper.text()).toContain('Queue refreshed')
  })

  it('shows a degraded state when a sync error exists', () => {
    const wrapper = mount(SyncIndicator, {
      props: {
        failedCount: 1,
        syncError: 'Network timeout',
      },
    })

    expect(wrapper.text()).toContain('Degraded')
    expect(wrapper.text()).toContain('Network timeout')
  })

  it('surfaces the size and delta tag of the last download', () => {
    const wrapper = mount(SyncIndicator, {
      props: {
        lastSync: new Date().toISOString(),
        lastSyncAttempt: new Date().toISOString(),
        lastSyncBytes: 42 * 1024,
        lastSyncWasDelta: true,
      },
    })

    expect(wrapper.text()).toContain('Downloaded')
    expect(wrapper.text()).toContain('42.0 KB')
    expect(wrapper.text()).toContain('incremental')
  })

  it('announces a no-change incremental sync explicitly', () => {
    const wrapper = mount(SyncIndicator, {
      props: {
        lastSync: new Date().toISOString(),
        lastSyncAttempt: new Date().toISOString(),
        lastSyncBytes: 512,
        lastSyncWasDelta: true,
        lastSyncWasEmpty: true,
      },
    })

    expect(wrapper.text()).toContain('No changes')
  })
})
