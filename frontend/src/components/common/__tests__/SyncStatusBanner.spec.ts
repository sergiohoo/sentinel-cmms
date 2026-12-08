import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SyncStatusBanner from '../SyncStatusBanner.vue'

describe('SyncStatusBanner', () => {
  it('renders the sync message and caption', () => {
    const wrapper = mount(SyncStatusBanner, {
      props: {
        colorClass: 'bg-orange-1 text-orange-10',
        icon: 'cloud_off',
        message: 'Pending changes',
        caption: 'Last sync: today',
      },
    })

    expect(wrapper.text()).toContain('Pending changes')
    expect(wrapper.text()).toContain('Last sync: today')
  })

  it('emits actions when the visible buttons are clicked', async () => {
    const wrapper = mount(SyncStatusBanner, {
      props: {
        colorClass: 'bg-red-1 text-negative',
        icon: 'sync_problem',
        message: 'Sync error',
        showSyncAction: true,
        showIssuesAction: true,
        showRefreshAction: true,
        syncLabel: 'Sync now',
        issuesLabel: 'Review issues',
      },
    })

    const buttons = wrapper.findAll('button')
    expect(buttons).toHaveLength(3)

    await buttons[0].trigger('click')
    await buttons[1].trigger('click')
    await buttons[2].trigger('click')

    expect(wrapper.emitted('sync')).toHaveLength(1)
    expect(wrapper.emitted('issues')).toHaveLength(1)
    expect(wrapper.emitted('refresh')).toHaveLength(1)
  })
})
