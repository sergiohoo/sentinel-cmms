<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'

import type { ExternalProvider, ExternalProviderPayload } from '@/api/externalProviders'
import { useExternalProviderStore } from '@/stores/externalProviders'

const $q = useQuasar()
const store = useExternalProviderStore()

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<ExternalProvider | null>(null)
const form = ref<ExternalProviderPayload & { id?: string }>({})

const columns: QTableColumn<ExternalProvider>[] = [
  { name: 'name', label: 'Nombre', field: 'name', align: 'left', sortable: true },
  { name: 'specialty', label: 'Especialidad', field: 'specialty', align: 'left' },
  { name: 'contact_name', label: 'Contacto', field: 'contact_name', align: 'left' },
  { name: 'contact_email', label: 'Email', field: 'contact_email', align: 'left' },
  { name: 'contact_phone', label: 'Teléfono', field: 'contact_phone', align: 'left' },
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
    name: '',
    specialty: '',
    contact_name: '',
    contact_email: '',
    contact_phone: '',
    contract_reference: '',
    is_active: true,
  }
  dialog.value = true
}

function openEdit(row: ExternalProvider) {
  editing.value = row
  form.value = {
    id: row.id,
    name: row.name,
    specialty: row.specialty,
    contact_name: row.contact_name ?? '',
    contact_email: row.contact_email ?? '',
    contact_phone: row.contact_phone ?? '',
    contract_reference: row.contract_reference ?? '',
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
      $q.notify({ type: 'positive', message: 'Proveedor actualizado' })
    } else {
      await store.createItem(form.value)
      $q.notify({ type: 'positive', message: 'Proveedor creado' })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: ExternalProvider) {
  $q.dialog({
    title: 'Desactivar proveedor',
    message: `¿Desactivar "${row.name}"? Quedará oculto del catálogo, pero las paradas que lo referencian se conservan.`,
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await store.removeItem(row.id)
      $q.notify({ type: 'positive', message: 'Proveedor desactivado' })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: ExternalProvider) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: 'Proveedor reactivado' })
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
        <q-icon name="business_center" class="q-mr-sm" />
        Proveedores externos
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" label="Mostrar inactivos" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="add"
        label="Nuevo proveedor"
        no-caps
        @click="openCreate"
      />
    </div>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} proveedores en tu empresa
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
      <q-card style="min-width: 560px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar proveedor' : 'Nuevo proveedor' }}</div>
          <div class="text-caption text-grey-6">
            Catálogo de proveedores externos para órdenes de trabajo y paradas.
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="form.name" label="Razón social *" outlined dense />
          <q-input v-model="form.specialty" label="Especialidad *" outlined dense />
          <div class="row q-col-gutter-sm">
            <q-input class="col" v-model="form.contact_name" label="Contacto" outlined dense />
            <q-input class="col" v-model="form.contact_phone" label="Teléfono" outlined dense />
          </div>
          <q-input v-model="form.contact_email" label="Email" type="email" outlined dense />
          <q-input v-model="form.contract_reference" label="Referencia contrato" outlined dense />
          <q-toggle v-model="form.is_active" label="Activo" />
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
