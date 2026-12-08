<script setup lang="ts">
import OverviewAdmin from './OverviewAdmin.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
</script>

<template>
  <div>
    <div class="q-mb-md">
      <div class="text-h5 text-weight-bold">
        <q-icon name="admin_panel_settings" class="q-mr-sm" />
        Administración de plataforma
      </div>
      <div class="text-caption text-grey-7 q-mt-xs">
        Hola, <strong>{{ authStore.user?.first_name || authStore.user?.username }}</strong>.
        Selecciona una empresa del menú lateral para gestionar sus divisiones, áreas,
        usuarios, integración SAP y auditoría.
      </div>
    </div>

    <OverviewAdmin />
  </div>
</template>
