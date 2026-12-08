<script setup lang="ts">
import { LineChart } from 'echarts/charts'
import {
  GridComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useQuasar } from 'quasar'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import VChart from 'vue-echarts'

import alertsApi, { type AlertRecord } from '@/api/alerts'
import { useScadaAlarmStore, type ScadaAlarmPayload } from '@/stores/scadaAlarms'
import { useScadaReadingsStore } from '@/stores/scadaReadings'
import { useScadaSourceStore } from '@/stores/scadaSources'
import { useScadaTagStore } from '@/stores/scadaTags'
import { useUnitOfMeasureStore } from '@/stores/unitsOfMeasure'
import type {
  ScadaAlarmConfig, ScadaAlarmType, ScadaMeasurementType, ScadaTag,
} from '@/types/domain'

use([CanvasRenderer, LineChart, TitleComponent, TooltipComponent, GridComponent])

const props = defineProps<{
  equipmentId: string
  canEdit: boolean
}>()

const { t, locale } = useI18n()
const $q = useQuasar()
const store = useScadaAlarmStore()
const readingsStore = useScadaReadingsStore()
const tagStore = useScadaTagStore()
const sourceStore = useScadaSourceStore()
const unitStore = useUnitOfMeasureStore()
const dialog = ref(false)
const editing = ref<ScadaAlarmConfig | null>(null)
const saving = ref(false)

const selectedTag = ref<string>('')
const activeAlerts = ref<AlertRecord[]>([])
const refreshTimer = ref<ReturnType<typeof setInterval> | null>(null)
const REFRESH_MS = 10_000

// Inline-create-tag dialog (opened from the alarm dialog when the
// superintendent needs a tag that doesn't exist yet).
const newTagDialog = ref(false)
const newTagSaving = ref(false)
const newTag = ref<{
  source_system: string
  tag_name: string
  description: string
  measurement_type: ScadaMeasurementType
  unit_of_measure: string | null
}>({
  source_system: '',
  tag_name: '',
  description: '',
  measurement_type: 'OTHER',
  unit_of_measure: null,
})

const MEASUREMENT_TYPES: ScadaMeasurementType[] = [
  'TEMPERATURE', 'PRESSURE', 'VIBRATION', 'FLOW', 'LEVEL',
  'CURRENT', 'VOLTAGE', 'POWER', 'SPEED', 'POSITION', 'STATUS', 'OTHER',
]

function blankForm(): ScadaAlarmPayload {
  // scada_tag intentionally omitted so the q-select renders the placeholder
  // instead of trying to resolve an empty-string id against the options
  // list (which would render "undefined" via the option-label function).
  return {
    description: '',
    alarm_type: 'HIGH',
    alarm_value: 0,
    trip_value: null,
    unit_of_measure: null,
    is_active: true,
  }
}

function tagLabel(tag: unknown): string {
  if (!tag || typeof tag !== 'object') return ''
  const t = tag as ScadaTag
  if (!t.tag_name) return ''
  return t.unit_symbol ? `${t.tag_name} (${t.unit_symbol})` : t.tag_name
}

function unitLabel(unit: unknown): string {
  if (!unit || typeof unit !== 'object') return ''
  const u = unit as { symbol?: string; name?: string }
  if (!u.symbol && !u.name) return ''
  return `${u.symbol || ''} — ${u.name || ''}`.replace(/^ — |— $/, '').trim()
}

function sourceLabel(src: unknown): string {
  if (!src || typeof src !== 'object') return ''
  const s = src as { name?: string }
  return s.name || ''
}

const form = ref<ScadaAlarmPayload>(blankForm())

const equipmentTags = computed(() =>
  tagStore.items.filter((tag) => tag.equipment === props.equipmentId),
)

const activeEquipmentTags = computed(() =>
  equipmentTags.value.filter((tag) => tag.is_active),
)

const selectedTagDetail = computed<ScadaTag | undefined>(() =>
  equipmentTags.value.find((tag) => tag.id === form.value.scada_tag),
)

async function refreshCatalogs() {
  await Promise.all([
    tagStore.fetchByEquipment(props.equipmentId, { include_inactive: 'true' }),
    sourceStore.fetchList(),
    unitStore.fetchList(),
  ])
}

function openCreate() {
  editing.value = null
  form.value = blankForm()
  void refreshCatalogs()
  dialog.value = true
}

