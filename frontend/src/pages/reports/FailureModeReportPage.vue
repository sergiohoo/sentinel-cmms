<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import apiClient from '@/api/client'
import type {
  FailureModeCategory,
  FailureModeEquipmentRow,
  FailureModeRow,
} from '@/api/reports'
import FailureModeCategoryDonut from '@/components/dashboard/FailureModeCategoryDonut.vue'
import FailureModeParetoChart from '@/components/dashboard/FailureModeParetoChart.vue'
import { useFailureModeReportStore } from '@/stores/failureModeReport'

interface SelectOption { id: string; code?: string; name: string }

const { t } = useI18n()
const $q = useQuasar()
const store = useFailureModeReportStore()

const periodOptions = computed(() => [
  { label: t('reports.failureModes.period.7'), value: 7 },
  { label: t('reports.failureModes.period.30'), value: 30 },
  { label: t('reports.failureModes.period.90'), value: 90 },
])
const period = ref(30)
const divisionId = ref<string | null>(null)
const equipmentId = ref<string | null>(null)

const divisions = ref<SelectOption[]>([])
const equipments = ref<SelectOption[]>([])

async function loadDivisions() {
  try {
    const { data } = await apiClient.get<any>('/divisions/', { params: { page_size: 100 } })
    divisions.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    divisions.value = []
  }
}

async function loadEquipments() {
  try {
    const { data } = await apiClient.get<any>('/equipment/', { params: { page_size: 200 } })
    equipments.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    equipments.value = []
  }
}

async function reload() {
  try {
    await store.fetch({
      period: period.value,
      division: divisionId.value ?? undefined,
      equipment: equipmentId.value ?? undefined,
    })
  } catch {
    $q.notify({ type: 'negative', message: t('common.error') })
  }
}

watch([period, divisionId, equipmentId], () => {
  void reload()
})

onMounted(() => {
  void Promise.all([loadDivisions(), loadEquipments(), reload()])
})

const paretoColumns: QTableColumn<FailureModeRow>[] = [
  {
    name: 'code',
    label: t('reports.failureModes.code'),
    field: 'code',
    align: 'left',
    sortable: true,
  },
  {
    name: 'description',
    label: t('reports.failureModes.description'),
    field: 'description',
    align: 'left',
  },
  {
    name: 'category',
    label: t('reports.failureModes.category'),
    field: (row: FailureModeRow) => t(`reports.failureModes.categories.${row.category}`),
    align: 'left',
  },
  {
    name: 'count',
    label: t('reports.failureModes.count'),
    field: 'count',
    align: 'right',
    sortable: true,
  },
  {
    name: 'share_pct',
    label: t('reports.failureModes.share'),
    field: 'share_pct',
    align: 'right',
    format: (val: number) => `${val.toFixed(1)}%`,
  },
  {
    name: 'mttr',
    label: t('reports.failureModes.mttr'),
    field: 'mttr_hours',
    align: 'right',
    format: (val: number | null) => (val == null ? '—' : `${val.toFixed(1)} h`),
  },
]

const equipmentColumns: QTableColumn<FailureModeEquipmentRow>[] = [
  {
    name: 'code',
    label: t('reports.failureModes.equipmentCode'),
    field: 'code',
    align: 'left',
    sortable: true,
  },
  {
    name: 'name',
    label: t('reports.failureModes.equipmentName'),
    field: 'name',
    align: 'left',
  },
  {
    name: 'wo_count',
    label: t('reports.failureModes.correctiveWOs'),
    field: 'wo_count',
    align: 'right',
    sortable: true,
  },
  {
    name: 'mtbf',
    label: t('reports.failureModes.mtbf'),
    field: 'mtbf_hours',
    align: 'right',
    format: (val: number | null) => (val == null ? '—' : `${val.toFixed(0)} h`),
  },
  {
    name: 'top_mode',
    label: t('reports.failureModes.topMode'),
    field: (row: FailureModeEquipmentRow) =>
      row.top_mode_code ? `${row.top_mode_code} — ${row.top_mode_description ?? ''}` : '—',
    align: 'left',
  },
]

