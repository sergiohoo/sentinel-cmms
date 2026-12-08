<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { onMounted, ref, watch } from 'vue'

import apiClient from '@/api/client'

const props = defineProps<{
  companyFilter?: string | null
}>()

interface AuditEntry {
  id: string
  action: 'CREATE' | 'UPDATE' | 'DELETE'
  entity_type: string
  entity_id: string
  entity_label: string
  changes: Record<string, { from: unknown; to: unknown }>
  user_name?: string | null
  user_username?: string | null
  ip_address?: string | null
  created_at: string
}

const $q = useQuasar()
const rows = ref<AuditEntry[]>([])
const loading = ref(false)
const actionFilter = ref<string | null>(null)
const entityFilter = ref<string | null>(null)

const actionColors: Record<string, string> = {
  CREATE: 'positive',
  UPDATE: 'warning',
  DELETE: 'negative',
}

const columns: QTableColumn<AuditEntry>[] = [
  { name: 'created_at', label: 'Fecha', field: 'created_at', align: 'left',
    format: (v: string) => new Date(v).toLocaleString() },
  { name: 'action', label: 'Acción', field: 'action', align: 'center' },
  { name: 'entity_type', label: 'Entidad', field: 'entity_type', align: 'left' },
  { name: 'entity_label', label: 'Detalle', field: 'entity_label', align: 'left' },
  { name: 'user', label: 'Usuario', field: 'user_username', align: 'left' },
  { name: 'ip_address', label: 'IP', field: 'ip_address', align: 'left' },
]

const actionOptions = [
  { label: 'Todas', value: null },
  { label: 'Creación', value: 'CREATE' },
  { label: 'Actualización', value: 'UPDATE' },
  { label: 'Eliminación', value: 'DELETE' },
]

const entityOptions = [
  { label: 'Todas', value: null },
  { label: 'Empresa', value: 'Company' },
  { label: 'División', value: 'Division' },
  { label: 'Área', value: 'Area' },
  { label: 'Equipo', value: 'Equipment' },
  { label: 'OT', value: 'WorkOrder' },
  { label: 'Plan', value: 'MaintenancePlan' },
  { label: 'Usuario', value: 'User' },
]

async function load() {
  loading.value = true
  try {
    const params: Record<string, unknown> = { page_size: 200 }
    if (actionFilter.value) params.action = actionFilter.value
    if (entityFilter.value) params.entity_type = entityFilter.value
    if (props.companyFilter) params.company = props.companyFilter
    const { data } = await apiClient.get<any>('/audit-log/', { params })
    rows.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    $q.notify({ type: 'negative', message: 'Error al cargar auditoría' })
  } finally {
    loading.value = false
  }
}

watch(() => props.companyFilter, () => void load())

function formatDiff(entry: AuditEntry): string {
  if (!entry.changes || !Object.keys(entry.changes).length) return ''
  return Object.entries(entry.changes)
    .map(([k, v]) => `${k}: ${JSON.stringify(v.from)} → ${JSON.stringify(v.to)}`)
    .join('\n')
}

onMounted(load)
</script>

<template>
  <q-card flat bordered>
    <q-card-section class="row items-end q-gutter-sm">
      <div class="text-subtitle1 text-weight-bold">Registro de auditoría</div>
      <q-space />
      <q-select
        v-model="actionFilter"
        :options="actionOptions"
        emit-value map-options clearable
        label="Acción" outlined dense style="min-width: 160px"
        @update:model-value="load"
      />
      <q-select
        v-model="entityFilter"
        :options="entityOptions"
        emit-value map-options clearable
        label="Entidad" outlined dense style="min-width: 160px"
        @update:model-value="load"
      />
      <q-btn flat dense round icon="refresh" :loading="loading" @click="load" />
    </q-card-section>
    <q-separator />
    <q-table
      :rows="rows"
      :columns="columns"
      row-key="id"
      :loading="loading"
      flat dense
      :rows-per-page-options="[25, 50, 100]"
    >
      <template #body-cell-action="props">
        <q-td :props="props">
          <q-badge :color="actionColors[props.value] || 'grey'">{{ props.value }}</q-badge>
        </q-td>
      </template>
      <template #body-cell-entity_label="props">
        <q-td :props="props">
          <div>{{ props.value }}</div>
          <div v-if="formatDiff(props.row)" class="text-caption text-grey-7" style="white-space: pre-line;">
            {{ formatDiff(props.row) }}
          </div>
        </q-td>
      </template>
    </q-table>
  </q-card>
</template>
