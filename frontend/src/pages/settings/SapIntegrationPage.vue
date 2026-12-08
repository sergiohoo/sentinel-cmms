<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import apiClient from '@/api/client'
import sapApi from '@/api/sap'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const authStore = useAuthStore()
const isPlatformAdmin = computed(() => authStore.userRole === 'PLATFORM_ADMIN')
const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const syncing = ref('')

interface CompanyOption { id: string; code: string; name: string }
const companyOptions = ref<CompanyOption[]>([])
const selectedCompanyId = ref<string | null>(null)

type SapConfig = {
  base_url: string
  auth_type: 'BASIC' | 'OAUTH2'
  username: string
  sap_client: string
  enabled: boolean
  dry_run: boolean
  last_test_at: string | null
  last_test_status: string
  client_id: string
}

type SyncRun = {
  id: string
  started_at: string
  entity_type: string
  direction: string
  items_processed: number
  items_created: number
  items_updated: number
  items_failed: number
  status: string
  triggered_by_name: string | null
}

type SapMapping = {
  id: string
  sentinel_entity_type: string
  sap_id: string
  sap_entity_type: string
  last_synced_at: string | null
}

const config = ref<SapConfig>({
  base_url: '',
  auth_type: 'BASIC',
  username: '',
  sap_client: '100',
  enabled: false,
  dry_run: true,
  last_test_at: null,
  last_test_status: '',
  client_id: '',
})
const password = ref('')
const testResult = ref<{ status: string; message: string } | null>(null)
const syncRuns = ref<SyncRun[]>([])
const mappings = ref<SapMapping[]>([])
const syncResult = ref<{ message: string; status: string } | null>(null)

async function loadCompanies() {
  if (!isPlatformAdmin.value) return
  try {
    const { data } = await apiClient.get<any>('/admin/companies/', { params: { page_size: 200 } })
    const list = Array.isArray(data) ? data : (data.results || [])
    companyOptions.value = list
    if (!selectedCompanyId.value && list.length) {
      selectedCompanyId.value = list[0].id
    }
  } catch {
    companyOptions.value = []
  }
}

async function loadData() {
  if (isPlatformAdmin.value && !selectedCompanyId.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const companyId = isPlatformAdmin.value ? selectedCompanyId.value : null
    const [configResp, runsResp, mappingsResp] = await Promise.all([
      sapApi.getConfig(companyId),
      sapApi.getSyncRuns(companyId),
      sapApi.getMappings(undefined, companyId),
    ])
    config.value = configResp.data
    syncRuns.value = runsResp.data
    mappings.value = mappingsResp.data
  } catch (err: any) {
    // Swallow the 400 "no company" message — we render a banner instead.
    if (err?.response?.status !== 400) throw err
  } finally {
    loading.value = false
  }
}

watch(selectedCompanyId, () => {
  if (selectedCompanyId.value) loadData()
})

const effectiveCompanyId = computed(() => isPlatformAdmin.value ? selectedCompanyId.value : null)

async function saveConfig() {
  saving.value = true
  try {
    const payload: Record<string, unknown> = { ...config.value }
    if (password.value) payload.password = password.value
    await sapApi.updateConfig(payload, effectiveCompanyId.value)
    testResult.value = null
  } finally {
    saving.value = false
  }
}

async function testConnection() {
  testing.value = true
  testResult.value = null
  try {
    const resp = await sapApi.testConnection(effectiveCompanyId.value)
    testResult.value = resp.data
    config.value.last_test_at = resp.data.timestamp || new Date().toISOString()
    config.value.last_test_status = resp.data.status === 'ok' ? 'OK' : 'ERROR'
  } catch {
    testResult.value = { status: 'error', message: 'Error de conexión.' }
  } finally {
    testing.value = false
  }
}

async function runSync(entity: string) {
  syncing.value = entity
  syncResult.value = null
  try {
    const resp = await sapApi.runSync(entity, 'PULL', effectiveCompanyId.value)
    syncResult.value = resp.data
    const [runsResp, mappingsResp] = await Promise.all([
      sapApi.getSyncRuns(effectiveCompanyId.value),
      sapApi.getMappings(undefined, effectiveCompanyId.value),
    ])
    syncRuns.value = runsResp.data
    mappings.value = mappingsResp.data
  } catch {
    syncResult.value = { status: 'error', message: 'Error de sincronización.' }
  } finally {
    syncing.value = ''
  }
}

