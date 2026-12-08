<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'

interface Tenant {
  id: string
  code: string
  name: string
  industry_profile: string
  users_count: number
  divisions_count: number
  equipment_count: number
  work_orders_open: number
  spare_parts_count: number
  plans_count: number
}

interface OverviewPayload {
  counts: {
    companies: number
    users: number
    equipment: number
    work_orders_open: number
  }
  tenants: Tenant[]
  health: {
    database: 'ok' | 'error'
    redis: 'ok' | 'error'
    celery: 'ok' | 'warning' | 'error'
    sap_mode: 'mock' | 'real'
    sap_configs: number
  }
  activity: Array<{
    id: string
    action: 'CREATE' | 'UPDATE' | 'DELETE'
    entity_type: string
    entity_label: string
    user: string | null
    company_code: string | null
    created_at: string
  }>
}

const $q = useQuasar()
const router = useRouter()
const loading = ref(false)
const data = ref<OverviewPayload | null>(null)

const actionColors: Record<string, string> = {
  CREATE: 'positive',
  UPDATE: 'warning',
  DELETE: 'negative',
}

const healthColor = (status: string) => {
  if (status === 'ok') return 'positive'
  if (status === 'warning') return 'warning'
  return 'negative'
}

const tenantColumns: QTableColumn<Tenant>[] = [
  { name: 'code', label: 'Código', field: 'code', align: 'left' },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
  { name: 'industry_profile', label: 'Perfil', field: 'industry_profile', align: 'left' },
  { name: 'users_count', label: 'Usuarios', field: 'users_count', align: 'center' },
  { name: 'divisions_count', label: 'Divisiones', field: 'divisions_count', align: 'center' },
  { name: 'equipment_count', label: 'Equipos', field: 'equipment_count', align: 'center' },
  { name: 'work_orders_open', label: 'OT abiertas', field: 'work_orders_open', align: 'center' },
  { name: 'plans_count', label: 'Planes', field: 'plans_count', align: 'center' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

async function load() {
  loading.value = true
  try {
    const response = await apiClient.get<OverviewPayload>('/admin/overview/')
    data.value = response.data
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo cargar el resumen' })
  } finally {
    loading.value = false
  }
}

function formatActivityTime(iso: string) {
  const diff = Date.now() - new Date(iso).getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return 'ahora'
  if (minutes < 60) return `hace ${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `hace ${hours} h`
  const days = Math.floor(hours / 24)
  return `hace ${days} d`
}

function openTenant(tenant: Tenant) {
  router.push({ name: 'admin-tenant', params: { id: tenant.id } })
}

const healthItems = computed(() => {
  if (!data.value) return []
  const h = data.value.health
  return [
    { label: 'Base de datos', value: h.database, icon: 'storage' },
    { label: 'Redis', value: h.redis, icon: 'memory' },
    { label: 'Celery', value: h.celery, icon: 'work' },
    { label: 'Modo SAP', value: h.sap_mode === 'real' ? 'real' : 'mock', icon: 'sync_alt', badge: `${h.sap_configs} config` },
  ]
})

onMounted(load)
</script>

<template>
  <div v-if="loading" class="flex flex-center q-pa-xl">
    <q-spinner-orbit color="primary" size="40px" />
  </div>

  <div v-else-if="data">
    <!-- KPI cards -->
    <div class="row q-col-gutter-md q-mb-md">
      <div class="col-12 col-sm-6 col-md-3">
        <q-card flat bordered>
          <q-card-section class="text-center">
            <q-icon name="business" size="36px" color="primary" />
            <div class="text-h4 text-weight-bold q-mt-sm">{{ data.counts.companies }}</div>
            <div class="text-caption text-grey-7">Empresas</div>
          </q-card-section>
        </q-card>
      </div>
      <div class="col-12 col-sm-6 col-md-3">
        <q-card flat bordered>
          <q-card-section class="text-center">
            <q-icon name="group" size="36px" color="primary" />
            <div class="text-h4 text-weight-bold q-mt-sm">{{ data.counts.users }}</div>
            <div class="text-caption text-grey-7">Usuarios activos</div>
          </q-card-section>
        </q-card>
      </div>
      <div class="col-12 col-sm-6 col-md-3">
        <q-card flat bordered>
          <q-card-section class="text-center">
            <q-icon name="precision_manufacturing" size="36px" color="primary" />
            <div class="text-h4 text-weight-bold q-mt-sm">{{ data.counts.equipment }}</div>
            <div class="text-caption text-grey-7">Equipos totales</div>
          </q-card-section>
        </q-card>
      </div>
      <div class="col-12 col-sm-6 col-md-3">
        <q-card flat bordered>
          <q-card-section class="text-center">
            <q-icon name="assignment" size="36px" color="primary" />
            <div class="text-h4 text-weight-bold q-mt-sm">{{ data.counts.work_orders_open }}</div>
            <div class="text-caption text-grey-7">OT abiertas</div>
          </q-card-section>
        </q-card>
      </div>
    </div>

    <!-- Health + Activity in two columns -->
    <div class="row q-col-gutter-md q-mb-md">
      <div class="col-12 col-md-5">
        <q-card flat bordered>
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold q-mb-sm">
              <q-icon name="health_and_safety" class="q-mr-sm" />
              Salud del sistema
            </div>
            <q-list dense separator>
              <q-item v-for="item in healthItems" :key="item.label">
                <q-item-section avatar>
                  <q-icon :name="item.icon" color="grey-7" />
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ item.label }}</q-item-label>
                </q-item-section>
                <q-item-section side>
                  <q-badge :color="healthColor(item.value)" :label="item.value.toUpperCase()" />
                </q-item-section>
              </q-item>
            </q-list>
          </q-card-section>
        </q-card>
      </div>

      <div class="col-12 col-md-7">
        <q-card flat bordered>
          <q-card-section class="row items-center">
            <div class="text-subtitle1 text-weight-bold">
              <q-icon name="timeline" class="q-mr-sm" />
              Actividad reciente
            </div>
          </q-card-section>
          <q-separator />
          <q-list separator dense>
            <q-item v-for="entry in data.activity" :key="entry.id">
              <q-item-section avatar>
                <q-badge :color="actionColors[entry.action] || 'grey'" :label="entry.action" />
              </q-item-section>
              <q-item-section>
                <q-item-label>
                  {{ entry.entity_type }} · <span class="text-grey-8">{{ entry.entity_label }}</span>
                </q-item-label>
                <q-item-label caption>
                  {{ entry.user || 'sistema' }}
                  <span v-if="entry.company_code"> · {{ entry.company_code }}</span>
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <span class="text-caption text-grey-6">{{ formatActivityTime(entry.created_at) }}</span>
              </q-item-section>
            </q-item>
            <q-item v-if="!data.activity.length">
              <q-item-section class="text-grey-6 text-center q-pa-md">Sin actividad aún</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </div>
    </div>

    <!-- Per-tenant breakdown -->
    <q-card flat bordered>
      <q-card-section class="row items-center">
        <div class="text-subtitle1 text-weight-bold">
          <q-icon name="business" class="q-mr-sm" />
          Empresas gestionadas ({{ data.tenants.length }})
        </div>
        <q-space />
        <q-btn
          color="primary" icon="auto_fix_high" label="Nuevo cliente" no-caps dense
          :to="{ name: 'admin-tenant-new' }"
        />
      </q-card-section>
      <q-separator />
      <q-table
        :rows="data.tenants"
        :columns="tenantColumns"
        row-key="id"
        flat dense
        :rows-per-page-options="[25, 50]"
      >
        <template #body-cell-actions="props">
          <q-td :props="props" align="right">
            <q-btn flat dense no-caps color="primary" icon="visibility" label="Ver" @click="openTenant(props.row)" />
          </q-td>
        </template>
      </q-table>
    </q-card>
  </div>
</template>
