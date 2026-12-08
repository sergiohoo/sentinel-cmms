<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import predictiveApi from '@/api/predictive'
import { useMeasurementPointStore, type MeasurementPointPayload } from '@/stores/measurementPoints'
import type { MeasurementAlarmType, PredictiveMeasurementPoint } from '@/types/domain'

interface Technique {
  id: string
  code: string
  name: string
}

const props = defineProps<{
  equipmentId: string
  canEdit: boolean
}>()

const { t } = useI18n()
const $q = useQuasar()
const store = useMeasurementPointStore()
const techniques = ref<Technique[]>([])
const dialog = ref(false)
const editing = ref<PredictiveMeasurementPoint | null>(null)
const saving = ref(false)

type FormShape = MeasurementPointPayload & {
  alarm_type: MeasurementAlarmType
}

function blankForm(): FormShape {
  return {
    equipment: props.equipmentId,
    technique: techniques.value[0]?.id,
    name: '',
    code: '',
    parameter: '',
    unit: '',
    alarm_type: 'UPPER',
    measurement_frequency_days: 30,
    is_active: true,
    normal_min: null,
    normal_max: null,
    warning_value: null,
    critical_value: null,
    warning_low: null,
    warning_high: null,
    critical_low: null,
    critical_high: null,
  }
}

const form = ref<FormShape>(blankForm())

async function load() {
  await Promise.all([
    store.fetchByEquipment(props.equipmentId),
    loadTechniques(),
  ])
}

async function loadTechniques() {
  const { data } = await predictiveApi.techniques()
  techniques.value = Array.isArray(data) ? (data as Technique[]) : ((data as { results?: Technique[] })?.results || [])
}

function openCreate() {
  editing.value = null
  form.value = blankForm()
  dialog.value = true
}

function openEdit(row: PredictiveMeasurementPoint) {
  editing.value = row
  form.value = {
    equipment: props.equipmentId,
    technique: row.technique,
    name: row.name,
    code: row.code,
    parameter: row.parameter ?? '',
    unit: row.unit ?? '',
    direction: row.direction ?? '',
    alarm_type: (row.alarm_type as MeasurementAlarmType) || 'UPPER',
    measurement_frequency_days: row.measurement_frequency_days ?? 30,
    is_active: row.is_active ?? true,
    normal_min: row.normal_min ?? null,
    normal_max: row.normal_max ?? null,
    warning_value: row.warning_value ?? null,
    critical_value: row.critical_value ?? null,
    warning_low: row.warning_low ?? null,
    warning_high: row.warning_high ?? null,
    critical_low: row.critical_low ?? null,
    critical_high: row.critical_high ?? null,
  }
  dialog.value = true
}

function cleanPayload(src: FormShape): MeasurementPointPayload {
  const p = { ...src } as Record<string, unknown>
  if (src.alarm_type === 'RANGE') {
    p.warning_value = null
    p.critical_value = null
  } else {
    p.warning_low = null
    p.warning_high = null
    p.critical_low = null
    p.critical_high = null
  }
  return p as MeasurementPointPayload
}

function _n(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const x = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(x) ? x : null
}

