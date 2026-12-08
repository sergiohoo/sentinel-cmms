<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'

interface TaxonomyItem {
  id: string
  code: string
  description: string
  category?: string
}

type TaxonomyKind = 'failure' | 'cause' | 'remedy'

const KIND_CONFIG: Record<TaxonomyKind, { label: string; endpoint: string; hasCategory: boolean }> = {
  failure: { label: 'Códigos de falla', endpoint: '/failure-codes/', hasCategory: true },
  cause: { label: 'Códigos de causa', endpoint: '/cause-codes/', hasCategory: false },
  remedy: { label: 'Códigos de remedio', endpoint: '/remedy-codes/', hasCategory: false },
}

const categoryOptions = [
  { label: 'Mecánica', value: 'MECHANICAL' },
  { label: 'Eléctrica', value: 'ELECTRICAL' },
  { label: 'Instrumentación', value: 'INSTRUMENTATION' },
  { label: 'Estructural', value: 'STRUCTURAL' },
  { label: 'Proceso', value: 'PROCESS' },
  { label: 'Otro', value: 'OTHER' },
]

const $q = useQuasar()
const router = useRouter()

const tab = ref<TaxonomyKind>('failure')
const rows = ref<Record<TaxonomyKind, TaxonomyItem[]>>({ failure: [], cause: [], remedy: [] })
const loading = ref(false)

const dialog = ref(false)
const editing = ref<TaxonomyItem | null>(null)
const form = ref<Partial<TaxonomyItem>>({})
const saving = ref(false)

const columns = computed<QTableColumn<TaxonomyItem>[]>(() => {
  const base: QTableColumn<TaxonomyItem>[] = [
    { name: 'code', label: 'Código', field: 'code', align: 'left', sortable: true },
    { name: 'description', label: 'Descripción', field: 'description', align: 'left' },
  ]
  if (KIND_CONFIG[tab.value].hasCategory) {
    base.push({ name: 'category', label: 'Categoría', field: 'category', align: 'left' })
  }
  base.push({ name: 'actions', label: '', field: 'id', align: 'right' })
  return base
})

async function loadKind(kind: TaxonomyKind) {
  const { data } = await apiClient.get<any>(KIND_CONFIG[kind].endpoint, { params: { page_size: 500 } })
  rows.value[kind] = Array.isArray(data) ? data : (data.results || [])
}

async function loadAll() {
  loading.value = true
  try {
    await Promise.all((['failure', 'cause', 'remedy'] as TaxonomyKind[]).map(loadKind))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = { code: '', description: '' }
  if (KIND_CONFIG[tab.value].hasCategory) form.value.category = 'MECHANICAL'
  dialog.value = true
}

function openEdit(row: TaxonomyItem) {
  editing.value = row
  form.value = { ...row }
  dialog.value = true
}

async function save() {
  if (!form.value.code?.trim() || !form.value.description?.trim()) {
    $q.notify({ type: 'negative', message: 'Código y descripción son obligatorios.' })
    return
  }
  saving.value = true
  try {
    const endpoint = KIND_CONFIG[tab.value].endpoint
    if (editing.value) {
      await apiClient.put(`${endpoint}${editing.value.id}/`, form.value)
      $q.notify({ type: 'positive', message: 'Código actualizado' })
    } else {
      await apiClient.post(endpoint, form.value)
      $q.notify({ type: 'positive', message: 'Código creado' })
    }
    dialog.value = false
    await loadKind(tab.value)
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function remove(row: TaxonomyItem) {
  $q.dialog({
    title: 'Eliminar código', message: `¿Eliminar "${row.code}"?`, cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      const endpoint = KIND_CONFIG[tab.value].endpoint
      await apiClient.delete(`${endpoint}${row.id}/`)
      $q.notify({ type: 'positive', message: 'Código eliminado' })
      await loadKind(tab.value)
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar (puede estar en uso)' })
    }
  })
}

onMounted(loadAll)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'dashboard' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="error_outline" class="q-mr-sm" />
        Taxonomía de fallas
      </div>
      <q-space />
      <q-btn color="primary" icon="add" label="Nuevo código" no-caps @click="openCreate" />
    </div>

    <q-tabs v-model="tab" active-color="primary" indicator-color="primary" align="left" no-caps class="q-mb-md">
      <q-tab name="failure" icon="warning" label="Fallas" />
      <q-tab name="cause" icon="psychology" label="Causas" />
      <q-tab name="remedy" icon="build" label="Remedios" />
    </q-tabs>

    <q-card>
      <q-table
        :rows="rows[tab]"
        :columns="columns"
        row-key="id"
        :loading="loading"
        flat
        :rows-per-page-options="[25, 50]"
      >
        <template #body-cell-actions="props">
          <q-td :props="props" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(props.row)" />
            <q-btn flat dense round icon="delete" color="negative" @click="remove(props.row)" />
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 420px">
        <q-card-section>
          <div class="text-h6">
            {{ editing ? 'Editar código' : 'Nuevo código' }} — {{ KIND_CONFIG[tab].label }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="form.code" label="Código *" outlined dense :disable="!!editing" />
          <q-input v-model="form.description" label="Descripción *" outlined dense type="textarea" autogrow />
          <q-select
            v-if="KIND_CONFIG[tab].hasCategory"
            v-model="form.category"
            :options="categoryOptions"
            emit-value map-options
            label="Categoría"
            outlined dense
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
