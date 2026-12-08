import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import PlatformShowcase from '../PlatformShowcase.vue'

describe('PlatformShowcase', () => {
  it('renders the commercial demo highlights', () => {
    const wrapper = mount(PlatformShowcase)

    expect(wrapper.text()).toContain('Demo-ready industrial maintenance')
    expect(wrapper.text()).toContain('Offline-first execution')
    expect(wrapper.text()).toContain('Traceable work orders')
    expect(wrapper.text()).toContain('Condition-based maintenance')
    expect(wrapper.text()).toContain('Shutdown coordination')
  })

  it('supports compact rendering for dashboard use', () => {
    const wrapper = mount(PlatformShowcase, {
      props: {
        compact: true,
        showHeader: false,
      },
    })

    expect(wrapper.text()).not.toContain('Demo-ready industrial maintenance')
    expect(wrapper.text()).toContain('Offline-first execution')
  })
})
