<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import AIAssistant from '@/components/ai/AIAssistant.vue'
import QrScanner from '@/components/common/QrScanner.vue'
import SyncIndicator from '@/components/common/SyncIndicator.vue'
import equipmentApi from '@/api/equipment'
import apiClient, { setStoredTokens } from '@/api/client'
import { useSync } from '@/composables/useSync'
import { useAuthStore } from '@/stores/auth'
import { isModuleEnabled, type ModuleKey } from '@/config/industryProfiles'
import type { UserRole } from '@/types/auth'

interface AdminCompanyNav { id: string; code: string; name: string }

const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const isPlatformAdmin = computed(() => authStore.userRole === 'PLATFORM_ADMIN')

function isNavActive(itemPath: string): boolean {
  if (route.path === itemPath) return true
  if (!route.path.startsWith(itemPath + '/')) return false
  // A deeper sibling (e.g. /reports/failure-modes vs /reports) should own
  // the highlight — otherwise the parent item lights up alongside the child.
  const hasMoreSpecific = TENANT_NAV.some(
    other =>
      other.to !== itemPath
      && other.to.startsWith(itemPath + '/')
      && (route.path === other.to || route.path.startsWith(other.to + '/')),
  )
  return !hasMoreSpecific
}
const { isOnline, offlineStore, syncSummary, hasSyncIssues, hasStaleData } = useSync()
const leftDrawerOpen = ref(true)
const qrScannerOpen = ref(false)
const syncIssueCount = computed(() => syncSummary.value.conflictCount + syncSummary.value.failedCount)
const adminCompanies = ref<AdminCompanyNav[]>([])

async function loadAdminCompanies() {
  if (!isPlatformAdmin.value) return
  try {
    const { data } = await apiClient.get<any>('/admin/companies/', { params: { page_size: 200 } })
    const list = Array.isArray(data) ? data : (data.results || [])
    adminCompanies.value = list
  } catch {
    adminCompanies.value = []
  }
}

watch(() => authStore.userRole, (role) => {
  if (role === 'PLATFORM_ADMIN') void loadAdminCompanies()
}, { immediate: true })

// Refresh the company list whenever we return to the admin landing
// (e.g. after creating a new tenant from the wizard).
watch(() => route.name, (name) => {
  if (isPlatformAdmin.value && (name === 'admin' || name === 'admin-tenant')) {
    void loadAdminCompanies()
  }
})

const impersonationTarget = computed(() => {
  const stored = sessionStorage.getItem('impersonation_target')
  return stored ? (JSON.parse(stored) as { username: string; full_name: string; role: string }) : null
})

async function exitImpersonation() {
  const adminAccess = sessionStorage.getItem('impersonation_admin_access')
  const adminRefresh = sessionStorage.getItem('impersonation_admin_refresh')
  if (adminAccess && adminRefresh) {
    setStoredTokens(adminAccess, adminRefresh)
    sessionStorage.removeItem('impersonation_admin_access')
    sessionStorage.removeItem('impersonation_admin_refresh')
    sessionStorage.removeItem('impersonation_target')
    await authStore.fetchUser()
    $q.notify({ type: 'positive', message: 'Volviste al perfil admin' })
    void router.push({ name: 'admin' })
  }
}

async function handleQrDecoded(code: string) {
  const cleaned = code.trim()
  if (!cleaned) return
  try {
    const { data } = await equipmentApi.byQr(cleaned)
    $q.notify({ type: 'positive', message: `${(data as any).code}` })
    void router.push({ name: 'equipment-detail', params: { id: (data as any).id } })
  } catch {
    $q.notify({ type: 'negative', message: `No se encontró equipo con QR "${cleaned}"` })
  }
}

async function handleSync() {
  try {
    await offlineStore.doFullSync()
    $q.notify({ type: 'positive', message: t('sync.syncCompleted') })
  } catch {
    $q.notify({ type: 'negative', message: offlineStore.syncError || t('sync.syncError') })
  }
}

