<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'

interface Plan {
  id: string
  code: string
  name: string
  maintenance_type: string
  equipment_count?: number
  is_active: boolean
}

const $q = useQuasar()
const router = useRouter()

const rows = ref<Plan[]>([])
const loading = ref(false)

const columns: QTableColumn<Plan>[] = [
  { name: 'code', label: 'Código', field: 'code', align: 'left', sortable: true },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left', sortable: true },
  { name: 'maintenance_type', label: 'Tipo', field: 'maintenance_type', align: 'left' },
  { name: 'equipment_count', label: 'Equipos', field: 'equipment_count', align: 'center' },
  { name: 'is_active', label: 'Activo', field: 'is_active', align: 'center', format: (v: boolean) => v ? 'Sí' : 'No' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

async function load() {
  loading.value = true
  try {
    const { data } = await apiClient.get<any>('/maintenance-plans/', { params: { page_size: 200 } })
    rows.value = Array.isArray(data) ? data : (data.results || [])
  } finally {
    loading.value = false
  }
}

function openNew() {
  router.push({ name: 'maintenance-plan-new' })
}

function openEdit(id: string) {
  router.push({ name: 'maintenance-plan-edit', params: { id } })
}

async function remove(row: Plan) {
  $q.dialog({
    title: 'Eliminar plan',
    message: `¿Eliminar "${row.name}"? Se eliminarán sus triggers asociados.`,
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await apiClient.delete(`/maintenance-plans/${row.id}/`)
      $q.notify({ type: 'positive', message: 'Plan eliminado' })
      await load()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'dashboard' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="event_repeat" class="q-mr-sm" />
        Planes de mantenimiento
      </div>
      <q-space />
      <q-btn color="primary" icon="add" label="Nuevo plan" no-caps @click="openNew" />
    </div>

    <q-card>
      <q-table
        :rows="rows"
        :columns="columns"
        row-key="id"
        :loading="loading"
        flat
        :rows-per-page-options="[25, 50]"
      >
        <template #body-cell-actions="props">
          <q-td :props="props" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(props.row.id)" />
            <q-btn flat dense round icon="delete" color="negative" @click="remove(props.row)" />
          </q-td>
        </template>
      </q-table>
    </q-card>
  </div>
</template>
