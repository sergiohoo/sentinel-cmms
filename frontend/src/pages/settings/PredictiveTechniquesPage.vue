<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'

import type { PredictiveTechnique, PredictiveTechniquePayload } from '@/api/predictiveTechniques'
import { usePredictiveTechniqueStore } from '@/stores/predictiveTechniques'

const $q = useQuasar()
const store = usePredictiveTechniqueStore()

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<PredictiveTechnique | null>(null)
const form = ref<PredictiveTechniquePayload & { id?: string }>({})

const columns: QTableColumn<PredictiveTechnique>[] = [
  { name: 'code', label: 'Código', field: 'code', align: 'left', sortable: true },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
  { name: 'standard_reference', label: 'Estándar', field: 'standard_reference', align: 'left' },
  { name: 'required_certification', label: 'Certificación', field: 'required_certification', align: 'left' },
  {
    name: 'is_active', label: 'Activo', field: 'is_active', align: 'center',
    format: (v: boolean) => v ? 'Sí' : 'No',
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

async function load() {
  const params: Record<string, unknown> = {}
  if (includeInactive.value) params.include_inactive = 'true'
  await store.fetchList(params)
}

function openCreate() {
  editing.value = null
  form.value = {
    code: '',
    name: '',
    description: '',
    standard_reference: '',
    required_equipment: '',
    required_certification: '',
    is_active: true,
  }
  dialog.value = true
}

function openEdit(row: PredictiveTechnique) {
  editing.value = row
  form.value = {
    id: row.id,
    code: row.code,
    name: row.name,
    description: row.description ?? '',
    standard_reference: row.standard_reference ?? '',
    required_equipment: row.required_equipment ?? '',
    required_certification: row.required_certification ?? '',
    is_active: row.is_active,
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return 'Error inesperado'
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return 'Error inesperado'
}

async function save() {
  try {
    if (editing.value) {
      await store.updateItem(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: 'Técnica actualizada' })
    } else {
      await store.createItem(form.value)
      $q.notify({ type: 'positive', message: 'Técnica creada' })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: PredictiveTechnique) {
  $q.dialog({
    title: 'Desactivar técnica',
    message: `¿Desactivar "${row.name}"? Quedará oculta del catálogo pero se preserva el histórico.`,
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await store.removeItem(row.id)
      $q.notify({ type: 'positive', message: 'Técnica desactivada' })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: PredictiveTechnique) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: 'Técnica reactivada' })
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

const showingCount = computed(() => store.items.length)

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat dense round icon="arrow_back" :to="{ name: 'settings' }" class="q-mr-sm" />
      <div class="text-h5 text-weight-bold">
        <q-icon name="science" class="q-mr-sm" />
        Técnicas predictivas
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" label="Mostrar inactivas" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="add"
        label="Nueva técnica"
        no-caps
        @click="openCreate"
      />
    </div>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} técnicas en tu empresa
      </q-card-section>
      <q-separator />
      <q-table
        :rows="store.items"
        :columns="columns"
        row-key="id"
        :loading="store.loading"
        flat dense
        :pagination="{ rowsPerPage: 25 }"
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(scope.row)">
              <q-tooltip>Editar</q-tooltip>
            </q-btn>
            <q-btn
              v-if="scope.row.is_active"
              flat dense round icon="block" color="negative"
              @click="deactivate(scope.row)"
            >
              <q-tooltip>Desactivar</q-tooltip>
            </q-btn>
            <q-btn
              v-else
              flat dense round icon="check_circle" color="positive"
              @click="reactivate(scope.row)"
            >
              <q-tooltip>Reactivar</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 520px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar técnica' : 'Nueva técnica' }}</div>
          <div class="text-caption text-grey-6">
            Catálogo de técnicas predictivas (ej: vibración, termografía, ultrasonido).
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input class="col-4" v-model="form.code" label="Código *" outlined dense :disable="!!editing" />
            <q-input class="col" v-model="form.name" label="Nombre *" outlined dense />
          </div>
          <q-input v-model="form.description" type="textarea" rows="2" label="Descripción" outlined dense />
          <q-input v-model="form.standard_reference" label="Referencia estándar (ISO, ASTM…)" outlined dense />
          <q-input v-model="form.required_equipment" type="textarea" rows="2" label="Equipo requerido" outlined dense />
          <q-input v-model="form.required_certification" label="Certificación requerida" outlined dense />
          <q-toggle v-model="form.is_active" label="Activa" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn
            color="primary"
            label="Guardar"
            :loading="store.saving"
            @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
