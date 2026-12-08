<script setup lang="ts">
import lubricationApi from '@/api/lubrication'
import type { OilAnalysisThreshold, OilSample } from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

type OilFieldCondition = 'NORMAL' | 'ALERT' | 'CRITICAL'
type OilResultFieldKey =
  | 'viscosity_40'
  | 'viscosity_100'
  | 'tan_value'
  | 'tbn_value'
  | 'water_content_pct'
  | 'iso_cleanliness'
  | 'fe_ppm'
  | 'cu_ppm'
  | 'cr_ppm'
  | 'al_ppm'
  | 'si_ppm'
  | 'pb_ppm'
  | 'sn_ppm'

interface OilResultForm {
  viscosity_40: number | string | null
  viscosity_100: number | string | null
  tan_value: number | string | null
  tbn_value: number | string | null
  water_content_pct: number | string | null
  iso_cleanliness: string
  fe_ppm: number | string | null
  cu_ppm: number | string | null
  cr_ppm: number | string | null
  al_ppm: number | string | null
  si_ppm: number | string | null
  pb_ppm: number | string | null
  sn_ppm: number | string | null
  ferrography_notes: string
}

interface OilInputField {
  key: OilResultFieldKey
  label: string
  unit: string
  param: string | null
  type: 'number' | 'text'
}

const { t } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const submitting = ref(false)
const sample = ref<OilSample | null>(null)
const thresholds = ref<OilAnalysisThreshold[]>([])
const conditionColors: Record<OilFieldCondition, string> = {
  NORMAL: 'positive',
  ALERT: 'warning',
  CRITICAL: 'negative',
}

const form = ref<OilResultForm>({
  viscosity_40: null,
  viscosity_100: null,
  tan_value: null,
  tbn_value: null,
  water_content_pct: null,
  iso_cleanliness: '',
  fe_ppm: null,
  cu_ppm: null,
  cr_ppm: null,
  al_ppm: null,
  si_ppm: null,
  pb_ppm: null,
  sn_ppm: null,
  ferrography_notes: '',
})

async function loadSample(): Promise<void> {
  loading.value = true

  try {
    const sampleId = String(route.params.id ?? '')
    if (!sampleId) {
      sample.value = null
      thresholds.value = []
      return
    }

    const { data } = await lubricationApi.getOilAnalysis(sampleId)
    sample.value = data
    thresholds.value = data.thresholds ?? []

    for (const key of Object.keys(form.value) as Array<keyof OilResultForm>) {
      const value = data[key]
      if (typeof value === 'string' || typeof value === 'number') {
        assignFormValue(key, value as OilResultForm[typeof key])
      }
    }
  } catch {
    sample.value = null
    thresholds.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadSample()
})

const resultFields = computed<OilInputField[]>(() => [
  { key: 'viscosity_40', label: t('oilAnalysis.charts.viscosity40'), unit: 'cSt', param: 'VISCOSITY_40', type: 'number' },
  { key: 'viscosity_100', label: t('oilAnalysis.charts.viscosity100'), unit: 'cSt', param: 'VISCOSITY_100', type: 'number' },
  { key: 'tan_value', label: 'TAN (Total Acid Number)', unit: 'mg KOH/g', param: 'TAN', type: 'number' },
  { key: 'tbn_value', label: 'TBN (Total Base Number)', unit: 'mg KOH/g', param: 'TBN', type: 'number' },
  { key: 'water_content_pct', label: t('oilAnalysis.charts.water'), unit: '%', param: 'WATER', type: 'number' },
  { key: 'iso_cleanliness', label: 'ISO Cleanliness', unit: '', param: 'ISO_CLEANLINESS', type: 'text' },
  { key: 'fe_ppm', label: `${t('oilAnalysis.charts.iron')} (Fe)`, unit: 'ppm', param: 'FE', type: 'number' },
  { key: 'cu_ppm', label: `${t('oilAnalysis.charts.copper')} (Cu)`, unit: 'ppm', param: 'CU', type: 'number' },
  { key: 'cr_ppm', label: `${t('oilAnalysis.charts.chromium')} (Cr)`, unit: 'ppm', param: 'CR', type: 'number' },
  { key: 'al_ppm', label: `${t('oilAnalysis.charts.aluminum')} (Al)`, unit: 'ppm', param: 'AL', type: 'number' },
  { key: 'si_ppm', label: `${t('oilAnalysis.charts.silicon')} (Si)`, unit: 'ppm', param: 'SI', type: 'number' },
  { key: 'pb_ppm', label: `${t('oilAnalysis.charts.lead')} (Pb)`, unit: 'ppm', param: null, type: 'number' },
  { key: 'sn_ppm', label: `${t('oilAnalysis.charts.tin')} (Sn)`, unit: 'ppm', param: null, type: 'number' },
])

function assignFormValue<Key extends keyof OilResultForm>(key: Key, value: OilResultForm[Key]): void {
  form.value[key] = value
}

function getThreshold(paramName: string): OilAnalysisThreshold | undefined {
  return thresholds.value.find((threshold) => threshold.parameter === paramName)
}

