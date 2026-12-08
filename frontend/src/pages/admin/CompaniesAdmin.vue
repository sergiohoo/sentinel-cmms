<script setup lang="ts">
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'

import adminApi, { type AdminCompany } from '@/api/admin'

const $q = useQuasar()
const rows = ref<AdminCompany[]>([])
const loading = ref(false)
const dialog = ref(false)
const editing = ref<AdminCompany | null>(null)
const form = ref<Partial<AdminCompany>>({})
const saving = ref(false)

const industryOptions = ['MINING', 'ENERGY', 'MANUFACTURING', 'CONSTRUCTION', 'OTHER']
const profileOptions = [
  'MINING_CRUSHING',
  'MINING_GRINDING',
  'MINING_GENERAL',
  'OTHER',
]

const columns = [
  { name: 'code', label: 'Código', field: 'code', align: 'left' as const },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' as const },
  { name: 'industry', label: 'Industria', field: 'industry', align: 'left' as const },
  { name: 'industry_profile', label: 'Perfil', field: 'industry_profile', align: 'left' as const },
  { name: 'actions', label: 'Acciones', field: 'id', align: 'right' as const },
]

async function load() {
  loading.value = true
  try {
    const resp = await adminApi.companies.list()
    const data = resp.data as { results?: AdminCompany[] } | AdminCompany[]
    rows.value = Array.isArray(data) ? data : (data.results || [])
  } catch (err) {
    $q.notify({ type: 'negative', message: 'Error al cargar empresas' })
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = {
    code: '',
    name: '',
    industry: 'MINING',
    industry_profile: 'MINING_CRUSHING',
    timezone: 'America/Santiago',
    language: 'es',
  }
  dialog.value = true
}

function openEdit(row: AdminCompany) {
  editing.value = row
  form.value = { ...row }
  dialog.value = true
}

async function save() {
  saving.value = true
  try {
    if (editing.value) {
      await adminApi.companies.update(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: 'Empresa actualizada' })
    } else {
      await adminApi.companies.create(form.value)
      $q.notify({ type: 'positive', message: 'Empresa creada' })
    }
    dialog.value = false
    await load()
  } catch (err: any) {
    $q.notify({ type: 'negative', message: err?.response?.data?.detail || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function remove(row: AdminCompany) {
  $q.dialog({
    title: 'Eliminar empresa',
    message: `¿Eliminar "${row.name}"? Esta acción no puede revertirse.`,
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await adminApi.companies.remove(row.id)
      $q.notify({ type: 'positive', message: 'Empresa eliminada' })
      await load()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

onMounted(load)
</script>

<template>
  <q-card flat bordered>
    <q-card-section class="row items-center q-gutter-sm">
      <div class="text-subtitle1 text-weight-bold">Empresas</div>
      <q-space />
      <q-btn color="primary" icon="add" label="Nueva empresa" no-caps @click="openCreate" />
    </q-card-section>
    <q-separator />
    <q-table
      :rows="rows"
      :columns="columns"
      row-key="id"
      :loading="loading"
      flat
      dense
      :pagination="{ rowsPerPage: 25 }"
    >
      <template #body-cell-actions="props">
        <q-td :props="props" align="right">
          <q-btn flat dense round icon="edit" @click="openEdit(props.row)" />
          <q-btn flat dense round icon="delete" color="negative" @click="remove(props.row)" />
        </q-td>
      </template>
    </q-table>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 420px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar empresa' : 'Nueva empresa' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="form.code" label="Código *" outlined dense :disable="!!editing" />
          <q-input v-model="form.name" label="Nombre *" outlined dense />
          <q-select v-model="form.industry" :options="industryOptions" label="Industria" outlined dense />
          <q-select v-model="form.industry_profile" :options="profileOptions" label="Perfil" outlined dense />
          <q-input v-model="form.timezone" label="Zona horaria" outlined dense />
          <q-input v-model="form.language" label="Idioma" outlined dense />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-card>
</template>
