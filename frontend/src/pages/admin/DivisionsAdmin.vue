<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'

import adminApi, { type AdminCompany, type AdminDivision } from '@/api/admin'

const props = defineProps<{
  companyFilter?: string | null
}>()

const $q = useQuasar()
const rows = ref<AdminDivision[]>([])
const companies = ref<AdminCompany[]>([])
const loading = ref(false)
const dialog = ref(false)
const editing = ref<AdminDivision | null>(null)
const form = ref<Partial<AdminDivision>>({})
const saving = ref(false)

const showCompanyColumn = computed(() => !props.companyFilter)

const columns = computed<any[]>(() => {
  const base: any[] = [
    { name: 'code', label: 'Código', field: 'code', align: 'left' },
    { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
  ]
  if (showCompanyColumn.value) {
    base.push({ name: 'company_name', label: 'Empresa', field: 'company_name', align: 'left' })
  }
  base.push(
    { name: 'is_active', label: 'Activa', field: 'is_active', align: 'center', format: (v: boolean) => v ? 'Sí' : 'No' },
    { name: 'actions', label: 'Acciones', field: 'id', align: 'right' },
  )
  return base
})

async function load() {
  loading.value = true
  try {
    const params = props.companyFilter ? { company: props.companyFilter } : undefined
    const [divs, comps] = await Promise.all([
      adminApi.divisions.list(params),
      adminApi.companies.list(),
    ])
    const dData = divs.data as any
    rows.value = Array.isArray(dData) ? dData : (dData.results || [])
    const cData = comps.data as any
    companies.value = Array.isArray(cData) ? cData : (cData.results || [])
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = {
    code: '', name: '', is_active: true,
    company: props.companyFilter || companies.value[0]?.id,
  }
  dialog.value = true
}

function openEdit(row: AdminDivision) {
  editing.value = row
  form.value = { ...row }
  dialog.value = true
}

async function save() {
  saving.value = true
  try {
    if (editing.value) {
      await adminApi.divisions.update(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: 'División actualizada' })
    } else {
      await adminApi.divisions.create(form.value)
      $q.notify({ type: 'positive', message: 'División creada' })
    }
    dialog.value = false
    await load()
  } catch (err: any) {
    $q.notify({ type: 'negative', message: err?.response?.data?.detail || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function remove(row: AdminDivision) {
  $q.dialog({
    title: 'Eliminar división',
    message: `¿Eliminar "${row.name}"?`,
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    await adminApi.divisions.remove(row.id)
    await load()
  })
}

watch(() => props.companyFilter, () => void load())
onMounted(load)
</script>

<template>
  <q-card flat bordered>
    <q-card-section class="row items-center q-gutter-sm">
      <div class="text-subtitle1 text-weight-bold">Divisiones</div>
      <q-space />
      <q-btn
        color="primary" icon="add" label="Nueva división" no-caps
        @click="openCreate"
        :disable="!companies.length"
      />
    </q-card-section>
    <q-separator />
    <q-table :rows="rows" :columns="columns" row-key="id" :loading="loading" flat dense :pagination="{ rowsPerPage: 25 }">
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
          <div class="text-h6">{{ editing ? 'Editar división' : 'Nueva división' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-if="!companyFilter"
            v-model="form.company"
            :options="companies.map(c => ({ label: `${c.code} - ${c.name}`, value: c.id }))"
            emit-value map-options
            label="Empresa *" outlined dense
          />
          <q-input v-model="form.code" label="Código *" outlined dense />
          <q-input v-model="form.name" label="Nombre *" outlined dense />
          <q-input v-model="form.location_description" label="Ubicación" outlined dense type="textarea" autogrow />
          <q-toggle v-model="form.is_active" label="Activa" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-card>
</template>
