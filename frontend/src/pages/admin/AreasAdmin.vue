<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'

import adminApi, { type AdminArea, type AdminCompany, type AdminDivision } from '@/api/admin'

const props = defineProps<{
  companyFilter?: string | null
}>()

const $q = useQuasar()
const rows = ref<AdminArea[]>([])
const allDivisions = ref<AdminDivision[]>([])
const companies = ref<AdminCompany[]>([])
const loading = ref(false)
const dialog = ref(false)
const editing = ref<AdminArea | null>(null)
const form = ref<Partial<AdminArea> & { company?: string }>({})
const saving = ref(false)

// When a company is preselected (via prop or picked in form), we only
// show divisions that belong to it. When no company is set, user picks
// a company first and the divisions select cascades.
const selectedCompanyInForm = ref<string | null>(null)

const divisionsForForm = computed(() => {
  const companyId = props.companyFilter || selectedCompanyInForm.value
  if (!companyId) return []
  return allDivisions.value.filter(d => d.company === companyId)
})

const showCompanyColumn = computed(() => !props.companyFilter)

const columns = computed<any[]>(() => {
  const base: any[] = [
    { name: 'code', label: 'Código', field: 'code', align: 'left' },
    { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
    { name: 'division_name', label: 'División', field: 'division_name', align: 'left' },
  ]
  if (showCompanyColumn.value) {
    base.push({
      name: 'company_name', label: 'Empresa', align: 'left',
      field: (row: AdminArea) => {
        const div = allDivisions.value.find(d => d.id === row.division)
        return companies.value.find(c => c.id === div?.company)?.code || '—'
      },
    })
  }
  base.push({ name: 'actions', label: 'Acciones', field: 'id', align: 'right' })
  return base
})

async function load() {
  loading.value = true
  try {
    const params = props.companyFilter ? { company: props.companyFilter } : undefined
    const [areasResp, divsResp, compsResp] = await Promise.all([
      adminApi.areas.list(params),
      adminApi.divisions.list(),
      adminApi.companies.list(),
    ])
    rows.value = (Array.isArray(areasResp.data) ? areasResp.data : (areasResp.data as any).results) || []
    allDivisions.value = (Array.isArray(divsResp.data) ? divsResp.data : (divsResp.data as any).results) || []
    companies.value = (Array.isArray(compsResp.data) ? compsResp.data : (compsResp.data as any).results) || []
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = { code: '', name: '' }
  selectedCompanyInForm.value = props.companyFilter || companies.value[0]?.id || null
  const firstDiv = divisionsForForm.value[0]
  form.value.division = firstDiv?.id
  dialog.value = true
}

function openEdit(row: AdminArea) {
  editing.value = row
  form.value = { ...row }
  const div = allDivisions.value.find(d => d.id === row.division)
  selectedCompanyInForm.value = div?.company || null
  dialog.value = true
}

async function save() {
  if (!form.value.division) {
    $q.notify({ type: 'negative', message: 'Selecciona una división.' })
    return
  }
  saving.value = true
  try {
    const payload: any = { ...form.value }
    delete payload.company  // not a real field on Area
    if (editing.value) {
      await adminApi.areas.update(editing.value.id, payload)
      $q.notify({ type: 'positive', message: 'Área actualizada' })
    } else {
      await adminApi.areas.create(payload)
      $q.notify({ type: 'positive', message: 'Área creada' })
    }
    dialog.value = false
    await load()
  } catch (err: any) {
    $q.notify({ type: 'negative', message: err?.response?.data?.detail || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function remove(row: AdminArea) {
  $q.dialog({ title: 'Eliminar área', message: `¿Eliminar "${row.name}"?`, cancel: true, persistent: true }).onOk(async () => {
    await adminApi.areas.remove(row.id)
    await load()
  })
}

watch(selectedCompanyInForm, (val, old) => {
  // When company changes in the form, reset division unless editing
  if (!editing.value && val !== old) {
    const firstDiv = divisionsForForm.value[0]
    form.value.division = firstDiv?.id
  }
})

watch(() => props.companyFilter, () => void load())
onMounted(load)
</script>

<template>
  <q-card flat bordered>
    <q-card-section class="row items-center q-gutter-sm">
      <div class="text-subtitle1 text-weight-bold">Áreas</div>
      <q-space />
      <q-btn
        color="primary" icon="add" label="Nueva área" no-caps
        @click="openCreate"
        :disable="!allDivisions.length"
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
          <div class="text-h6">{{ editing ? 'Editar área' : 'Nueva área' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-if="!companyFilter"
            v-model="selectedCompanyInForm"
            :options="companies.map(c => ({ label: `${c.code} - ${c.name}`, value: c.id }))"
            emit-value map-options
            label="Empresa *" outlined dense
          />
          <q-select
            v-model="form.division"
            :options="divisionsForForm.map(d => ({ label: `${d.code} - ${d.name}`, value: d.id }))"
            emit-value map-options
            label="División *" outlined dense
            :disable="!divisionsForForm.length"
            :hint="divisionsForForm.length ? '' : 'Crea una división primero'"
          />
          <q-input v-model="form.code" label="Código *" outlined dense />
          <q-input v-model="form.name" label="Nombre *" outlined dense />
          <q-input v-model="form.description" label="Descripción" outlined dense type="textarea" autogrow />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-card>
</template>
