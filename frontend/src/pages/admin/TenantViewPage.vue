<script setup lang="ts">
import { useQuasar } from 'quasar'
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'

import AreasAdmin from './AreasAdmin.vue'
import AuditLogAdmin from './AuditLogAdmin.vue'
import DivisionsAdmin from './DivisionsAdmin.vue'
import ScadaAdmin from './ScadaAdmin.vue'
import UsersAdmin from './UsersAdmin.vue'
import SapIntegrationPage from '@/pages/settings/SapIntegrationPage.vue'

interface TenantDetail {
  id: string
  code: string
  name: string
  industry: string
  industry_profile: string
  timezone: string
  language: string
  users: Array<{ id: string; username: string; full_name?: string; role: string; is_active: boolean }>
  divisions: Array<{ id: string; code: string; name: string; is_active: boolean }>
  equipment: Array<{ id: string; code: string; name: string; criticality: string; status: string; area_name?: string }>
  work_orders_open: Array<{ id: string; number: string; title: string; status: string; priority: string }>
  plans: Array<{ id: string; code: string; name: string; maintenance_type: string; is_active: boolean }>
  stats: {
    users_count: number
    divisions_count: number
    areas_count: number
    equipment_count: number
    work_orders_total: number
    work_orders_open: number
    plans_count: number
    spare_parts_count: number
  }
}

type TenantTab = 'overview' | 'divisions' | 'areas' | 'users' | 'equipment' | 'workorders' | 'plans' | 'sap' | 'scada' | 'audit'

const $q = useQuasar()
const route = useRoute()
const router = useRouter()

const loading = ref(false)
const tenant = ref<TenantDetail | null>(null)
const tab = ref<TenantTab>('overview')
const importDialog = ref(false)
const importFile = ref<File | null>(null)
const importErrors = ref<Array<{ line: number; error: string }>>([])
const importing = ref(false)

async function load() {
  const id = route.params.id as string
  loading.value = true
  try {
    const { data } = await apiClient.get<TenantDetail>(`/admin/tenants/${id}/`)
    tenant.value = data
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo cargar la empresa' })
  } finally {
    loading.value = false
  }
}

watch(() => route.params.id, () => void load())

