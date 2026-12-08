<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ScadaTag, ScadaTagPayload } from '@/api/scadaTags'
import type { ScadaMeasurementType } from '@/types/domain'
import equipmentApi from '@/api/equipment'
import { useScadaSourceStore } from '@/stores/scadaSources'
import { useScadaTagStore } from '@/stores/scadaTags'
import { useUnitOfMeasureStore } from '@/stores/unitsOfMeasure'

const props = defineProps<{
  companyFilter?: string
  // When embedded in the PLATFORM_ADMIN tenant view, the parent already
  // has a scoped equipment list (from the tenant snapshot) and passes it
  // in; this keeps the admin flow self-contained without a second call
  // to /equipment/?company=<id> (which the regular endpoint doesn't
  // expose to cross-tenant callers).
  equipmentList?: Array<{ id: string; code: string; name: string }>
}>()

const { t } = useI18n()
const $q = useQuasar()
const store = useScadaTagStore()
const sourceStore = useScadaSourceStore()
const unitStore = useUnitOfMeasureStore()
const embedded = computed(() => !!props.companyFilter)

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<ScadaTag | null>(null)
const form = ref<ScadaTagPayload & { id?: string }>({})
const equipmentOptions = ref<Array<{ id: string; code: string; name: string }>>([])

const MEASUREMENT_TYPES: ScadaMeasurementType[] = [
  'TEMPERATURE', 'PRESSURE', 'VIBRATION', 'FLOW', 'LEVEL',
  'CURRENT', 'VOLTAGE', 'POWER', 'SPEED', 'POSITION', 'STATUS', 'OTHER',
]