function formatDate(iso: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

function statusColor(s: string) {
  if (s === 'SUCCESS' || s === 'OK' || s === 'ok') return 'positive'
  if (s === 'PARTIAL') return 'warning'
  if (s === 'FAILED' || s === 'ERROR' || s === 'error') return 'negative'
  return 'grey'
}

onMounted(async () => {
  if (isPlatformAdmin.value) {
    await loadCompanies()
  }
  await loadData()
})
</script>

<template>
  <div>
    <div class="text-h5 text-weight-bold q-mb-md">
      <q-icon name="sync_alt" class="q-mr-sm" />
      Integración SAP PM
    </div>

    <!-- Admin company picker -->
    <q-card v-if="isPlatformAdmin" flat bordered class="q-mb-md">
      <q-card-section class="row items-center q-gutter-sm">
        <q-icon name="business" color="primary" />
        <div class="text-subtitle2">Empresa seleccionada</div>
        <q-select
          v-model="selectedCompanyId"
          :options="companyOptions.map(c => ({ label: `${c.code} — ${c.name}`, value: c.id }))"
          emit-value map-options
          dense outlined
          style="min-width: 280px"
          class="q-ml-md"
        />
        <q-space />
        <div class="text-caption text-grey-7">
          La configuración SAP se guarda por empresa.
        </div>
      </q-card-section>
    </q-card>

    <q-banner
      v-if="isPlatformAdmin && !selectedCompanyId"
      class="bg-amber-1 text-amber-10 q-mb-md"
      rounded
    >
      <template #avatar><q-icon name="warning" /></template>
      Primero crea una empresa en el tab "Empresas" para configurar SAP.
    </q-banner>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="50px" />
    </div>

    <template v-else-if="!isPlatformAdmin || selectedCompanyId">
      <!-- Connection Config -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Conexión SAP</div>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-8">
              <q-input v-model="config.base_url" label="URL del gateway OData" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-select v-model="config.auth_type" :options="[{label: 'Basic Auth', value: 'BASIC'}, {label: 'OAuth 2.0', value: 'OAUTH2'}]" emit-value map-options label="Autenticación" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="config.username" label="Usuario SAP" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="password" label="Contraseña" type="password" outlined dense placeholder="(sin cambios)" />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="config.sap_client" label="Mandante (client)" outlined dense />
            </div>
            <div class="col-6 col-md-3">
              <q-toggle v-model="config.enabled" label="Habilitado" />
            </div>
            <div class="col-6 col-md-3">
              <q-toggle v-model="config.dry_run" label="Modo simulación (dry run)" />
            </div>
          </div>
          <div class="row q-gutter-sm q-mt-md">
            <q-btn label="Guardar configuración" color="primary" :loading="saving" @click="saveConfig" no-caps />
            <q-btn label="Probar conexión" color="secondary" outline :loading="testing" @click="testConnection" no-caps />
          </div>
          <q-banner v-if="testResult" :class="testResult.status === 'ok' ? 'bg-positive text-white' : 'bg-negative text-white'" class="q-mt-md" rounded>
            <q-icon :name="testResult.status === 'ok' ? 'check_circle' : 'error'" class="q-mr-sm" />
            {{ testResult.message }}
          </q-banner>
          <div v-if="config.last_test_at" class="text-caption text-grey-6 q-mt-sm">
            Última prueba: {{ formatDate(config.last_test_at) }} — {{ config.last_test_status }}
          </div>
        </q-card-section>
      </q-card>

      <!-- Manual Sync -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Sincronización manual</div>
          <div class="row q-gutter-sm">
            <q-btn label="Sincronizar equipos" icon="precision_manufacturing" :loading="syncing === 'EQUIPMENT'" @click="runSync('EQUIPMENT')" color="primary" outline no-caps />
            <q-btn label="Sincronizar materiales" icon="inventory_2" :loading="syncing === 'MATERIAL'" @click="runSync('MATERIAL')" color="primary" outline no-caps />
            <q-btn label="Sincronizar OTs" icon="assignment" :loading="syncing === 'WORK_ORDER'" @click="runSync('WORK_ORDER')" color="primary" outline no-caps />
          </div>
          <q-banner v-if="syncResult" :class="syncResult.status === 'error' ? 'bg-negative text-white' : 'bg-positive text-white'" class="q-mt-md" rounded>
            {{ syncResult.message }}
          </q-banner>
        </q-card-section>
      </q-card>

      <!-- Sync History -->
      <q-card v-if="syncRuns.length" class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Historial de sincronización</div>
          <q-table
            :rows="syncRuns"
            :columns="[
              { name: 'started_at', label: 'Fecha', field: 'started_at', format: formatDate, align: 'left' },
              { name: 'entity_type', label: 'Entidad', field: 'entity_type', align: 'left' },
              { name: 'direction', label: 'Dirección', field: 'direction', align: 'left' },
              { name: 'items_processed', label: 'Procesados', field: 'items_processed', align: 'center' },
              { name: 'items_created', label: 'Creados', field: 'items_created', align: 'center' },
              { name: 'items_failed', label: 'Fallidos', field: 'items_failed', align: 'center' },
              { name: 'status', label: 'Estado', field: 'status', align: 'center' },
              { name: 'triggered_by_name', label: 'Usuario', field: 'triggered_by_name', align: 'left' },
            ]"
            row-key="id"
            flat dense
            :pagination="{ rowsPerPage: 10 }"
            hide-bottom
          >
            <template #body-cell-status="props">
              <q-td :props="props">
                <q-badge :color="statusColor(props.value)">{{ props.value }}</q-badge>
              </q-td>
            </template>
          </q-table>
        </q-card-section>
      </q-card>

      <!-- Mappings -->
      <q-card v-if="mappings.length">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Mapeo de entidades ({{ mappings.length }})</div>
          <q-table
            :rows="mappings"
            :columns="[
              { name: 'sentinel_entity_type', label: 'Tipo', field: 'sentinel_entity_type', align: 'left' },
              { name: 'sap_id', label: 'ID SAP', field: 'sap_id', align: 'left' },
              { name: 'sap_entity_type', label: 'Tipo SAP', field: 'sap_entity_type', align: 'left' },
              { name: 'last_synced_at', label: 'Última sync', field: 'last_synced_at', format: formatDate, align: 'left' },
            ]"
            row-key="id"
            flat dense
            :pagination="{ rowsPerPage: 15 }"
            hide-bottom
          />
        </q-card-section>
      </q-card>
    </template>
  </div>
</template>