async function downloadExport() {
  if (!tenant.value) return
  try {
    const response = await apiClient.get(`/admin/tenants/${tenant.value.id}/export/`, {
      responseType: 'blob',
    })
    const url = URL.createObjectURL(response.data as Blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${tenant.value.code}_export.zip`
    link.click()
    URL.revokeObjectURL(url)
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo generar el export' })
  }
}

async function submitImport() {
  if (!tenant.value || !importFile.value) {
    $q.notify({ type: 'negative', message: 'Selecciona un archivo CSV.' })
    return
  }
  importing.value = true
  importErrors.value = []
  try {
    const fd = new FormData()
    fd.append('file', importFile.value)
    const { data } = await apiClient.post<any>(
      `/admin/tenants/${tenant.value.id}/import/equipment/`,
      fd,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )
    $q.notify({ type: 'positive', message: `${data.created} equipos importados` })
    importDialog.value = false
    importFile.value = null
    await load()
  } catch (err: any) {
    const detail = err?.response?.data
    if (detail?.errors && Array.isArray(detail.errors)) {
      importErrors.value = detail.errors
    } else {
      $q.notify({ type: 'negative', message: detail?.detail || 'Error al importar' })
    }
  } finally {
    importing.value = false
  }
}

function downloadCsvTemplate() {
  const csv = 'code,name,area_code,brand,model,criticality,system_category\nCHP-001,Chancador primario,CHP,Metso,MP1000,A_CRITICAL,\n'
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'equipment_template.csv'
  link.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'admin' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="business" class="q-mr-sm" />
        <span v-if="tenant">{{ tenant.code }} — {{ tenant.name }}</span>
        <span v-else>Empresa</span>
      </div>
      <q-space />
      <q-btn
        flat no-caps icon="upload_file" label="Importar equipos CSV" color="secondary" class="q-mr-sm"
        @click="importDialog = true"
      />
      <q-btn
        flat no-caps icon="download" label="Exportar tenant" color="secondary" class="q-mr-sm"
        @click="downloadExport"
      />
    </div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="40px" />
    </div>

    <template v-else-if="tenant">
      <q-tabs
        v-model="tab"
        active-color="primary" indicator-color="primary"
        align="left" no-caps
        class="q-mb-md bg-white"
        dense
      >
        <q-tab name="overview" icon="insights" label="Resumen" />
        <q-tab name="divisions" :label="`Divisiones (${tenant.stats.divisions_count})`" icon="account_tree" />
        <q-tab name="areas" :label="`Áreas (${tenant.stats.areas_count})`" icon="map" />
        <q-tab name="users" :label="`Usuarios (${tenant.stats.users_count})`" icon="group" />
        <q-tab name="equipment" :label="`Equipos (${tenant.stats.equipment_count})`" icon="precision_manufacturing" />
        <q-tab name="workorders" :label="`OT (${tenant.stats.work_orders_open}/${tenant.stats.work_orders_total})`" icon="assignment" />
        <q-tab name="plans" :label="`Planes (${tenant.stats.plans_count})`" icon="event_repeat" />
        <q-tab name="sap" label="SAP" icon="sync_alt" />
        <q-tab name="scada" label="SCADA" icon="hub" />
        <q-tab name="audit" label="Auditoría" icon="history" />
      </q-tabs>

      <q-tab-panels v-model="tab" animated keep-alive class="bg-transparent">
        <!-- Overview -->
        <q-tab-panel name="overview" class="q-pa-none">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-6">
              <q-card flat bordered>
                <q-card-section>
                  <div class="text-subtitle1 text-weight-bold q-mb-sm">Datos generales</div>
                  <q-list dense>
                    <q-item><q-item-section><q-item-label caption>Código</q-item-label><q-item-label>{{ tenant.code }}</q-item-label></q-item-section></q-item>
                    <q-item><q-item-section><q-item-label caption>Nombre</q-item-label><q-item-label>{{ tenant.name }}</q-item-label></q-item-section></q-item>
                    <q-item><q-item-section><q-item-label caption>Industria</q-item-label><q-item-label>{{ tenant.industry }}</q-item-label></q-item-section></q-item>
                    <q-item><q-item-section><q-item-label caption>Perfil</q-item-label><q-item-label>{{ tenant.industry_profile }}</q-item-label></q-item-section></q-item>
                    <q-item><q-item-section><q-item-label caption>Zona horaria</q-item-label><q-item-label>{{ tenant.timezone }}</q-item-label></q-item-section></q-item>
                  </q-list>
                </q-card-section>
              </q-card>
            </div>
            <div class="col-12 col-md-6">
              <q-card flat bordered>
                <q-card-section>
                  <div class="text-subtitle1 text-weight-bold q-mb-sm">Indicadores</div>
                  <q-list dense>
                    <q-item><q-item-section>Usuarios</q-item-section><q-item-section side>{{ tenant.stats.users_count }}</q-item-section></q-item>
                    <q-item><q-item-section>Divisiones</q-item-section><q-item-section side>{{ tenant.stats.divisions_count }}</q-item-section></q-item>
                    <q-item><q-item-section>Áreas</q-item-section><q-item-section side>{{ tenant.stats.areas_count }}</q-item-section></q-item>
                    <q-item><q-item-section>Equipos</q-item-section><q-item-section side>{{ tenant.stats.equipment_count }}</q-item-section></q-item>
                    <q-item><q-item-section>Órdenes de trabajo</q-item-section><q-item-section side>{{ tenant.stats.work_orders_open }} abiertas / {{ tenant.stats.work_orders_total }}</q-item-section></q-item>
                    <q-item><q-item-section>Planes mantenimiento</q-item-section><q-item-section side>{{ tenant.stats.plans_count }}</q-item-section></q-item>
                    <q-item><q-item-section>Repuestos</q-item-section><q-item-section side>{{ tenant.stats.spare_parts_count }}</q-item-section></q-item>
                  </q-list>
                </q-card-section>
              </q-card>
            </div>
          </div>
        </q-tab-panel>

        <!-- Editable tabs scoped to this company -->
        <q-tab-panel name="divisions" class="q-pa-none">
          <DivisionsAdmin :company-filter="tenant.id" />
        </q-tab-panel>
        <q-tab-panel name="areas" class="q-pa-none">
          <AreasAdmin :company-filter="tenant.id" />
        </q-tab-panel>
        <q-tab-panel name="users" class="q-pa-none">
          <UsersAdmin :company-filter="tenant.id" />
        </q-tab-panel>

        <!-- Read-only tabs from the tenant snapshot -->
        <q-tab-panel name="equipment" class="q-pa-none">
          <q-card flat bordered>
            <q-table
              :rows="tenant.equipment"
              :columns="[
                { name: 'code', label: 'Código', field: 'code', align: 'left' },
                { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
                { name: 'area_name', label: 'Área', field: 'area_name', align: 'left' },
                { name: 'criticality', label: 'Crit.', field: 'criticality', align: 'center' },
                { name: 'status', label: 'Estado', field: 'status', align: 'center' },
              ]"
              row-key="id"
              flat dense
              :rows-per-page-options="[25, 50]"
            />
          </q-card>
        </q-tab-panel>

        <q-tab-panel name="workorders" class="q-pa-none">
          <q-card flat bordered>
            <q-table
              :rows="tenant.work_orders_open"
              :columns="[
                { name: 'number', label: 'N°', field: 'number', align: 'left' },
                { name: 'title', label: 'Título', field: 'title', align: 'left' },
                { name: 'priority', label: 'Prioridad', field: 'priority', align: 'center' },
                { name: 'status', label: 'Estado', field: 'status', align: 'center' },
              ]"
              row-key="id"
              flat dense
              :rows-per-page-options="[25, 50]"
            />
          </q-card>
        </q-tab-panel>

        <q-tab-panel name="plans" class="q-pa-none">
          <q-card flat bordered>
            <q-table
              :rows="tenant.plans"
              :columns="[
                { name: 'code', label: 'Código', field: 'code', align: 'left' },
                { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
                { name: 'maintenance_type', label: 'Tipo', field: 'maintenance_type', align: 'left' },
                { name: 'is_active', label: 'Activo', field: 'is_active', align: 'center', format: (v: boolean) => v ? 'Sí' : 'No' },
              ]"
              row-key="id"
              flat dense
              :rows-per-page-options="[25, 50]"
            />
          </q-card>
        </q-tab-panel>

        <q-tab-panel name="sap" class="q-pa-none">
          <SapIntegrationPage />
        </q-tab-panel>

        <q-tab-panel name="scada" class="q-pa-none">
          <ScadaAdmin
            :company-filter="tenant.id"
            :equipment-list="tenant.equipment"
          />
        </q-tab-panel>

        <q-tab-panel name="audit" class="q-pa-none">
          <AuditLogAdmin :company-filter="tenant.id" />
        </q-tab-panel>
      </q-tab-panels>
    </template>

    <q-dialog v-model="importDialog" persistent>
      <q-card style="min-width: 480px; max-width: 90vw;">
        <q-card-section>
          <div class="text-h6">
            <q-icon name="upload_file" class="q-mr-sm" />
            Importar equipos (CSV)
          </div>
          <div class="text-caption text-grey-7 q-mt-xs">
            Columnas requeridas: <code>code, name, area_code</code>.
            Opcionales: brand, model, criticality, system_category.
          </div>
        </q-card-section>
        <q-card-section>
          <q-file
            v-model="importFile"
            label="Archivo CSV"
            outlined dense accept=".csv"
          >
            <template #prepend><q-icon name="attach_file" /></template>
          </q-file>
          <q-btn
            flat dense no-caps icon="download" label="Descargar plantilla"
            class="q-mt-sm" size="sm"
            @click="downloadCsvTemplate"
          />
        </q-card-section>
        <q-card-section v-if="importErrors.length" class="bg-red-1">
          <div class="text-weight-bold text-negative q-mb-sm">Errores encontrados (nada fue importado):</div>
          <q-list dense>
            <q-item v-for="err in importErrors" :key="err.line">
              <q-item-section>
                <q-item-label caption>Línea {{ err.line }}</q-item-label>
                <q-item-label>{{ err.error }}</q-item-label>
              </q-item-section>
            </q-item>
          </q-list>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Importar" :loading="importing" @click="submitImport" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
