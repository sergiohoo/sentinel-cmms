<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'

import { useAuthStore } from '@/stores/auth'

const SuperintendentDashboard = defineAsyncComponent(() => import('./SuperintendentDashboard.vue'))
const SupervisorDashboard = defineAsyncComponent(() => import('./SupervisorDashboard.vue'))
const TechnicianDashboard = defineAsyncComponent(() => import('./TechnicianDashboard.vue'))

const authStore = useAuthStore()

const dashboardComponent = computed(() => {
  switch (authStore.userRole) {
    case 'SUPERINTENDENT': return SuperintendentDashboard
    case 'SUPERVISOR': return SupervisorDashboard
    case 'TECHNICIAN': return TechnicianDashboard
    default: return SupervisorDashboard
  }
})
</script>

<template>
  <div>
    <component :is="dashboardComponent" />
  </div>
</template>
