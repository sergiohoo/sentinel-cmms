<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'
import type { ChecklistResponseHistoryItem } from '@/api/history'
import { useHistoryStore } from '@/stores/history'

interface EquipmentOption { id: string; code: string; name: string }

const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const historyStore = useHistoryStore()

const equipmentOptions = ref<EquipmentOption[]>([])

const filters = ref<{
  equipment: string | null
  date_from: string | null
  date_to: string | null
  is_within_spec: boolean | null
}>({
  equipment: null,
  date_from: null,
  date_to: null,
  is_within_spec: null,
})

const columns: QTableColumn<ChecklistResponseHistoryItem>[] = [
  {
    name: 'completed_at', label: t('history.checklist.columns.completedAt'),
    field: 'completed_at', align: 'left', sortable: true,
    format: (v: string) => new Date(v).toLocaleString(locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'),
  },
  {
    name: 'wo_number', label: t('history.checklist.columns.workOrder'),
    field: 'wo_number', align: 'left',
  },
  {
    name: 'equipment_code', label: t('history.checklist.columns.equipment'),
    field: (row) => row.equipment_code ? `${row.equipment_code} – ${row.equipment_name ?? ''}` : '—',
    align: 'left',
  },
  {
    name: 'template', label: t('history.checklist.columns.step'),
    field: (row) => row.template?.description, align: 'left',
  },
  {
    name: 'value', label: t('history.checklist.columns.value'), align: 'left',
    field: (row) => {
      if (row.value_numeric !== null && row.value_numeric !== undefined) return String(row.value_numeric)
      if (row.value_check !== null && row.value_check !== undefined) return row.value_check ? '✓' : '✗'
      return row.value_text || '—'
    },
  },
  {
    name: 'is_within_spec', label: t('history.checklist.columns.inSpec'),
    field: 'is_within_spec', align: 'center',
    format: (v: boolean | null) => v === null ? '—' : v ? '✓' : '✗',
  },
  {
    name: 'completed_by_name', label: t('history.checklist.columns.technician'),
    field: 'completed_by_name', align: 'left',
    format: (v) => v || '—',
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

async function loadEquipment() {
  try {
    const { data } = await apiClient.get<any>('/equipment/', { params: { page_size: 200 } })
    const list = Array.isArray(data) ? data : (data.results || [])
    equipmentOptions.value = list.map((e: any) => ({ id: e.id, code: e.code, name: e.name }))
  } catch {
    equipmentOptions.value = []
  }
}

async function load() {
  const params: Record<string, unknown> = {}
  if (filters.value.equipment) params.equipment = filters.value.equipment
  if (filters.value.date_from) params.date_from = filters.value.date_from
  if (filters.value.date_to) params.date_to = filters.value.date_to
  if (filters.value.is_within_spec !== null) params.is_within_spec = filters.value.is_within_spec
  try {
    await historyStore.fetchChecklistResponses(params)
  } catch {
    $q.notify({ type: 'negative', message: t('common.error') })
  }
}

function openWorkOrder(row: ChecklistResponseHistoryItem) {
  if (row.work_order) router.push({ name: 'work-order-detail', params: { id: row.work_order } })
}

function clearFilters() {
  filters.value = { equipment: null, date_from: null, date_to: null, is_within_spec: null }
  void load()
}

watch(
  () => [filters.value.equipment, filters.value.is_within_spec],
  () => { void load() },
)

onMounted(async () => {
  await loadEquipment()
  await load()
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <div class="text-h5 text-weight-bold">
        <q-icon name="history_edu" class="q-mr-sm" />
        {{ t('history.checklist.title') }}
      </div>
      <q-space />
      <q-btn flat no-caps icon="refresh" :label="t('common.refresh')" @click="load" />
    </div>

    <q-card flat bordered class="q-mb-md">
      <q-card-section class="row q-col-gutter-md items-end">
        <q-select
          class="col-12 col-md-4"
          v-model="filters.equipment"
          :options="equipmentOptions.map(e => ({ label: `${e.code} – ${e.name}`, value: e.id }))"
          emit-value map-options clearable
          :label="t('history.checklist.filters.equipment')"
          outlined dense
        />
        <q-input
          class="col-6 col-md-3"
          v-model="filters.date_from"
          :label="t('history.checklist.filters.dateFrom')"
          type="date" outlined dense clearable
          @update:model-value="load"
        />
        <q-input
          class="col-6 col-md-3"
          v-model="filters.date_to"
          :label="t('history.checklist.filters.dateTo')"
          type="date" outlined dense clearable
          @update:model-value="load"
        />
        <q-select
          class="col-6 col-md-2"
          v-model="filters.is_within_spec"
          :options="[
            { label: t('common.all'), value: null },
            { label: t('history.checklist.filters.inSpecYes'), value: true },
            { label: t('history.checklist.filters.inSpecNo'), value: false },
          ]"
          emit-value map-options
          :label="t('history.checklist.filters.inSpec')"
          outlined dense
        />
        <q-btn
          class="col-auto"
          flat color="grey-7" no-caps icon="filter_alt_off"
          :label="t('common.clearFilters')"
          @click="clearFilters"
        />
      </q-card-section>
    </q-card>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ historyStore.totalChecklistResponses }} {{ t('history.checklist.totalSuffix') }}
      </q-card-section>
      <q-separator />
      <q-table
        :rows="historyStore.checklistResponses"
        :columns="columns"
        row-key="id"
        :loading="historyStore.loading"
        :pagination="{ rowsPerPage: 25 }"
        flat dense
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="open_in_new" @click="openWorkOrder(scope.row)">
              <q-tooltip>{{ t('history.checklist.openWo') }}</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>
  </div>
</template>
