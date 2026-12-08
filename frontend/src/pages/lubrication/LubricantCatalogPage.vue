<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import lubricationApi from '@/api/lubrication'
import { useAuthStore } from '@/stores/auth'
import { useOilThresholdStore, type OilThreshold, type OilThresholdPayload } from '@/stores/oilThresholds'

interface Lubricant {
  id: string
  name: string
  brand: string
  specification: string
  lubricant_type: string
  viscosity_grade?: string | null
  base_type: string
  application?: string
  operating_temp_min?: number | null
  operating_temp_max?: number | null
  safety_datasheet_url?: string | null
  is_active?: boolean
}

const $q = useQuasar()
const router = useRouter()
const { t } = useI18n()
const authStore = useAuthStore()
const thresholdStore = useOilThresholdStore()

const rows = ref<Lubricant[]>([])
const loading = ref(false)
const dialog = ref(false)
const editing = ref<Lubricant | null>(null)
const form = ref<Partial<Lubricant>>({})
const saving = ref(false)

const canManageThresholds = computed(() => {
  const role = authStore.userRole
  return role === 'PLATFORM_ADMIN' || role === 'SUPERINTENDENT' || role === 'PLANNER'
})

const typeOptions = [
  { label: 'Aceite', value: 'OIL' },
  { label: 'Grasa', value: 'GREASE' },
  { label: 'Pasta', value: 'PASTE' },
  { label: 'Spray', value: 'SPRAY' },
  { label: 'Refrigerante', value: 'COOLANT' },
]

const baseOptions = [
  { label: 'Mineral', value: 'MINERAL' },
  { label: 'Sintético', value: 'SYNTHETIC' },
  { label: 'Semi-sintético', value: 'SEMI_SYNTHETIC' },
]

const parameterOptions = [
  { label: t('oilThresholds.params.VISCOSITY_40'), value: 'VISCOSITY_40' },
  { label: t('oilThresholds.params.VISCOSITY_100'), value: 'VISCOSITY_100' },
  { label: t('oilThresholds.params.TAN'), value: 'TAN' },
  { label: t('oilThresholds.params.TBN'), value: 'TBN' },
  { label: t('oilThresholds.params.WATER'), value: 'WATER' },
  { label: t('oilThresholds.params.ISO_CLEANLINESS'), value: 'ISO_CLEANLINESS' },
  { label: t('oilThresholds.params.FE'), value: 'FE' },
  { label: t('oilThresholds.params.CU'), value: 'CU' },
  { label: t('oilThresholds.params.CR'), value: 'CR' },
  { label: t('oilThresholds.params.AL'), value: 'AL' },
  { label: t('oilThresholds.params.SI'), value: 'SI' },
]

function parameterLabel(param: string) {
  return parameterOptions.find(o => o.value === param)?.label || param
}

const columns: QTableColumn<Lubricant>[] = [
  { name: 'brand', label: 'Marca', field: 'brand', align: 'left' },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
  { name: 'specification', label: 'Especificación', field: 'specification', align: 'left' },
  { name: 'lubricant_type', label: 'Tipo', field: 'lubricant_type', align: 'left' },
  { name: 'base_type', label: 'Base', field: 'base_type', align: 'left' },
  { name: 'viscosity_grade', label: 'Viscosidad', field: 'viscosity_grade', align: 'left' },
  { name: 'is_active', label: 'Activo', field: 'is_active', align: 'center', format: (v: boolean) => v ? 'Sí' : 'No' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

async function load() {
  loading.value = true
  try {
    const { data } = await lubricationApi.lubricants({ page_size: 200 })
    const d = data as { results?: Lubricant[] } | Lubricant[]
    rows.value = Array.isArray(d) ? d : (d.results || [])
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = {
    name: '', brand: '', specification: '',
    lubricant_type: 'OIL', base_type: 'MINERAL',
    application: '', is_active: true,
  }
  dialog.value = true
}

function openEdit(row: Lubricant) {
  editing.value = row
  form.value = { ...row }
  dialog.value = true
}

async function save() {
  if (!form.value.name?.trim() || !form.value.brand?.trim() || !form.value.specification?.trim()) {
    $q.notify({ type: 'negative', message: 'Nombre, marca y especificación son obligatorios.' })
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await lubricationApi.updateLubricant(editing.value.id, form.value as Record<string, unknown>)
      $q.notify({ type: 'positive', message: 'Lubricante actualizado' })
    } else {
      await lubricationApi.createLubricant(form.value as Record<string, unknown>)
      $q.notify({ type: 'positive', message: 'Lubricante creado' })
    }
    dialog.value = false
    await load()
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: unknown } })?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries((detail as Record<string, unknown>) || {})
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function remove(row: Lubricant) {
  $q.dialog({
    title: 'Eliminar lubricante', message: `¿Eliminar "${row.name}"?`, cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await lubricationApi.deleteLubricant(row.id)
      $q.notify({ type: 'positive', message: 'Lubricante eliminado' })
      await load()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar (puede estar en uso)' })
    }
  })
}