// Client-side ordering check — mirrors predictive/serializers.py validate().
// Backend still enforces the rule; this short-circuits the 400 round-trip
// so the demo doesn't flash a raw error message.
const thresholdError = computed<string | null>(() => {
  const f = form.value
  const nMin = _n(f.normal_min)
  const nMax = _n(f.normal_max)
  if (nMin !== null && nMax !== null && nMin > nMax) {
    return t('predictive.points.validation.orderingUpper')
  }
  if (f.alarm_type === 'UPPER') {
    const w = _n(f.warning_value)
    const c = _n(f.critical_value)
    const chain = [nMin, nMax, w, c].filter((v): v is number => v !== null)
    for (let i = 1; i < chain.length; i++) {
      if (chain[i] < chain[i - 1]) return t('predictive.points.validation.orderingUpper')
    }
    // warning must be > normal_max (strict) and critical > warning (strict) when both set.
    if (nMax !== null && w !== null && w <= nMax) return t('predictive.points.validation.orderingUpper')
    if (w !== null && c !== null && c <= w) return t('predictive.points.validation.orderingUpper')
  } else if (f.alarm_type === 'LOWER') {
    const w = _n(f.warning_value)
    const c = _n(f.critical_value)
    const chain = [c, w, nMin, nMax].filter((v): v is number => v !== null)
    for (let i = 1; i < chain.length; i++) {
      if (chain[i] < chain[i - 1]) return t('predictive.points.validation.orderingLower')
    }
    if (w !== null && c !== null && c >= w) return t('predictive.points.validation.orderingLower')
    if (nMin !== null && w !== null && w >= nMin) return t('predictive.points.validation.orderingLower')
  } else if (f.alarm_type === 'RANGE') {
    const cLow = _n(f.critical_low)
    const wLow = _n(f.warning_low)
    const wHigh = _n(f.warning_high)
    const cHigh = _n(f.critical_high)
    const chain = [cLow, wLow, nMin, nMax, wHigh, cHigh].filter((v): v is number => v !== null)
    for (let i = 1; i < chain.length; i++) {
      if (chain[i] < chain[i - 1]) return t('predictive.points.validation.orderingRange')
    }
    // strict inequality between adjacent bounds on the same side.
    if (cLow !== null && wLow !== null && wLow <= cLow) return t('predictive.points.validation.orderingRange')
    if (wLow !== null && nMin !== null && nMin <= wLow) return t('predictive.points.validation.orderingRange')
    if (nMax !== null && wHigh !== null && wHigh <= nMax) return t('predictive.points.validation.orderingRange')
    if (wHigh !== null && cHigh !== null && cHigh <= wHigh) return t('predictive.points.validation.orderingRange')
  }
  return null
})

