import { config } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, vi } from 'vitest'

// A fresh active Pinia before every test so components that call a store in
// setup (e.g. useBrandingStore) mount without an explicit plugin. Store unit
// tests that create their own pinia just override this.
beforeEach(() => {
  setActivePinia(createPinia())
})

const translations: Record<string, string> = {
  'app.name': 'Sentinel CMMS',
  'status.IN_PROGRESS': 'In Progress',
  'priority.CRITICAL': 'Critical',
  'sync.online': 'Online',
  'sync.offline': 'Offline',
  'sync.lastSync': 'Last sync',
  'sync.lastSize': 'Downloaded',
  'sync.delta': 'incremental',
  'sync.noChanges': 'No changes since last check',
  'sync.noChangesSince': 'No changes · last check {minutes} min ago',
  'sync.pendingChanges': 'Pending changes',
  'sync.conflicts': 'Conflicts',
  'sync.failed': 'Failed',
  'settings.syncHealth': 'Sync health',
  'settings.lastAttempt': 'Last attempt',
  'settings.recentActivity': 'Recent sync activity',
  'settings.healthHealthy': 'Healthy',
  'settings.healthAttention': 'Needs attention',
  'settings.healthDegraded': 'Degraded',
  'settings.healthOffline': 'Offline',
  'demo.title': 'Demo-ready industrial maintenance',
  'demo.subtitle': 'Run work orders, predictive tasks, lubrication and shutdown planning from one operational platform.',
  'demo.highlights.offline.title': 'Offline-first execution',
  'demo.highlights.offline.caption': 'Field teams keep working with queued sync and conflict visibility.',
  'demo.highlights.workOrders.title': 'Traceable work orders',
  'demo.highlights.workOrders.caption': 'Execution, checklist evidence and controlled status transitions.',
  'demo.highlights.predictive.title': 'Condition-based maintenance',
  'demo.highlights.predictive.caption': 'Predictive routes and lubrication compliance in the same workflow.',
  'demo.highlights.shutdowns.title': 'Shutdown coordination',
  'demo.highlights.shutdowns.caption': 'Cross-functional planning for critical windows and high-impact jobs.',
}

function interpolate(template: string, params?: Record<string, unknown>): string {
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? `{${name}}`))
}

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, unknown>) => interpolate(translations[key] || key, params),
    te: (key: string) => key in translations,
    locale: { value: 'en' },
  }),
}))

config.global.stubs = {
  'q-banner': {
    template: '<section data-testid="q-banner"><slot /></section>',
  },
  'q-card': {
    template: '<section class="q-card-stub"><slot /></section>',
  },
  'q-card-section': {
    template: '<div class="q-card-section-stub"><slot /></div>',
  },
  'q-chip': {
    template: '<span class="q-chip-stub"><slot /></span>',
  },
  'q-icon': {
    props: ['name'],
    template: '<i :data-name="name"><slot /></i>',
  },
  'q-btn': {
    props: ['label', 'icon', 'disable', 'loading'],
    emits: ['click'],
    template: '<button :disabled="disable || loading" @click="$emit(\'click\')">{{ label || icon }}<slot /></button>',
  },
  'q-badge': {
    props: ['label', 'color'],
    template: '<span class="q-badge-stub" :data-color="color"><slot />{{ label }}</span>',
  },
  'q-tooltip': {
    template: '<div class="q-tooltip-stub"><slot /></div>',
  },
}