// ---------------- Thresholds ----------------
const thresholdDialog = ref(false)
const thresholdLubricant = ref<Lubricant | null>(null)
const editingThreshold = ref<OilThreshold | null>(null)
const thresholdForm = ref<OilThresholdPayload>({})

async function openThresholds(row: Lubricant) {
  thresholdLubricant.value = row
  editingThreshold.value = null
  thresholdForm.value = blankThresholdForm()
  thresholdDialog.value = true
  await thresholdStore.fetchByLubricant(row.id)
}

function blankThresholdForm(): OilThresholdPayload {
  return {
    parameter: 'TAN',
    warning_min: null,
    warning_max: null,
    critical_min: null,
    critical_max: null,
    unit: '',
  }
}

function startThresholdEdit(item: OilThreshold) {
  editingThreshold.value = item
  thresholdForm.value = {
    parameter: item.parameter,
    warning_min: item.warning_min ?? null,
    warning_max: item.warning_max ?? null,
    critical_min: item.critical_min ?? null,
    critical_max: item.critical_max ?? null,
    unit: item.unit,
  }
}

function cancelThresholdEdit() {
  editingThreshold.value = null
  thresholdForm.value = blankThresholdForm()
}

function hasAnyThreshold(payload: OilThresholdPayload): boolean {
  return [payload.warning_min, payload.warning_max, payload.critical_min, payload.critical_max]
    .some(v => v !== null && v !== undefined && v !== '')
}

function _numOrNull(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : null
}

// Client-side order check — the backend enforces the same rule, but this
// avoids the 400 round-trip during the demo. Order: critical_min <=
// warning_min <= warning_max <= critical_max (when present).
const thresholdOrderingError = computed<string | null>(() => {
  const p = thresholdForm.value
  const cMin = _numOrNull(p.critical_min)
  const wMin = _numOrNull(p.warning_min)
  const wMax = _numOrNull(p.warning_max)
  const cMax = _numOrNull(p.critical_max)
  const ordered: number[] = []
  for (const v of [cMin, wMin, wMax, cMax]) {
    if (v === null) continue
    if (ordered.length && v < ordered[ordered.length - 1]) {
      return t('oilThresholds.validation.ordering')
    }
    ordered.push(v)
  }
  return null
})

async function saveThreshold() {
  const lubricant = thresholdLubricant.value
  if (!lubricant) return
  if (!thresholdForm.value.unit || !thresholdForm.value.parameter) {
    $q.notify({ type: 'negative', message: t('oilThresholds.validation.unitRequired') })
    return
  }
  if (!hasAnyThreshold(thresholdForm.value)) {
    $q.notify({ type: 'negative', message: t('oilThresholds.validation.atLeastOne') })
    return
  }
  if (thresholdOrderingError.value) {
    $q.notify({ type: 'negative', message: thresholdOrderingError.value })
    return
  }
  try {
    if (editingThreshold.value) {
      await thresholdStore.updateThreshold(editingThreshold.value.id, thresholdForm.value)
      $q.notify({ type: 'positive', message: t('oilThresholds.updated') })
    } else {
      await thresholdStore.createThreshold(lubricant.id, thresholdForm.value)
      $q.notify({ type: 'positive', message: t('oilThresholds.created') })
    }
    cancelThresholdEdit()
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: unknown } })?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries((detail as Record<string, unknown>) || {})
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || t('oilThresholds.saveError') })
  }
}