function getFieldCondition(field: OilInputField): OilFieldCondition | null {
  const rawValue = form.value[field.key]
  if (rawValue == null || rawValue === '') return null
  if (!field.param) return 'NORMAL'

  const threshold = getThreshold(field.param)
  if (!threshold) return 'NORMAL'

  const numericValue = Number.parseFloat(String(rawValue))
  if (Number.isNaN(numericValue)) return null

  if (threshold.critical_max != null && numericValue > Number.parseFloat(String(threshold.critical_max))) return 'CRITICAL'
  if (threshold.critical_min != null && numericValue < Number.parseFloat(String(threshold.critical_min))) return 'CRITICAL'
  if (threshold.warning_max != null && numericValue > Number.parseFloat(String(threshold.warning_max))) return 'ALERT'
  if (threshold.warning_min != null && numericValue < Number.parseFloat(String(threshold.warning_min))) return 'ALERT'
  return 'NORMAL'
}

const overallCondition = computed<OilFieldCondition>(() => {
  let worst: OilFieldCondition = 'NORMAL'
  const priority: Record<OilFieldCondition, number> = { NORMAL: 0, ALERT: 1, CRITICAL: 2 }

  for (const field of resultFields.value) {
    const condition = getFieldCondition(field)
    if (condition && priority[condition] > priority[worst]) {
      worst = condition
    }
  }

  return worst
})

function getErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response
    if (response?.data?.detail) {
      return response.data.detail
    }
  }

  return t('common.error')
}

async function submitResults(): Promise<void> {
  if (!sample.value) {
    return
  }

  submitting.value = true

  try {
    const payload: Record<string, string | number> = {}

    for (const [key, value] of Object.entries(form.value) as Array<[keyof OilResultForm, OilResultForm[keyof OilResultForm]]>) {
      if (value !== null && value !== '') {
        payload[String(key)] = value
      }
    }

    const { data } = await lubricationApi.loadResults(sample.value.id, payload)
    sample.value = data

    $q.notify({
      type: data.overall_condition === 'CRITICAL' ? 'negative' : data.overall_condition === 'ALERT' ? 'warning' : 'positive',
      message: `${t('oilAnalysis.resultsLoaded')} — ${t('oilAnalysis.condition')}: ${data.overall_condition}`,
    })

    await router.push({ name: 'oil-analysis-detail', params: { id: sample.value.id } })
  } catch (error) {
    $q.notify({ type: 'negative', message: getErrorMessage(error) })
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="sample">
      <!-- Header -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-h6 text-weight-bold">{{ t('oilAnalysis.loadResults') }}: {{ sample.sample_number }}</div>
          <div class="text-body2 text-grey-7">
            {{ sample.equipment_code }} — {{ sample.equipment_name }} | {{ sample.point_name }}
          </div>
        </q-card-section>
      </q-card>

      <!-- Overall condition indicator (real-time) -->
      <q-banner
        :class="overallCondition === 'CRITICAL' ? 'bg-red-1' : overallCondition === 'ALERT' ? 'bg-amber-1' : 'bg-green-1'"
        class="q-mb-md" rounded
      >
        <template #avatar>
          <q-icon
            :name="overallCondition === 'CRITICAL' ? 'error' : overallCondition === 'ALERT' ? 'warning' : 'check_circle'"
            :color="conditionColors[overallCondition]"
          />
        </template>
        {{ t('oilAnalysis.evaluatedCondition') }}: <strong>{{ overallCondition }}</strong>
      </q-banner>

      <!-- Results form -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('oilAnalysis.labValues') }}</div>
          <div class="row q-col-gutter-md">
            <div v-for="field in resultFields" :key="field.key" class="col-12 col-sm-6 col-md-4">
              <q-input
                v-model="form[field.key]"
                :label="`${field.label} (${field.unit})`"
                :type="field.type" outlined dense
              >
                <template #append>
                  <q-icon
                    v-if="getFieldCondition(field)"
                    :name="getFieldCondition(field) === 'NORMAL' ? 'check_circle' : getFieldCondition(field) === 'CRITICAL' ? 'error' : 'warning'"
                    :color="conditionColors[getFieldCondition(field)]"
                    size="20px"
                  />
                </template>
                <template #hint v-if="field.param && getThreshold(field.param)">
                  <span class="text-caption">
                    W: {{ getThreshold(field.param).warning_max || '—' }} |
                    C: {{ getThreshold(field.param).critical_max || '—' }}
                  </span>
                </template>
              </q-input>
            </div>
          </div>
        </q-card-section>

        <q-separator />

        <q-card-section>
          <q-input
            v-model="form.ferrography_notes"
            :label="t('oilAnalysis.ferrographyNotes')"
            type="textarea" outlined rows="2"
          />
        </q-card-section>

        <q-card-actions class="q-pa-md">
          <q-space />
          <q-btn
            color="primary" icon="science" :label="t('oilAnalysis.submitResults')"
            size="lg" :loading="submitting"
            @click="submitResults"
            style="min-height: 48px;"
          />
        </q-card-actions>
      </q-card>
    </template>
  </div>
</template>