function openEdit(row: ScadaAlarmConfig) {
  editing.value = row
  form.value = {
    scada_tag: row.scada_tag,
    description: row.description,
    alarm_type: row.alarm_type as ScadaAlarmType,
    alarm_value: row.alarm_value,
    trip_value: row.trip_value ?? null,
    unit_of_measure: row.unit_of_measure ?? null,
    is_active: row.is_active,
  }
  void refreshCatalogs()
  dialog.value = true
}

async function save() {
  if (!form.value.scada_tag) {
    $q.notify({ type: 'negative', message: t('predictive.scada.tagRequired') })
    return
  }
  saving.value = true
  try {
    if (editing.value?.id) {
      await store.updateAlarm(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: t('common.saved') })
    } else {
      await store.createAlarm(form.value)
      $q.notify({ type: 'positive', message: t('common.created') })
    }
    dialog.value = false
  } catch (err) {
    const detail = (err as { response?: { data?: unknown } })?.response?.data
    $q.notify({ type: 'negative', message: JSON.stringify(detail) || t('common.saveError') })
  } finally {
    saving.value = false
  }
}

async function remove(row: ScadaAlarmConfig) {
  $q.dialog({
    title: t('common.confirm'),
    message: t('predictive.scada.confirmDelete', { parameter: row.parameter }),
    cancel: true,
  }).onOk(async () => {
    await store.removeAlarm(row.id)
    $q.notify({ type: 'positive', message: t('common.deleted') })
  })
}

// -- Inline-create-tag ------------------------------------------------------

function openNewTagDialog() {
  newTag.value = {
    source_system: sourceStore.items.find((s) => s.is_active)?.id || '',
    tag_name: '',
    description: '',
    measurement_type: 'OTHER',
    unit_of_measure: null,
  }
  newTagDialog.value = true
}

async function saveNewTag() {
  if (!newTag.value.source_system || !newTag.value.tag_name.trim()) {
    $q.notify({ type: 'negative', message: t('predictive.scada.newTagMissing') })
    return
  }
  newTagSaving.value = true
  try {
    const created = await tagStore.createItem({
      equipment: props.equipmentId,
      source_system: newTag.value.source_system,
      tag_name: newTag.value.tag_name.trim(),
      description: newTag.value.description.trim(),
      measurement_type: newTag.value.measurement_type,
      unit_of_measure: newTag.value.unit_of_measure,
      is_active: true,
    })
    // Select the new tag in the alarm form.
    form.value.scada_tag = created.id
    // Mirror description if the alarm dialog has none yet.
    if (!form.value.description) form.value.description = created.description || ''
    newTagDialog.value = false
    $q.notify({ type: 'positive', message: t('predictive.scada.newTagCreated') })
  } catch (err) {
    const detail = (err as { response?: { data?: unknown } })?.response?.data
    $q.notify({ type: 'negative', message: JSON.stringify(detail) || t('common.saveError') })
  } finally {
    newTagSaving.value = false
  }
}

// -- Live readings + sparkline (unchanged from before) ----------------------

const tagOptions = computed(() => {
  const tags = new Set<string>()
  for (const row of store.items) tags.add(row.parameter)
  for (const r of readingsStore.items) tags.add(r.tag_name)
  return Array.from(tags).sort()
})

const readingsRows = computed(() => readingsStore.items.slice(0, 20))

const sparklinePoints = computed(() => {
  if (!selectedTag.value) return []
  const pts = readingsStore.items
    .filter((r) => r.tag_name === selectedTag.value)
    .slice()
    .sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime())
  return pts.map((r) => ({
    t: r.timestamp,
    v: typeof r.value === 'string' ? Number(r.value) : r.value,
  }))
})