function escapeCsvField(value: unknown): string {
  const str = value == null ? '' : String(value)
  if (/[",\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`
  }
  return str
}

function downloadCsv() {
  const rows = store.data?.top_failure_modes ?? []
  if (!rows.length) {
    $q.notify({ type: 'info', message: t('reports.failureModes.empty') })
    return
  }
  const header = [
    t('reports.failureModes.code'),
    t('reports.failureModes.description'),
    t('reports.failureModes.category'),
    t('reports.failureModes.count'),
    t('reports.failureModes.share'),
    t('reports.failureModes.mttr'),
  ]
  const lines = [header.map(escapeCsvField).join(',')]
  for (const row of rows) {
    lines.push([
      row.code,
      row.description,
      t(`reports.failureModes.categories.${row.category as FailureModeCategory}`),
      row.count,
      `${row.share_pct.toFixed(1)}%`,
      row.mttr_hours == null ? '' : `${row.mttr_hours.toFixed(1)} h`,
    ].map(escapeCsvField).join(','))
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `failure-modes_${new Date().toISOString().slice(0, 10)}.csv`
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div>
    <div class="row items-center justify-between q-mb-md">
      <div>
        <div class="text-h4 text-weight-bold">{{ t('reports.failureModes.title') }}</div>
        <div class="text-caption text-grey-7">{{ t('reports.failureModes.subtitle') }}</div>
      </div>
      <q-btn
        outline color="primary"
        icon="download"
        :label="t('reports.failureModes.exportCsv')"
        :disable="!store.data?.top_failure_modes?.length"
        @click="downloadCsv"
      />
    </div>

    <q-card flat bordered class="q-mb-lg">
      <q-card-section class="row q-col-gutter-md items-end">
        <div class="col-12 col-sm-4 col-md-3">
          <q-select
            v-model="period"
            :options="periodOptions"
            option-value="value"
            option-label="label"
            emit-value
            map-options
            outlined
            dense
            :label="t('reports.failureModes.period.label')"
          />
        </div>
        <div class="col-12 col-sm-4 col-md-4">
          <q-select
            v-model="divisionId"
            :options="[{ id: null, name: t('reports.failureModes.allDivisions') } as any, ...divisions]"
            option-value="id"
            option-label="name"
            emit-value
            map-options
            clearable
            outlined
            dense
            :label="t('reports.failureModes.division')"
          />
        </div>
        <div class="col-12 col-sm-4 col-md-5">
          <q-select
            v-model="equipmentId"
            :options="[{ id: null, code: '', name: t('reports.failureModes.allEquipments') } as any, ...equipments]"
            :option-value="(opt: any) => opt?.id ?? null"
            :option-label="(opt: any) => (opt?.code ? `${opt.code} — ${opt.name}` : opt?.name ?? '')"
            emit-value
            map-options
            clearable
            outlined
            dense
            :label="t('reports.failureModes.equipment')"
          />
        </div>
      </q-card-section>
    </q-card>

    <div v-if="store.loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="store.data">
      <!-- Summary chips -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-12 col-sm-4">
          <q-card class="fit">
            <q-card-section>
              <div class="text-overline text-grey-7">{{ t('reports.failureModes.totalCorrective') }}</div>
              <div class="text-h4 text-weight-bold text-primary">{{ store.data.total_corrective_wos }}</div>
              <div class="text-caption text-grey-6">
                {{ t('reports.failureModes.inWindow', { days: store.data.period_days }) }}
              </div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-sm-4">
          <q-card class="fit">
            <q-card-section>
              <div class="text-overline text-grey-7">{{ t('reports.failureModes.classified') }}</div>
              <div class="text-h4 text-weight-bold text-positive">{{ store.data.classified_count }}</div>
              <div class="text-caption text-grey-6">
                {{ t('reports.failureModes.classifiedHint') }}
              </div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-sm-4">
          <q-card class="fit">
            <q-card-section>
              <div class="text-overline text-grey-7">{{ t('reports.failureModes.unclassified') }}</div>
              <div
                class="text-h4 text-weight-bold"
                :class="store.data.unclassified_count > 0 ? 'text-warning' : 'text-grey-6'"
              >
                {{ store.data.unclassified_count }}
              </div>
              <div class="text-caption text-grey-6">
                {{ t('reports.failureModes.unclassifiedHint') }}
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Pareto -->
      <q-card class="q-mb-lg">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-sm">
            {{ t('reports.failureModes.paretoTitle') }}
          </div>
          <FailureModeParetoChart :modes="store.data.top_failure_modes" />
        </q-card-section>
      </q-card>

      <div class="row q-col-gutter-md q-mb-lg">
        <!-- Top modes table -->
        <div class="col-12 col-md-7">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-sm">
                {{ t('reports.failureModes.tableTitle') }}
              </div>
              <q-table
                flat dense
                :rows="store.data.top_failure_modes"
                :columns="paretoColumns"
                row-key="failure_code_id"
                :pagination="{ rowsPerPage: 10 }"
              />
            </q-card-section>
          </q-card>
        </div>
        <!-- Category donut -->
        <div class="col-12 col-md-5">
          <q-card class="fit">
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-sm">
                {{ t('reports.failureModes.byCategoryTitle') }}
              </div>
              <FailureModeCategoryDonut :categories="store.data.by_category" />
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- By equipment -->
      <q-card>
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-sm">
            {{ t('reports.failureModes.byEquipmentTitle') }}
          </div>
          <q-table
            flat dense
            :rows="store.data.by_equipment"
            :columns="equipmentColumns"
            row-key="equipment_id"
            :pagination="{ rowsPerPage: 10 }"
          />
        </q-card-section>
      </q-card>
    </template>

    <q-banner v-else class="bg-negative text-white">
      {{ t('common.error') }}
    </q-banner>
  </div>
</template>
