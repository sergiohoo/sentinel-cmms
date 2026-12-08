<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { UnitOfMeasure, UnitOfMeasurePayload } from '@/api/unitsOfMeasure'
import type { UnitCategory } from '@/types/domain'
import { useUnitOfMeasureStore } from '@/stores/unitsOfMeasure'

const { t } = useI18n()
const $q = useQuasar()
const store = useUnitOfMeasureStore()

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<UnitOfMeasure | null>(null)
const form = ref<UnitOfMeasurePayload & { id?: string }>({})

const CATEGORIES: UnitCategory[] = [
  'TEMPERATURE', 'PRESSURE', 'VIBRATION', 'FLOW', 'LEVEL',
  'CURRENT', 'VOLTAGE', 'POWER', 'ROTATIONAL_SPEED', 'LENGTH',
  'MASS', 'TIME', 'FREQUENCY', 'ENERGY', 'DENSITY',
  'VISCOSITY', 'CONCENTRATION', 'ANGLE', 'PERCENTAGE',
  'DIMENSIONLESS', 'OTHER',
]

const columns = computed<QTableColumn<UnitOfMeasure>[]>(() => [
  { name: 'symbol', label: t('settings.uom.symbol'), field: 'symbol', align: 'left', sortable: true },
  { name: 'code', label: t('settings.uom.code'), field: 'code', align: 'left', sortable: true },
  { name: 'name', label: t('settings.uom.name'), field: 'name', align: 'left' },
  { name: 'category', label: t('settings.uom.category'), field: 'category', align: 'left', sortable: true },
  {
    name: 'is_active', label: t('common.active'), field: 'is_active', align: 'center',
    format: (v: boolean) => (v ? t('common.yes') : t('common.no')),
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
])

async function load() {
  const params: Record<string, unknown> = {}
  if (includeInactive.value) params.include_inactive = 'true'
  await store.fetchList(params)
}

function openCreate() {
  editing.value = null
  form.value = {
    code: '', symbol: '', name: '', category: 'OTHER' as UnitCategory,
    is_active: true, description: '',
  }
  dialog.value = true
}

function openEdit(row: UnitOfMeasure) {
  editing.value = row
  form.value = {
    id: row.id, code: row.code, symbol: row.symbol, name: row.name,
    category: row.category, description: row.description || '',
    is_active: row.is_active,
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return t('common.saveError')
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return t('common.saveError')
}

async function save() {
  try {
    if (editing.value) {
      await store.updateItem(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: t('common.saved') })
    } else {
      await store.createItem(form.value)
      $q.notify({ type: 'positive', message: t('common.created') })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: UnitOfMeasure) {
  $q.dialog({
    title: t('settings.uom.deactivateTitle'),
    message: t('settings.uom.deactivateConfirm', { name: row.name }),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await store.removeItem(row.id)
      $q.notify({ type: 'positive', message: t('common.deleted') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: UnitOfMeasure) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: t('common.saved') })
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
      <q-btn flat dense round icon="arrow_back" :to="{ name: 'admin' }" class="q-mr-sm" />
      <div class="text-h5 text-weight-bold">
        <q-icon name="straighten" class="q-mr-sm" />
        {{ t('settings.uom.title') }}
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" :label="t('common.showInactive')" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="add"
        :label="t('settings.uom.new')"
        no-caps
        @click="openCreate"
      />
    </div>

    <q-banner rounded dense class="bg-blue-1 text-primary q-mb-md">
      <template #avatar><q-icon name="info" /></template>
      {{ t('settings.uom.helpBanner') }}
    </q-banner>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} {{ t('settings.uom.countLabel') }}
      </q-card-section>
      <q-separator />
      <q-table
        :rows="store.items"
        :columns="columns"
        row-key="id"
        :loading="store.loading"
        flat dense
        :pagination="{ rowsPerPage: 50 }"
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(scope.row)">
              <q-tooltip>{{ t('common.edit') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-if="scope.row.is_active"
              flat dense round icon="block" color="negative"
              @click="deactivate(scope.row)"
            >
              <q-tooltip>{{ t('common.deactivate') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-else
              flat dense round icon="check_circle" color="positive"
              @click="reactivate(scope.row)"
            >
              <q-tooltip>{{ t('common.reactivate') }}</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 520px">
        <q-card-section>
          <div class="text-h6">
            {{ editing ? t('settings.uom.edit') : t('settings.uom.new') }}
          </div>
          <div class="text-caption text-grey-6">
            {{ t('settings.uom.dialogSubtitle') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input
              class="col-4" v-model="form.code" :label="t('settings.uom.code') + ' *'"
              outlined dense :disable="!!editing" hint="ej: deg_c"
            />
            <q-input
              class="col-4" v-model="form.symbol" :label="t('settings.uom.symbol') + ' *'"
              outlined dense hint="ej: °C"
            />
            <q-select
              class="col-4" v-model="form.category"
              :options="CATEGORIES"
              :label="t('settings.uom.category') + ' *'"
              outlined dense
            />
          </div>
          <q-input v-model="form.name" :label="t('settings.uom.name') + ' *'" outlined dense />
          <q-input
            v-model="form.description" :label="t('common.description')"
            outlined dense type="textarea" autogrow
          />
          <q-toggle v-model="form.is_active" :label="t('common.active')" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary" :label="t('common.save')"
            :loading="store.saving" @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