const sparklineOption = computed(() => {
  const cfg = store.items.find((a) => a.parameter === selectedTag.value)
  const markLines: Array<Record<string, unknown>> = []
  if (cfg?.alarm_value != null) {
    markLines.push({
      yAxis: Number(cfg.alarm_value),
      lineStyle: { color: '#F57F17', type: 'dashed' },
      label: { formatter: t('scada.readings.chartAlarm'), fontSize: 10 },
    })
  }
  if (cfg?.trip_value != null) {
    markLines.push({
      yAxis: Number(cfg.trip_value),
      lineStyle: { color: '#C62828', type: 'dashed' },
      label: { formatter: t('scada.readings.chartTrip'), fontSize: 10 },
    })
  }
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 16, top: 24, bottom: 24 },
    xAxis: {
      type: 'category',
      data: sparklinePoints.value.map((p) => formatTimeShort(p.t)),
      axisLabel: { fontSize: 10 },
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 10 },
    },
    series: [
      {
        type: 'line',
        name: selectedTag.value,
        smooth: true,
        showSymbol: false,
        data: sparklinePoints.value.map((p) => p.v),
        lineStyle: { width: 2, color: '#1565C0' },
        itemStyle: { color: '#1565C0' },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(21,101,192,0.3)' },
              { offset: 1, color: 'rgba(21,101,192,0.02)' },
            ],
          },
        },
        markLine: markLines.length ? { silent: true, data: markLines } : undefined,
      },
    ],
  }
})

function severityBadgeColor(sev?: string | null): string {
  if (sev === 'CRITICAL') return 'negative'
  if (sev === 'WARNING' || sev === 'ALERT') return 'warning'
  return 'grey'
}

function formatTimeShort(iso: string): string {
  const d = new Date(iso)
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return d.toLocaleTimeString(localeCode, { hour: '2-digit', minute: '2-digit' })
}

