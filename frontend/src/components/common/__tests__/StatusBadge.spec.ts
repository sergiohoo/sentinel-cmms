import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import StatusBadge from '../StatusBadge.vue'

describe('StatusBadge', () => {
  it('shows the translated label and mapped color for known statuses', () => {
    const wrapper = mount(StatusBadge, {
      props: {
        status: 'IN_PROGRESS',
      },
    })

    expect(wrapper.text()).toContain('In Progress')
    expect(wrapper.find('.q-badge-stub').attributes('data-color')).toBe('primary')
  })

  it('humanizes unknown values as a fallback', () => {
    const wrapper = mount(StatusBadge, {
      props: {
        status: 'CUSTOM_STATE',
        type: 'status',
      },
    })

    expect(wrapper.text()).toContain('Custom State')
    expect(wrapper.find('.q-badge-stub').attributes('data-color')).toBe('grey')
  })
})