async function removeThreshold(item: OilThreshold) {
  $q.dialog({
    title: t('oilThresholds.removeTitle'),
    message: t('oilThresholds.removeConfirm', { parameter: parameterLabel(item.parameter) }),
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await thresholdStore.removeThreshold(item.id)
      $q.notify({ type: 'positive', message: t('oilThresholds.removed') })
      if (editingThreshold.value?.id === item.id) cancelThresholdEdit()
    } catch {
      $q.notify({ type: 'negative', message: t('oilThresholds.saveError') })
    }
  })
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'lubrication' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="water_drop" class="q-mr-sm" />
        Catálogo de lubricantes
      </div>
      <q-space />
      <q-btn color="primary" icon="add" label="Nuevo lubricante" no-caps @click="openCreate" />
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
            <q-btn
              v-if="canManageThresholds"
              flat dense round icon="rule"
              :title="t('oilThresholds.manage')"
              @click="openThresholds(props.row)"
            />
            <q-btn flat dense round icon="edit" @click="openEdit(props.row)" />
            <q-btn flat dense round icon="delete" color="negative" @click="remove(props.row)" />
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 460px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar lubricante' : 'Nuevo lubricante' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input v-model="form.brand" class="col" label="Marca *" outlined dense />
            <q-input v-model="form.name" class="col" label="Nombre *" outlined dense />
          </div>
          <q-input v-model="form.specification" label="Especificación *" outlined dense />
          <div class="row q-col-gutter-sm">
            <q-select v-model="form.lubricant_type" :options="typeOptions" emit-value map-options class="col" label="Tipo" outlined dense />
            <q-select v-model="form.base_type" :options="baseOptions" emit-value map-options class="col" label="Base" outlined dense />
          </div>
          <q-input v-model="form.viscosity_grade" label="Grado de viscosidad" outlined dense />
          <q-input v-model="form.application" label="Aplicación" outlined dense />
          <div class="row q-col-gutter-sm">
            <q-input v-model.number="form.operating_temp_min" class="col" label="Temp. mín (°C)" type="number" outlined dense />
            <q-input v-model.number="form.operating_temp_max" class="col" label="Temp. máx (°C)" type="number" outlined dense />
          </div>
          <q-input v-model="form.safety_datasheet_url" label="URL de hoja de seguridad" outlined dense />
          <q-toggle v-model="form.is_active" label="Activo" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="thresholdDialog" persistent>
      <q-card style="min-width: 720px; max-width: 90vw">
        <q-card-section>
          <div class="text-h6">
            <q-icon name="rule" class="q-mr-sm" />
            {{ t('oilThresholds.title') }}
          </div>
          <div class="text-caption text-grey-7">
            {{ thresholdLubricant?.brand }} — {{ thresholdLubricant?.name }}
          </div>
        </q-card-section>

        <q-card-section>
          <q-markup-table dense flat separator="horizontal" bordered>
            <thead>
              <tr>
                <th class="text-left">{{ t('oilThresholds.columns.parameter') }}</th>
                <th class="text-right">{{ t('oilThresholds.columns.criticalMin') }}</th>
                <th class="text-right">{{ t('oilThresholds.columns.warningMin') }}</th>
                <th class="text-right">{{ t('oilThresholds.columns.warningMax') }}</th>
                <th class="text-right">{{ t('oilThresholds.columns.criticalMax') }}</th>
                <th class="text-left">{{ t('oilThresholds.columns.unit') }}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              <tr v-if="thresholdStore.items.length === 0">
                <td colspan="7" class="text-center text-grey-6 q-py-md">
                  {{ t('oilThresholds.empty') }}
                </td>
              </tr>
              <tr v-for="item in thresholdStore.items" :key="item.id">
                <td>{{ parameterLabel(item.parameter) }}</td>
                <td class="text-right">{{ item.critical_min ?? '—' }}</td>
                <td class="text-right">{{ item.warning_min ?? '—' }}</td>
                <td class="text-right">{{ item.warning_max ?? '—' }}</td>
                <td class="text-right">{{ item.critical_max ?? '—' }}</td>
                <td>{{ item.unit }}</td>
                <td class="text-right">
                  <q-btn flat dense round icon="edit" size="sm" @click="startThresholdEdit(item)" />
                  <q-btn flat dense round icon="delete" size="sm" color="negative" @click="removeThreshold(item)" />
                </td>
              </tr>
            </tbody>
          </q-markup-table>
        </q-card-section>

        <q-card-section class="q-gutter-sm bg-grey-1">
          <div class="text-subtitle2">
            {{ editingThreshold ? t('oilThresholds.editRow') : t('oilThresholds.addRow') }}
          </div>
          <div class="row q-col-gutter-sm">
            <q-select
              v-model="thresholdForm.parameter" :options="parameterOptions"
              emit-value map-options class="col-4" outlined dense
              :label="t('oilThresholds.columns.parameter')"
            />
            <q-input
              v-model="thresholdForm.unit" class="col-3" outlined dense
              :label="t('oilThresholds.columns.unit') + ' *'"
            />
          </div>
          <div class="row q-col-gutter-sm">
            <q-input
              v-model="thresholdForm.critical_min" class="col" outlined dense type="number"
              :label="t('oilThresholds.columns.criticalMin')"
              :error="!!thresholdOrderingError"
            />
            <q-input
              v-model="thresholdForm.warning_min" class="col" outlined dense type="number"
              :label="t('oilThresholds.columns.warningMin')"
              :error="!!thresholdOrderingError"
            />
            <q-input
              v-model="thresholdForm.warning_max" class="col" outlined dense type="number"
              :label="t('oilThresholds.columns.warningMax')"
              :error="!!thresholdOrderingError"
            />
            <q-input
              v-model="thresholdForm.critical_max" class="col" outlined dense type="number"
              :label="t('oilThresholds.columns.criticalMax')"
              :error="!!thresholdOrderingError"
            />
          </div>
          <q-banner
            v-if="thresholdOrderingError"
            dense rounded class="bg-negative text-white q-mt-sm"
            icon="error"
          >
            {{ thresholdOrderingError }}
          </q-banner>
        </q-card-section>

        <q-card-actions align="right">
          <q-btn v-if="editingThreshold" flat :label="t('common.cancel')" @click="cancelThresholdEdit" />
          <q-btn flat :label="t('common.close')" v-close-popup />
          <q-btn
            color="primary" :loading="thresholdStore.saving"
            :disable="!!thresholdOrderingError"
            :label="editingThreshold ? t('common.save') : t('common.add')"
            @click="saveThreshold"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