function formatTimeFull(iso: string): string {
  const d = new Date(iso)
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return d.toLocaleString(localeCode, {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

async function refreshReadings() {
  await readingsStore.fetchByEquipment(props.equipmentId, undefined, 100)
  if (!selectedTag.value && tagOptions.value.length) {
    selectedTag.value = tagOptions.value[0]
  }
}

async function refreshAlerts() {
  try {
    const { data } = await alertsApi.list({ category: 'SCADA', is_resolved: 'false' })
    const list = Array.isArray(data) ? data : data?.results || []
    activeAlerts.value = list.filter(
      (a: AlertRecord) => (a as Record<string, unknown>).equipment === props.equipmentId,
    )
  } catch {
    activeAlerts.value = []
  }
}

async function refreshAll() {
  await Promise.all([refreshReadings(), refreshAlerts()])
}

function startPolling() {
  stopPolling()
  refreshTimer.value = setInterval(refreshAll, REFRESH_MS)
}

function stopPolling() {
  if (refreshTimer.value) {
    clearInterval(refreshTimer.value)
    refreshTimer.value = null
  }
}

watch(
  () => props.equipmentId,
  async (id) => {
    if (!id) return
    readingsStore.reset()
    selectedTag.value = ''
    await Promise.all([
      store.fetchByEquipment(id),
      tagStore.fetchByEquipment(id, { include_inactive: 'true' }),
      refreshAll(),
    ])
    if (!selectedTag.value && tagOptions.value.length) {
      selectedTag.value = tagOptions.value[0]
    }
  },
  { immediate: true },
)

onMounted(() => {
  startPolling()
})

onBeforeUnmount(() => {
  stopPolling()
})
</script>

<template>
  <div>
    <!-- Active alert banner -->
    <q-banner
      v-if="activeAlerts.length"
      class="bg-negative text-white q-mb-md"
      rounded
    >
      <template #avatar>
        <q-icon name="warning" />
      </template>
      <div class="text-subtitle2">
        {{ t('scada.readings.activeAlertBanner', { count: activeAlerts.length }) }}
      </div>
      <div v-for="a in activeAlerts" :key="a.id" class="text-caption">
        {{ a.title }}
      </div>
    </q-banner>

    <div class="row items-center q-mb-sm">
      <div class="text-subtitle2 text-grey-7">{{ t('predictive.scada.subtitle') }}</div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary"
        icon="add"
        :label="t('predictive.scada.add')"
        no-caps
        unelevated
        @click="openCreate"
      />
    </div>

    <q-table
      :rows="store.items"
      row-key="id"
      :loading="store.loading"
      flat bordered
      :no-data-label="t('predictive.scada.empty')"
      :rows-per-page-options="[0]"
      hide-pagination
    >
      <template #header>
        <q-tr>
          <q-th>{{ t('predictive.scada.parameter') }}</q-th>
          <q-th>{{ t('predictive.scada.description') }}</q-th>
          <q-th>{{ t('predictive.scada.alarmType') }}</q-th>
          <q-th class="text-right">{{ t('predictive.scada.alarmValue') }}</q-th>
          <q-th class="text-right">{{ t('predictive.scada.tripValue') }}</q-th>
          <q-th>{{ t('predictive.scada.unit') }}</q-th>
          <q-th>{{ t('predictive.scada.source') }}</q-th>
          <q-th>{{ t('common.status') }}</q-th>
          <q-th v-if="canEdit" class="text-right">{{ t('common.actions') }}</q-th>
        </q-tr>
      </template>
      <template #body="props">
        <q-tr :props="props" :class="{ 'text-grey-6': !props.row.is_active }">
          <q-td>{{ props.row.parameter }}</q-td>
          <q-td>{{ props.row.description }}</q-td>
          <q-td>
            <q-badge
              :color="['HIGH_HIGH', 'LOW_LOW'].includes(props.row.alarm_type) ? 'negative' : 'warning'"
            >
              {{ props.row.alarm_type }}
            </q-badge>
          </q-td>
          <q-td class="text-right">{{ props.row.alarm_value }}</q-td>
          <q-td class="text-right">{{ props.row.trip_value ?? '—' }}</q-td>
          <q-td>{{ props.row.unit_symbol || props.row.unit || '—' }}</q-td>
          <q-td>{{ props.row.source_system || '—' }}</q-td>
          <q-td>
            <q-badge :color="props.row.is_active ? 'secondary' : 'grey'">
              {{ props.row.is_active ? t('common.active') : t('common.inactive') }}
            </q-badge>
          </q-td>
          <q-td v-if="canEdit" class="text-right">
            <q-btn flat dense icon="edit" :aria-label="t('common.edit')" @click="openEdit(props.row)" />
            <q-btn
              flat dense icon="delete"
              color="negative"
              :aria-label="t('common.delete')"
              :disable="!props.row.is_active"
              @click="remove(props.row)"
            />
          </q-td>
        </q-tr>
      </template>
    </q-table>

    <!-- Live readings widget -->
    <div class="row items-center q-mt-lg q-mb-sm">
      <div class="text-subtitle2 text-grey-7">{{ t('scada.readings.title') }}</div>
      <q-space />
      <q-select
        v-if="tagOptions.length"
        v-model="selectedTag"
        :options="tagOptions"
        :label="t('scada.readings.tag')"
        dense outlined
        style="min-width: 200px;"
      />
      <q-btn
        flat dense round icon="refresh"
        class="q-ml-sm"
        :loading="readingsStore.loading"
        :aria-label="t('common.refresh')"
        @click="refreshAll"
      />
    </div>

    <div v-if="!readingsStore.items.length" class="text-grey-5 q-py-md text-center">
      {{ t('scada.readings.empty') }}
    </div>

    <div v-else class="row q-col-gutter-md">
      <div class="col-12 col-md-5">
        <q-table
          :rows="readingsRows"
          row-key="id"
          flat bordered dense
          :rows-per-page-options="[0]"
          hide-pagination
          :no-data-label="t('scada.readings.empty')"
        >
          <template #header>
            <q-tr>
              <q-th>{{ t('scada.readings.time') }}</q-th>
              <q-th>{{ t('scada.readings.tag') }}</q-th>
              <q-th class="text-right">{{ t('scada.readings.value') }}</q-th>
              <q-th>{{ t('scada.readings.severity') }}</q-th>
            </q-tr>
          </template>
          <template #body="rp">
            <q-tr :props="rp">
              <q-td>{{ formatTimeFull(rp.row.timestamp) }}</q-td>
              <q-td class="text-weight-medium">{{ rp.row.tag_name }}</q-td>
              <q-td class="text-right">{{ rp.row.value }} {{ rp.row.unit || '' }}</q-td>
              <q-td>
                <q-badge v-if="rp.row.severity" :color="severityBadgeColor(rp.row.severity)">
                  {{ rp.row.severity }}
                </q-badge>
                <span v-else class="text-grey-6">—</span>
              </q-td>
            </q-tr>
          </template>
        </q-table>
      </div>
      <div class="col-12 col-md-7">
        <div v-if="selectedTag && sparklinePoints.length">
          <div class="text-caption text-grey-6 q-mb-xs">
            {{ t('scada.readings.sparkline', { tag: selectedTag }) }}
          </div>
          <v-chart :option="sparklineOption" autoresize style="height: 240px;" />
        </div>
        <div v-else class="text-grey-5 q-py-lg text-center">
          {{ t('scada.readings.noSparkline') }}
        </div>
      </div>
    </div>

    <!-- Alarm configuration dialog -->
    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 560px; max-width: 680px">
        <q-card-section class="row items-center q-pb-none">
          <div class="text-h6">
            {{ editing ? t('predictive.scada.edit') : t('predictive.scada.add') }}
          </div>
          <q-space />
          <q-btn icon="close" flat round dense v-close-popup />
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm items-end">
            <q-select
              class="col"
              v-model="form.scada_tag"
              :options="activeEquipmentTags"
              option-value="id"
              :option-label="tagLabel"
              emit-value map-options
              :label="t('predictive.scada.tagField') + ' *'"
              :placeholder="t('predictive.scada.tagPlaceholder')"
              dense outlined clearable
              :hint="selectedTagDetail ? (selectedTagDetail.description || selectedTagDetail.tag_name) : t('predictive.scada.tagHint')"
            />
            <q-btn
              flat dense icon="add"
              color="primary"
              :label="t('predictive.scada.newTag')"
              no-caps
              @click="openNewTagDialog"
              style="margin-bottom: 4px;"
            />
          </div>
          <q-input v-model="form.description" :label="t('predictive.scada.description')" dense outlined />
          <div class="row q-col-gutter-sm">
            <q-select
              class="col-6"
              v-model="form.alarm_type"
              :options="[
                { label: 'HIGH', value: 'HIGH' },
                { label: 'HIGH_HIGH', value: 'HIGH_HIGH' },
                { label: 'LOW', value: 'LOW' },
                { label: 'LOW_LOW', value: 'LOW_LOW' },
              ]"
              emit-value map-options
              :label="t('predictive.scada.alarmType')"
              dense outlined
            />
            <q-input
              class="col-3" v-model="form.alarm_value"
              :label="t('predictive.scada.alarmValue')"
              dense outlined type="number" step="any"
            />
            <q-input
              class="col-3" v-model="form.trip_value"
              :label="t('predictive.scada.tripValue')"
              dense outlined type="number" step="any"
            />
          </div>
          <q-banner
            v-if="selectedTagDetail"
            rounded dense class="bg-grey-2 text-grey-9"
          >
            <div class="text-caption">
              <strong>{{ t('predictive.scada.source') }}:</strong>
              {{ selectedTagDetail.source_system_name || '—' }}
              &nbsp;·&nbsp;
              <strong>{{ t('predictive.scada.unit') }}:</strong>
              {{ selectedTagDetail.unit_symbol || '—' }}
            </div>
          </q-banner>
          <q-toggle v-model="form.is_active" :label="t('common.active')" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary" :label="t('common.save')"
            :loading="saving" :disable="!form.scada_tag"
            @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Inline create tag dialog -->
    <q-dialog v-model="newTagDialog" persistent>
      <q-card style="min-width: 520px">
        <q-card-section>
          <div class="text-h6">{{ t('predictive.scada.newTag') }}</div>
          <div class="text-caption text-grey-6">
            {{ t('predictive.scada.newTagHint') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-model="newTag.source_system"
            :options="sourceStore.items.filter((s) => s.is_active)"
            option-value="id"
            :option-label="sourceLabel"
            emit-value map-options
            :label="t('settings.scadaTag.source') + ' *'"
            dense outlined
          />
          <q-input
            v-model="newTag.tag_name"
            :label="t('settings.scadaTag.tagName') + ' *'"
            dense outlined hint="ej: temp_aceite_lub_entrada"
          />
          <q-input
            v-model="newTag.description"
            :label="t('common.description')"
            dense outlined
          />
          <div class="row q-col-gutter-sm">
            <q-select
              class="col-6"
              v-model="newTag.measurement_type"
              :options="MEASUREMENT_TYPES"
              :label="t('settings.scadaTag.measurementType')"
              dense outlined
            />
            <q-select
              class="col-6"
              v-model="newTag.unit_of_measure"
              :options="unitStore.items.filter((u) => u.is_active)"
              option-value="id"
              :option-label="unitLabel"
              emit-value map-options
              :label="t('settings.scadaTag.unit')"
              dense outlined clearable
            />
          </div>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary" :label="t('common.save')"
            :loading="newTagSaving" @click="saveNewTag"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