async function save() {
  if (thresholdError.value) {
    $q.notify({ type: 'negative', message: thresholdError.value })
    return
  }
  saving.value = true
  try {
    const payload = cleanPayload(form.value)
    if (editing.value?.id) {
      await store.updatePoint(editing.value.id, payload)
      $q.notify({ type: 'positive', message: t('common.saved') })
    } else {
      await store.createPoint(payload)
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

async function remove(row: PredictiveMeasurementPoint) {
  if (!row.id) return
  $q.dialog({
    title: t('common.confirm'),
    message: t('predictive.points.confirmDelete', { code: row.code }),
    cancel: true,
  }).onOk(async () => {
    await store.removePoint(row.id as string)
    $q.notify({ type: 'positive', message: t('common.deleted') })
  })
}

function formatThresholds(p: PredictiveMeasurementPoint): string {
  if (p.alarm_type === 'RANGE') {
    const parts = []
    if (p.critical_low != null) parts.push(`cL ${p.critical_low}`)
    if (p.warning_low != null) parts.push(`wL ${p.warning_low}`)
    if (p.normal_min != null || p.normal_max != null) parts.push(`N ${p.normal_min ?? ''}–${p.normal_max ?? ''}`)
    if (p.warning_high != null) parts.push(`wH ${p.warning_high}`)
    if (p.critical_high != null) parts.push(`cH ${p.critical_high}`)
    return parts.join(' · ')
  }
  const parts = []
  if (p.normal_min != null || p.normal_max != null) parts.push(`N ${p.normal_min ?? ''}–${p.normal_max ?? ''}`)
  if (p.warning_value != null) parts.push(`W ${p.warning_value}`)
  if (p.critical_value != null) parts.push(`C ${p.critical_value}`)
  return parts.join(' · ')
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-sm">
      <div class="text-subtitle2 text-grey-7">{{ t('predictive.points.subtitle') }}</div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary"
        icon="add"
        :label="t('predictive.points.add')"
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
      :no-data-label="t('predictive.points.empty')"
      :rows-per-page-options="[0]"
      hide-pagination
    >
      <template #header>
        <q-tr>
          <q-th>{{ t('predictive.points.code') }}</q-th>
          <q-th>{{ t('predictive.points.name') }}</q-th>
          <q-th>{{ t('predictive.points.technique') }}</q-th>
          <q-th>{{ t('predictive.points.parameter') }}</q-th>
          <q-th>{{ t('predictive.points.alarmType') }}</q-th>
          <q-th>{{ t('predictive.points.thresholds') }}</q-th>
          <q-th>{{ t('common.status') }}</q-th>
          <q-th v-if="canEdit" class="text-right">{{ t('common.actions') }}</q-th>
        </q-tr>
      </template>
      <template #body="props">
        <q-tr :props="props" :class="{ 'text-grey-6': !props.row.is_active }">
          <q-td>{{ props.row.code }}</q-td>
          <q-td>{{ props.row.name }}</q-td>
          <q-td>{{ props.row.technique_code || props.row.technique_name || '—' }}</q-td>
          <q-td>{{ props.row.parameter }} ({{ props.row.unit }})</q-td>
          <q-td>{{ props.row.alarm_type }}</q-td>
          <q-td class="text-caption">{{ formatThresholds(props.row) }}</q-td>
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

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 540px; max-width: 640px">
        <q-card-section class="row items-center q-pb-none">
          <div class="text-h6">
            {{ editing ? t('predictive.points.edit') : t('predictive.points.add') }}
          </div>
          <q-space />
          <q-btn icon="close" flat round dense v-close-popup />
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input class="col-6" v-model="form.code" :label="t('predictive.points.code')" dense outlined />
            <q-input class="col-6" v-model="form.name" :label="t('predictive.points.name')" dense outlined />
          </div>
          <q-select
            v-model="form.technique"
            :options="techniques.map(t => ({ label: `${t.code} — ${t.name}`, value: t.id }))"
            emit-value map-options
            :label="t('predictive.points.technique')"
            dense outlined
          />
          <div class="row q-col-gutter-sm">
            <q-input class="col-6" v-model="form.parameter" :label="t('predictive.points.parameter')" dense outlined />
            <q-input class="col-6" v-model="form.unit" :label="t('predictive.points.unit')" dense outlined />
          </div>
          <div class="row q-col-gutter-sm">
            <q-select
              class="col-6"
              v-model="form.alarm_type"
              :options="[
                { label: t('predictive.points.alarmTypeUpper'), value: 'UPPER' },
                { label: t('predictive.points.alarmTypeLower'), value: 'LOWER' },
                { label: t('predictive.points.alarmTypeRange'), value: 'RANGE' },
              ]"
              emit-value map-options
              :label="t('predictive.points.alarmType')"
              dense outlined
            />
            <q-input
              class="col-6"
              v-model.number="form.measurement_frequency_days"
              type="number"
              :label="t('predictive.points.frequency')"
              dense outlined
            />
          </div>

          <q-separator />

          <div class="row q-col-gutter-sm">
            <q-input class="col-6" v-model="form.normal_min" :label="t('predictive.points.normalMin')" dense outlined type="number" step="any" />
            <q-input class="col-6" v-model="form.normal_max" :label="t('predictive.points.normalMax')" dense outlined type="number" step="any" />
          </div>

          <template v-if="form.alarm_type !== 'RANGE'">
            <div class="row q-col-gutter-sm">
              <q-input class="col-6" v-model="form.warning_value" :label="t('predictive.points.warningValue')" dense outlined type="number" step="any" />
              <q-input class="col-6" v-model="form.critical_value" :label="t('predictive.points.criticalValue')" dense outlined type="number" step="any" />
            </div>
          </template>
          <template v-else>
            <div class="text-caption text-grey-7">{{ t('predictive.points.rangeHint') }}</div>
            <div class="row q-col-gutter-sm">
              <q-input class="col-6" v-model="form.warning_low" :label="t('predictive.points.warningLow')" dense outlined type="number" step="any" />
              <q-input class="col-6" v-model="form.warning_high" :label="t('predictive.points.warningHigh')" dense outlined type="number" step="any" />
            </div>
            <div class="row q-col-gutter-sm">
              <q-input class="col-6" v-model="form.critical_low" :label="t('predictive.points.criticalLow')" dense outlined type="number" step="any" />
              <q-input class="col-6" v-model="form.critical_high" :label="t('predictive.points.criticalHigh')" dense outlined type="number" step="any" />
            </div>
          </template>

          <q-toggle v-model="form.is_active" :label="t('common.active')" />
          <q-banner
            v-if="thresholdError"
            dense rounded class="bg-negative text-white q-mt-sm"
            icon="error"
          >
            {{ thresholdError }}
          </q-banner>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="t('common.save')"
            :loading="saving"
            :disable="!!thresholdError"
            @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