const columns = computed<QTableColumn<ScadaTag>[]>(() => [
  { name: 'equipment_code', label: t('settings.scadaTag.equipment'), field: 'equipment_code', align: 'left', sortable: true },
  { name: 'tag_name', label: t('settings.scadaTag.tagName'), field: 'tag_name', align: 'left', sortable: true },
  { name: 'description', label: t('common.description'), field: 'description', align: 'left' },
  { name: 'source_system_code', label: t('settings.scadaTag.source'), field: 'source_system_code', align: 'left' },
  { name: 'measurement_type', label: t('settings.scadaTag.measurementType'), field: 'measurement_type', align: 'left' },
  { name: 'unit_symbol', label: t('settings.scadaTag.unit'), field: 'unit_symbol', align: 'left' },
  { name: 'alarm_count', label: t('settings.scadaTag.alarmCount'), field: 'alarm_count', align: 'right' },
  {
    name: 'is_active', label: t('common.active'), field: 'is_active', align: 'center',
    format: (v: boolean) => (v ? t('common.yes') : t('common.no')),
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
])

const activeSources = computed(() => sourceStore.items.filter((s) => s.is_active))
const activeUnits = computed(() => unitStore.items.filter((u) => u.is_active))

function equipmentLabel(eq: unknown): string {
  if (!eq || typeof eq !== 'object') return ''
  const e = eq as { code?: string; name?: string }
  return e.code || e.name || ''
}

function sourceLabel(src: unknown): string {
  if (!src || typeof src !== 'object') return ''
  const s = src as { name?: string }
  return s.name || ''
}

function unitLabel(unit: unknown): string {
  if (!unit || typeof unit !== 'object') return ''
  const u = unit as { symbol?: string; name?: string }
  if (!u.symbol && !u.name) return ''
  return `${u.symbol || ''} — ${u.name || ''}`.replace(/^ — |— $/, '').trim()
}

async function load() {
  const params: Record<string, unknown> = {}
  if (includeInactive.value) params.include_inactive = 'true'
  if (props.companyFilter) params.company = props.companyFilter
  await store.fetchList(params)
}

async function preloadOptions() {
  // In embedded/admin mode the parent supplies a tenant-scoped equipment
  // list; skip the tenant API call (which would be company-scoped to the
  // admin user's own company, not the tenant we're viewing).
  if (props.equipmentList) {
    equipmentOptions.value = props.equipmentList.map(
      (e) => ({ id: e.id, code: e.code, name: e.name }),
    )
  } else {
    try {
      const { data } = await equipmentApi.list({ page_size: 500 })
      const results = Array.isArray(data) ? data : (data as { results?: unknown[] })?.results || []
      equipmentOptions.value = (results as Array<{ id: string; code: string; name: string }>).map(
        (e) => ({ id: e.id, code: e.code, name: e.name }),
      )
    } catch {
      equipmentOptions.value = []
    }
  }
  const sourceParams: Record<string, unknown> = {}
  if (props.companyFilter) sourceParams.company = props.companyFilter
  await Promise.all([
    sourceStore.fetchList(sourceParams),
    unitStore.fetchList(),
  ])
}

function openCreate() {
  editing.value = null
  form.value = {
    equipment: '', source_system: '', tag_name: '',
    description: '', measurement_type: 'OTHER' as ScadaMeasurementType,
    unit_of_measure: null, is_active: true,
  }
  dialog.value = true
}

function openEdit(row: ScadaTag) {
  editing.value = row
  form.value = {
    id: row.id, equipment: row.equipment, source_system: row.source_system,
    tag_name: row.tag_name, description: row.description || '',
    measurement_type: row.measurement_type,
    unit_of_measure: row.unit_of_measure ?? null, is_active: row.is_active,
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
  const payload: ScadaTagPayload = { ...form.value }
  if (props.companyFilter) payload.company = props.companyFilter
  try {
    if (editing.value) {
      await store.updateItem(editing.value.id, payload)
      $q.notify({ type: 'positive', message: t('common.saved') })
    } else {
      await store.createItem(payload)
      $q.notify({ type: 'positive', message: t('common.created') })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: ScadaTag) {
  $q.dialog({
    title: t('settings.scadaTag.deactivateTitle'),
    message: t('settings.scadaTag.deactivateConfirm', { name: row.tag_name }),
    cancel: true, persistent: true,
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

async function reactivate(row: ScadaTag) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: t('common.saved') })
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

const showingCount = computed(() => store.items.length)

onMounted(async () => {
  await Promise.all([load(), preloadOptions()])
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <template v-if="!embedded">
        <q-btn flat dense round icon="arrow_back" :to="{ name: 'settings' }" class="q-mr-sm" />
        <div class="text-h5 text-weight-bold">
          <q-icon name="label" class="q-mr-sm" />
          {{ t('settings.scadaTag.title') }}
        </div>
      </template>
      <q-space />
      <q-toggle v-model="includeInactive" :label="t('common.showInactive')" @update:model-value="load" />
      <q-btn
        class="q-ml-md" color="primary" icon="add"
        :label="t('settings.scadaTag.new')" no-caps @click="openCreate"
      />
    </div>

    <q-banner rounded dense class="bg-blue-1 text-primary q-mb-md">
      <template #avatar><q-icon name="info" /></template>
      {{ t('settings.scadaTag.helpBanner') }}
    </q-banner>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} {{ t('settings.scadaTag.countLabel') }}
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
      <q-card style="min-width: 640px; max-width: 720px">
        <q-card-section>
          <div class="text-h6">
            {{ editing ? t('settings.scadaTag.edit') : t('settings.scadaTag.new') }}
          </div>
          <div class="text-caption text-grey-6">
            {{ t('settings.scadaTag.dialogSubtitle') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-select
              class="col-6"
              v-model="form.equipment"
              :options="equipmentOptions"
              option-value="id"
              :option-label="equipmentLabel"
              emit-value map-options
              :label="t('settings.scadaTag.equipment') + ' *'"
              outlined dense
              :disable="!!editing"
            />
            <q-select
              class="col-6"
              v-model="form.source_system"
              :options="activeSources"
              option-value="id"
              :option-label="sourceLabel"
              emit-value map-options
              :label="t('settings.scadaTag.source') + ' *'"
              outlined dense
            />
          </div>
          <div class="row q-col-gutter-sm">
            <q-input
              class="col-6" v-model="form.tag_name"
              :label="t('settings.scadaTag.tagName') + ' *'"
              outlined dense :disable="!!editing"
              hint="ej: temp_aceite_lub_entrada"
            />
            <q-select
              class="col-6"
              v-model="form.measurement_type"
              :options="MEASUREMENT_TYPES"
              :label="t('settings.scadaTag.measurementType')"
              outlined dense
            />
          </div>
          <q-input v-model="form.description" :label="t('common.description')" outlined dense />
          <q-select
            v-model="form.unit_of_measure"
            :options="activeUnits"
            option-value="id"
            :option-label="unitLabel"
            emit-value map-options
            :label="t('settings.scadaTag.unit')"
            outlined dense clearable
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
