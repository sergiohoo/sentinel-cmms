import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/auth/LoginPage.vue'),
    meta: { requiresAuth: false, layout: 'auth' },
  },
  {
    path: '/',
    redirect: '/dashboard',
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/pages/dashboard/DashboardPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/equipment',
    name: 'equipment',
    component: () => import('@/pages/equipment/EquipmentListPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/equipment/new',
    name: 'equipment-new',
    component: () => import('@/pages/equipment/EquipmentFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/equipment/:id',
    name: 'equipment-detail',
    component: () => import('@/pages/equipment/EquipmentDetailPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/equipment/:id/edit',
    name: 'equipment-edit',
    component: () => import('@/pages/equipment/EquipmentFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/work-orders',
    name: 'work-orders',
    component: () => import('@/pages/work-orders/WorkOrderListPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/work-orders/new',
    name: 'work-order-new',
    component: () => import('@/pages/work-orders/WorkOrderFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/work-orders/:id',
    name: 'work-order-detail',
    component: () => import('@/pages/work-orders/WorkOrderDetailPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/work-orders/:id/edit',
    name: 'work-order-edit',
    component: () => import('@/pages/work-orders/WorkOrderFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/work-orders/:id/execute',
    name: 'work-order-execute',
    component: () => import('@/pages/work-orders/WorkOrderExecutePage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/maintenance/procedures',
    name: 'procedure-builder',
    component: () => import('@/pages/maintenance/ProcedureBuilderPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/maintenance/plans',
    name: 'maintenance-plans',
    component: () => import('@/pages/maintenance/MaintenancePlanListPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/maintenance/plans/new',
    name: 'maintenance-plan-new',
    component: () => import('@/pages/maintenance/MaintenancePlanFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/maintenance/plans/:id/edit',
    name: 'maintenance-plan-edit',
    component: () => import('@/pages/maintenance/MaintenancePlanFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/maintenance/taxonomy',
    name: 'failure-taxonomy',
    component: () => import('@/pages/maintenance/FailureTaxonomyPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/inventory',
    name: 'inventory',
    component: () => import('@/pages/inventory/InventoryPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/inventory/spare-parts/new',
    name: 'spare-part-new',
    component: () => import('@/pages/inventory/SparePartFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/inventory/spare-parts/:id/edit',
    name: 'spare-part-edit',
    component: () => import('@/pages/inventory/SparePartFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/lubrication',
    name: 'lubrication',
    component: () => import('@/pages/lubrication/LubricationDashboardPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/lubrication/points/new',
    name: 'lubrication-point-new',
    component: () => import('@/pages/lubrication/LubricationPointFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/lubrication/points/:id/edit',
    name: 'lubrication-point-edit',
    component: () => import('@/pages/lubrication/LubricationPointFormPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/lubrication/routes/builder',
    name: 'lubrication-route-builder',
    component: () => import('@/pages/lubrication/LubricationRouteBuilderPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/lubrication/lubricants',
    name: 'lubricant-catalog',
    component: () => import('@/pages/lubrication/LubricantCatalogPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/lubrication/route/:id',
    name: 'lubrication-route',
    component: () => import('@/pages/lubrication/LubricationRoutePage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/oil-analysis/:id',
    name: 'oil-analysis-detail',
    component: () => import('@/pages/lubrication/OilAnalysisDetailPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/oil-analysis/:id/results',
    name: 'oil-analysis-results',
    component: () => import('@/pages/lubrication/OilAnalysisResultsPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/oil-analysis/trends/:pointId',
    name: 'oil-analysis-trends',
    component: () => import('@/pages/lubrication/OilTrendsPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/predictive',
    name: 'predictive',
    component: () => import('@/pages/predictive/PredictiveDashboardPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/predictive/route/:id',
    name: 'predictive-route',
    component: () => import('@/pages/predictive/PredictiveRoutePage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/predictive/trends/:equipmentId',
    name: 'predictive-trends',
    component: () => import('@/pages/predictive/PredictiveTrendsPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/shutdowns',
    name: 'shutdowns',
    component: () => import('@/pages/shutdowns/ShutdownListPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/shutdowns/new',
    name: 'shutdown-new',
    component: () => import('@/pages/shutdowns/ShutdownPlannerPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/shutdowns/:id',
    name: 'shutdown-detail',
    component: () => import('@/pages/shutdowns/ShutdownDetailPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/shutdowns/:id/edit',
    name: 'shutdown-edit',
    component: () => import('@/pages/shutdowns/ShutdownPlannerPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/reports',
    name: 'reports',
    component: () => import('@/pages/reports/ReportsPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR'] as UserRole[] },
  },
  {
    path: '/reports/failure-modes',
    name: 'reports-failure-modes',
    component: () => import('@/pages/reports/FailureModeReportPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/team',
    name: 'team',
    component: () => import('@/pages/team/TeamManagementPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT'] as UserRole[] },
  },
  {
    path: '/shifts',
    name: 'shifts',
    component: () => import('@/pages/shifts/ShiftListPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT'] as UserRole[] },
  },
  {
    path: '/crew',
    name: 'crew',
    component: () => import('@/pages/crew/CrewManagementPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/history/checklist-responses',
    name: 'history-checklist',
    component: () => import('@/pages/history/ChecklistHistoryPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/pages/settings/SettingsPage.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/settings/integrations/sap',
    name: 'sap-integration',
    component: () => import('@/pages/settings/SapIntegrationPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN'] as UserRole[] },
  },
  {
    path: '/settings/predictive-techniques',
    name: 'settings-predictive-techniques',
    component: () => import('@/pages/settings/PredictiveTechniquesPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/settings/system-categories',
    name: 'settings-system-categories',
    component: () => import('@/pages/settings/SystemCategoriesPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/settings/providers',
    name: 'settings-providers',
    component: () => import('@/pages/settings/ExternalProvidersPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/settings/scada-sources',
    name: 'settings-scada-sources',
    component: () => import('@/pages/settings/ScadaSourcesPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/settings/scada-tags',
    name: 'settings-scada-tags',
    component: () => import('@/pages/settings/ScadaTagsPage.vue'),
    meta: { requiresAuth: true, roles: ['SUPERINTENDENT', 'PLANNER'] as UserRole[] },
  },
  {
    path: '/planning',
    name: 'planning',
    component: () => import('@/pages/planning/PlanningPage.vue'),
    meta: {
      requiresAuth: true,
      roles: ['SUPERINTENDENT', 'PLANNER', 'SUPERVISOR'] as UserRole[],
    },
  },
  {
    path: '/planning/m',
    name: 'planning-mobile',
    component: () => import('@/pages/planning/mobile/MyDayPage.vue'),
    meta: {
      requiresAuth: true,
      roles: ['SUPERINTENDENT', 'PLANNER', 'SUPERVISOR', 'TECHNICIAN'] as UserRole[],
    },
  },
  {
    path: '/admin',
    name: 'admin',
    component: () => import('@/pages/admin/AdminPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN'] as UserRole[] },
  },
  {
    path: '/admin/units-of-measure',
    name: 'admin-units-of-measure',
    component: () => import('@/pages/admin/UnitsOfMeasureAdminPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN'] as UserRole[] },
  },
  {
    path: '/admin/tenants/new',
    name: 'admin-tenant-new',
    component: () => import('@/pages/admin/TenantWizardPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN'] as UserRole[] },
  },
  {
    path: '/admin/tenants/:id',
    name: 'admin-tenant',
    component: () => import('@/pages/admin/TenantViewPage.vue'),
    meta: { requiresAuth: true, roles: ['PLATFORM_ADMIN'] as UserRole[] },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

function landingRouteFor(role: UserRole | null | undefined) {
  return role === 'PLATFORM_ADMIN' ? { name: 'admin' } : { name: 'dashboard' }
}

// Routes that a PLATFORM_ADMIN can never access — they require company context.
const ADMIN_BLOCKED_ROUTES = new Set([
  'dashboard',
  'equipment', 'equipment-detail', 'equipment-new', 'equipment-edit',
  'work-orders', 'work-order-detail', 'work-order-new', 'work-order-edit', 'work-order-execute',
  'procedure-builder',
  'maintenance-plans', 'maintenance-plan-new', 'maintenance-plan-edit',
  'failure-taxonomy',
  'lubrication', 'lubrication-route', 'lubrication-point-new', 'lubrication-point-edit',
  'lubrication-route-builder', 'lubricant-catalog',
  'oil-analysis-detail', 'oil-analysis-results', 'oil-analysis-trends',
  'predictive', 'predictive-route', 'predictive-trends',
  'shutdowns', 'shutdown-detail', 'shutdown-new', 'shutdown-edit',
  'inventory', 'spare-part-new', 'spare-part-edit',
  'reports',
  'reports-failure-modes',
  'settings',
  'settings-predictive-techniques',
  'settings-system-categories',
  'settings-providers',
  'settings-scada-sources',
  'settings-scada-tags',
  'team',
  'shifts',
  'crew',
  'history-checklist',
  'planning',
  'planning-mobile',
])

router.beforeEach(async (to) => {
  const authStore = useAuthStore()

  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    if (to.path === '/dashboard') {
      return { name: 'login' }
    }
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (authStore.isAuthenticated && !authStore.user) {
    await authStore.fetchUser()
  }

  const role = authStore.userRole as UserRole | null

  if (to.name === 'login' && authStore.isAuthenticated) {
    return landingRouteFor(role)
  }

  // PLATFORM_ADMIN has no company context, so tenant pages would 403.
  // Silently redirect any tenant route to the admin hub.
  if (role === 'PLATFORM_ADMIN' && to.name && ADMIN_BLOCKED_ROUTES.has(String(to.name))) {
    return { name: 'admin' }
  }

  // Etapa PLAN routing rules — must run BEFORE the role check, since /planning's
  // allowed roles intentionally exclude TECHNICIAN (they only get the mobile flavor).
  if (to.name === 'planning' && role === 'TECHNICIAN') {
    return { name: 'planning-mobile' }
  }
  if (to.name === 'planning' && typeof window !== 'undefined') {
    const isPhone = window.matchMedia?.('(max-width: 600px)').matches ?? false
    if (isPhone) {
      return { name: 'planning-mobile' }
    }
  }

  const requiredRoles = (to.meta.roles as UserRole[] | undefined) || []
  if (requiredRoles.length > 0 && authStore.user) {
    // Check effective_roles, not just primary role: a SUPERVISOR with an
    // active PLANNER membership must reach planner-restricted pages.
    if (!authStore.hasRole(...requiredRoles)) {
      return landingRouteFor(role)
    }
  }
})

export default router