// Operational items — not applicable to PLATFORM_ADMIN because they require
// a company context (tenant data). Admin only sees the platform hub.
// Items con `module` se ocultan según el `industry_profile` de la company
// (ver frontend/src/config/industryProfiles.ts). Items sin `module` son
// "core" — siempre visibles si el rol lo permite.
type NavItem = {
  icon: string
  label: string
  to: string
  roles: readonly string[] | null
  module?: ModuleKey
}

const TENANT_NAV: readonly NavItem[] = [
  { icon: 'dashboard', label: 'nav.dashboard', to: '/dashboard', roles: null },
  { icon: 'precision_manufacturing', label: 'nav.equipment', to: '/equipment', roles: null },
  { icon: 'assignment', label: 'nav.workOrders', to: '/work-orders', roles: null },
  { icon: 'checklist', label: 'nav.procedures', to: '/maintenance/procedures', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'], module: 'procedures' },
  { icon: 'event_repeat', label: 'nav.plans', to: '/maintenance/plans', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'], module: 'plans' },
  { icon: 'calendar_view_week', label: 'nav.planning', to: '/planning', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER', 'TECHNICIAN'] },
  { icon: 'error_outline', label: 'nav.taxonomy', to: '/maintenance/taxonomy', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'], module: 'taxonomy' },
  { icon: 'water_drop', label: 'nav.lubrication', to: '/lubrication', roles: null, module: 'lubrication' },
  { icon: 'monitor_heart', label: 'nav.predictive', to: '/predictive', roles: null, module: 'predictive' },
  { icon: 'event_busy', label: 'nav.shutdowns', to: '/shutdowns', roles: ['SUPERINTENDENT', 'SUPERVISOR'], module: 'shutdowns' },
  { icon: 'inventory_2', label: 'nav.inventory', to: '/inventory', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'], module: 'inventory' },
  { icon: 'bar_chart', label: 'nav.reports', to: '/reports', roles: ['SUPERINTENDENT', 'SUPERVISOR'], module: 'reports' },
  { icon: 'troubleshoot', label: 'nav.failureModesReport', to: '/reports/failure-modes', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'], module: 'reports' },
  { icon: 'history_edu', label: 'nav.historyChecklist', to: '/history/checklist-responses', roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] },
  { icon: 'people', label: 'nav.team', to: '/team', roles: ['SUPERINTENDENT'] },
  { icon: 'schedule', label: 'nav.shifts', to: '/shifts', roles: ['SUPERINTENDENT'] },
  { icon: 'groups', label: 'nav.crew', to: '/crew', roles: ['SUPERINTENDENT', 'PLANNER'] },
  { icon: 'settings', label: 'nav.settings', to: '/settings', roles: null },
]

// Admin navigation — platform-level only, no tenant data.
const ADMIN_NAV = [
  { icon: 'admin_panel_settings', label: 'nav.admin', to: '/admin' },
] as const

const navItems = computed(() => {
  if (authStore.userRole === 'PLATFORM_ADMIN') {
    return ADMIN_NAV.map(item => ({ ...item, roles: null as readonly string[] | null }))
  }
  const profile = authStore.user?.company_industry_profile as string | undefined
  return TENANT_NAV.filter(item => {
    // 1) Filtro por rol — chequea contra effective_roles (rol primario +
    //    UserRoleMembership activos), no solo el rol primario, así un
    //    SUPERVISOR con grant PLANNER ve los ítems de PLANNER en el sidebar.
    if (item.roles && !authStore.hasRole(...(item.roles as UserRole[]))) return false
    // 2) Filtro por module habilitado para el industry_profile de la company.
    if (item.module && !isModuleEnabled(profile, item.module)) return false
    return true
  })
})

const roleDisplay = computed(() => {
  const translated = t(`roles.${authStore.userRole}`)
  return translated.startsWith('roles.') ? authStore.userRole : translated
})

function setLocale(nextLocale: 'es' | 'en' | 'pt') {
  locale.value = nextLocale
  window.localStorage.setItem('locale', nextLocale)
}

async function handleLogout() {
  try {
    await authStore.logout()
  } finally {
    // Clear any role-dependent state before navigation so the guard sees
    // isAuthenticated = false and doesn't bounce us back to /admin.
    await router.push({ name: 'login' })
  }
}
</script>

<template>
  <q-layout view="hHh LpR fFf">
    <q-header elevated class="bg-primary-dark" style="background-color: #0D47A1;">
      <q-toolbar>
        <q-btn flat dense round icon="menu" @click="leftDrawerOpen = !leftDrawerOpen" />
        <q-toolbar-title class="text-weight-bold">
          {{ t('app.name') }}
        </q-toolbar-title>
        <q-space />

        <q-btn
          v-if="!isPlatformAdmin"
          flat dense round icon="qr_code_scanner"
          class="q-mr-xs"
          @click="qrScannerOpen = true"
        >
          <q-tooltip>Escanear QR de equipo</q-tooltip>
        </q-btn>

        <SyncIndicator
          v-if="!isPlatformAdmin"
          :pending-count="offlineStore.pendingCount"
          :conflict-count="offlineStore.conflictCount"
          :failed-count="offlineStore.failedCount"
          :last-sync="offlineStore.lastSync"
          :last-sync-attempt="offlineStore.lastSyncAttempt"
          :last-sync-bytes="offlineStore.lastSyncBytes"
          :last-sync-was-delta="offlineStore.lastSyncWasDelta"
          :last-sync-was-empty="offlineStore.lastSyncWasEmpty"
          :sync-error="offlineStore.syncError"
          :activity-log="offlineStore.activityLog"
          class="q-mr-xs"
        />
        <q-btn
          v-if="!isPlatformAdmin"
          flat dense round
          icon="sync"
          :loading="offlineStore.syncing"
          @click="handleSync"
          class="q-mr-sm"
        >
          <q-badge
            v-if="syncIssueCount || hasStaleData"
            floating
            rounded
            :color="hasSyncIssues ? 'negative' : 'warning'"
          >
            {{ syncIssueCount || '!' }}
          </q-badge>
          <q-tooltip>
            <div>{{ t('sync.syncNow') }}</div>
            <div v-if="syncSummary.conflictCount">{{ t('sync.conflicts') }}: {{ syncSummary.conflictCount }}</div>
            <div v-if="syncSummary.failedCount">{{ t('sync.failed') }}: {{ syncSummary.failedCount }}</div>
            <div v-if="hasStaleData">{{ t('sync.staleData') }}</div>
          </q-tooltip>
        </q-btn>

        <q-btn flat round icon="translate" class="q-mr-sm">
          <q-menu>
            <q-list dense>
              <q-item clickable v-close-popup @click="setLocale('es')">
                <q-item-section>Español</q-item-section>
              </q-item>
              <q-item clickable v-close-popup @click="setLocale('en')">
                <q-item-section>English</q-item-section>
              </q-item>
              <q-item clickable v-close-popup @click="setLocale('pt')">
                <q-item-section>Português</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </q-btn>

        <q-btn flat round icon="person">
          <q-menu>
            <q-list style="min-width: 200px;">
              <q-item>
                <q-item-section avatar>
                  <q-avatar color="primary" text-color="white" size="36px">
                    {{ authStore.user?.first_name?.[0] || 'U' }}
                  </q-avatar>
                </q-item-section>
                <q-item-section>
                  <q-item-label class="text-weight-medium">
                    {{ authStore.user?.first_name }} {{ authStore.user?.last_name }}
                  </q-item-label>
                  <q-item-label caption>{{ roleDisplay }}</q-item-label>
                </q-item-section>
              </q-item>
              <q-separator />
              <q-item clickable v-close-popup @click="handleLogout" style="min-height: 48px;">
                <q-item-section avatar><q-icon name="logout" color="negative" /></q-item-section>
                <q-item-section>{{ t('auth.logout') }}</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </q-btn>
      </q-toolbar>
    </q-header>

    <q-drawer v-model="leftDrawerOpen" show-if-above bordered class="bg-white">
      <q-list>
        <q-item-label header class="q-pb-md">
          <div class="text-weight-bold text-primary">{{ t('app.subtitle') }}</div>
          <div class="text-caption text-grey-6 q-mt-xs">
            <template v-if="isPlatformAdmin">Panel de plataforma</template>
            <template v-else>
              {{ authStore.user?.division_name || authStore.user?.company_name || '' }}
            </template>
          </div>
        </q-item-label>

        <!-- Regular tenant navigation -->
        <template v-if="!isPlatformAdmin">
          <q-item
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            :active="isNavActive(item.to)"
            clickable
            v-ripple
            active-class="text-primary bg-blue-1 text-weight-medium"
            style="min-height: 48px;"
          >
            <q-item-section avatar>
              <q-icon :name="item.icon" />
            </q-item-section>
            <q-item-section>{{ t(item.label) }}</q-item-section>
          </q-item>
        </template>

        <!-- PLATFORM_ADMIN sidebar -->
        <template v-else>
          <q-item
            :to="{ name: 'admin' }"
            :active="route.name === 'admin'"
            clickable v-ripple
            active-class="text-primary bg-blue-1 text-weight-medium"
            style="min-height: 48px;"
          >
            <q-item-section avatar><q-icon name="insights" /></q-item-section>
            <q-item-section>Resumen</q-item-section>
          </q-item>

          <q-item
            :to="{ name: 'admin-tenant-new' }"
            :active="route.name === 'admin-tenant-new'"
            clickable v-ripple
            active-class="text-primary bg-blue-1 text-weight-medium"
            style="min-height: 48px;"
          >
            <q-item-section avatar><q-icon name="add_business" color="primary" /></q-item-section>
            <q-item-section>
              <q-item-label class="text-primary">Nuevo cliente</q-item-label>
            </q-item-section>
          </q-item>

          <q-item
            :to="{ name: 'admin-units-of-measure' }"
            :active="route.name === 'admin-units-of-measure'"
            clickable v-ripple
            active-class="text-primary bg-blue-1 text-weight-medium"
            style="min-height: 48px;"
          >
            <q-item-section avatar><q-icon name="straighten" /></q-item-section>
            <q-item-section>{{ t('settings.uom.title') }}</q-item-section>
          </q-item>

          <q-separator spaced />
          <q-item-label header class="text-grey-7">
            Empresas ({{ adminCompanies.length }})
          </q-item-label>

          <q-item
            v-for="company in adminCompanies"
            :key="company.id"
            :to="{ name: 'admin-tenant', params: { id: company.id } }"
            :active="route.name === 'admin-tenant' && route.params.id === company.id"
            clickable v-ripple
            active-class="text-primary bg-blue-1 text-weight-medium"
            style="min-height: 40px;"
          >
            <q-item-section avatar>
              <q-icon name="business" />
            </q-item-section>
            <q-item-section>
              <q-item-label>{{ company.code }}</q-item-label>
              <q-item-label caption lines="1">{{ company.name }}</q-item-label>
            </q-item-section>
          </q-item>

          <q-item v-if="!adminCompanies.length">
            <q-item-section class="text-grey-6 text-caption">
              Sin empresas. Crea la primera con "Nuevo cliente".
            </q-item-section>
          </q-item>
        </template>
      </q-list>
    </q-drawer>

    <q-page-container>
      <q-banner
        v-if="impersonationTarget"
        class="bg-deep-orange text-white text-center"
        dense
      >
        <template #avatar>
          <q-icon name="visibility" />
        </template>
        Estás viendo la plataforma como
        <strong>{{ impersonationTarget.full_name || impersonationTarget.username }}</strong>
        ({{ impersonationTarget.role }}). Todas tus acciones quedan auditadas.
        <template #action>
          <q-btn flat dense no-caps icon="logout" label="Volver a admin" @click="exitImpersonation" />
        </template>
      </q-banner>
      <q-page padding>
        <slot />
      </q-page>
    </q-page-container>

    <!-- AI Assistant FAB + Chat -->
    <AIAssistant v-if="!isPlatformAdmin" />

    <!-- QR Scanner dialog -->
    <QrScanner v-model="qrScannerOpen" @decoded="handleQrDecoded" />
  </q-layout>
</template>
