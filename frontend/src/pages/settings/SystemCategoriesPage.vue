<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'

import type { SystemCategory, SystemCategoryPayload } from '@/api/systemCategories'
import { useSystemCategoryStore } from '@/stores/systemCategories'

const $q = useQuasar()
const store = useSystemCategoryStore()

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<SystemCategory | null>(null)
const form = ref<SystemCategoryPayload & { id?: string }>({})

const columns: QTableColumn<SystemCategory>[] = [
  { name: 'code', label: 'Código', field: 'code', align: 'left', sortable: true },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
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
  form.value = { code: '', name: '', is_active: true }
  dialog.value = true
}

function openEdit(row: SystemCategory) {
  editing.value = row
  form.value = { id: row.id, code: row.code, name: row.name, is_active: row.is_active }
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
      $q.notify({ type: 'positive', message: 'Categoría actualizada' })
    } else {
      await store.createItem(form.value)
      $q.notify({ type: 'positive', message: 'Categoría creada' })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: SystemCategory) {
  $q.dialog({
    title: 'Desactivar categoría',
    message: `¿Desactivar "${row.name}"? Los equipos ya asignados conservan la referencia, pero no aparecerá en nuevos formularios.`,
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await store.removeItem(row.id)
      $q.notify({ type: 'positive', message: 'Categoría desactivada' })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: SystemCategory) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: 'Categoría reactivada' })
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
        <q-icon name="category" class="q-mr-sm" />
        Categorías de sistema
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" label="Mostrar inactivas" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="add"
        label="Nueva categoría"
        no-caps
        @click="openCreate"
      />
    </div>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} categorías en tu empresa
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
      <q-card style="min-width: 480px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar categoría' : 'Nueva categoría' }}</div>
          <div class="text-caption text-grey-6">
            Categorías de sistema usadas para clasificar equipos (ej: chancado, transporte, eléctrico).
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input class="col-4" v-model="form.code" label="Código *" outlined dense :disable="!!editing" />
            <q-input class="col" v-model="form.name" label="Nombre *" outlined dense />
          </div>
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
