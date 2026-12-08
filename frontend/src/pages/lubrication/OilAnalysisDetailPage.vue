<script setup lang="ts">
import lubricationApi from '@/api/lubrication'
import type { OilAnalysisThreshold, OilSample } from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

type OilSampleMetricKey =
  | 'viscosity_40'
  | 'viscosity_100'
  | 'tan_value'
  | 'tbn_value'
  | 'water_content_pct'
  | 'fe_ppm'
  | 'cu_ppm'
  | 'cr_ppm'
  | 'al_ppm'
  | 'si_ppm'
  | 'pb_ppm'
  | 'sn_ppm'

interface OilResultDetailField {
  key: OilSampleMetricKey
  label: string
  unit: string
  param: string | null
}

const { t, locale, te } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const sample = ref<OilSample | null>(null)

const conditionColors: Record<string, string> = {
  NORMAL: 'positive',
  WATCH: 'info',
  ALERT: 'warning',
  CRITICAL: 'negative',
}

function formatDateTime(value?: string | null): string {
  if (!value) return '—'

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleString(localeCode, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function conditionLabel(value?: string | null): string {
  if (!value) return t('common.noData')

  const key = `predictive.conditions.${value}`
  return te(key) ? t(key) : value
}

function getThreshold(paramName?: string | null): OilAnalysisThreshold | undefined {
  if (!paramName) return undefined
  return sample.value?.thresholds?.find((threshold) => threshold.parameter === paramName)
}

function getParamCondition(paramName: string | null, value: number | string | null | undefined): 'NORMAL' | 'ALERT' | 'CRITICAL' | null {
  if (value == null) return null

  const threshold = getThreshold(paramName)
  if (!threshold) return 'NORMAL'

  const numericValue = Number.parseFloat(String(value))
  if (Number.isNaN(numericValue)) return null

  if (threshold.critical_max != null && numericValue > Number.parseFloat(String(threshold.critical_max))) return 'CRITICAL'
  if (threshold.critical_min != null && numericValue < Number.parseFloat(String(threshold.critical_min))) return 'CRITICAL'
  if (threshold.warning_max != null && numericValue > Number.parseFloat(String(threshold.warning_max))) return 'ALERT'
  if (threshold.warning_min != null && numericValue < Number.parseFloat(String(threshold.warning_min))) return 'ALERT'
  return 'NORMAL'
}

async function loadSample(): Promise<void> {
  loading.value = true

  try {
    const sampleId = String(route.params.id ?? '')
    if (!sampleId) {
      sample.value = null
      return
    }

    const { data } = await lubricationApi.getOilAnalysis(sampleId)
    sample.value = data
  } catch {
    sample.value = null
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadSample()
})

const resultFields = computed<OilResultDetailField[]>(() => [
  { key: 'viscosity_40', label: t('oilAnalysis.charts.viscosity40'), unit: 'cSt', param: 'VISCOSITY_40' },
  { key: 'viscosity_100', label: t('oilAnalysis.charts.viscosity100'), unit: 'cSt', param: 'VISCOSITY_100' },
  { key: 'tan_value', label: 'TAN', unit: 'mg KOH/g', param: 'TAN' },
  { key: 'tbn_value', label: 'TBN', unit: 'mg KOH/g', param: 'TBN' },
  { key: 'water_content_pct', label: t('oilAnalysis.charts.water'), unit: '%', param: 'WATER' },
  { key: 'fe_ppm', label: `${t('oilAnalysis.charts.iron')} (Fe)`, unit: 'ppm', param: 'FE' },
  { key: 'cu_ppm', label: `${t('oilAnalysis.charts.copper')} (Cu)`, unit: 'ppm', param: 'CU' },
  { key: 'cr_ppm', label: `${t('oilAnalysis.charts.chromium')} (Cr)`, unit: 'ppm', param: 'CR' },
  { key: 'al_ppm', label: `${t('oilAnalysis.charts.aluminum')} (Al)`, unit: 'ppm', param: 'AL' },
  { key: 'si_ppm', label: `${t('oilAnalysis.charts.silicon')} (Si)`, unit: 'ppm', param: 'SI' },
  { key: 'pb_ppm', label: `${t('oilAnalysis.charts.lead')} (Pb)`, unit: 'ppm', param: null },
  { key: 'sn_ppm', label: `${t('oilAnalysis.charts.tin')} (Sn)`, unit: 'ppm', param: null },
])
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="sample">
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-gutter-x-sm q-mb-sm">
            <span class="text-h6 text-weight-bold">{{ sample.sample_number }}</span>
            <q-badge :color="conditionColors[sample.overall_condition] || 'grey'" :label="conditionLabel(sample.overall_condition || sample.status)" />
          </div>
          <div class="text-subtitle1">{{ sample.equipment_code }} — {{ sample.equipment_name }}</div>
          <div class="text-body2 text-grey-7">{{ sample.point_name }} | {{ sample.lubricant_name }}</div>
          <div class="text-caption text-grey-6 q-mt-xs">
            {{ t('lubrication.sampledAt') }}: {{ formatDateTime(sample.sampled_at) }}
            <span v-if="sample.oil_hours"> | {{ t('lubrication.oilHours') }}: {{ sample.oil_hours }}h</span>
            <span v-if="sample.equipment_hours"> | {{ t('lubrication.equipmentHours') }}: {{ sample.equipment_hours }}h</span>
          </div>
        </q-card-section>
      </q-card>

      <!-- Results table -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('lubrication.labResults') }}</div>
          <q-list separator>
            <q-item v-for="field in resultFields" :key="field.key" style="min-height: 40px;">
              <q-item-section>
                <q-item-label>{{ field.label }}</q-item-label>
              </q-item-section>
              <q-item-section side>
                <div class="row items-center q-gutter-x-sm">
                  <span class="text-weight-bold" :class="sample[field.key] != null ? `text-${conditionColors[getParamCondition(field.param, sample[field.key])] || 'grey-8'}` : 'text-grey-5'">
                    {{ sample[field.key] != null ? sample[field.key] : '—' }}
                  </span>
                  <span class="text-caption text-grey-6">{{ field.unit }}</span>
                  <q-icon
                    v-if="field.param && sample[field.key] != null"
                    :name="getParamCondition(field.param, sample[field.key]) === 'NORMAL' ? 'check_circle' : getParamCondition(field.param, sample[field.key]) === 'CRITICAL' ? 'error' : 'warning'"
                    :color="conditionColors[getParamCondition(field.param, sample[field.key])]"
                    size="18px"
                  />
                </div>
              </q-item-section>
            </q-item>
          </q-list>
        </q-card-section>
      </q-card>

      <!-- Recommendation -->
      <q-card v-if="sample.recommended_action" class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('lubrication.recommendedAction') }}</div>
          <div>{{ sample.recommended_action }}</div>
          <div v-if="sample.action_taken" class="q-mt-sm">
            <strong>{{ t('lubrication.actionTaken') }}:</strong> {{ sample.action_taken }}
          </div>
        </q-card-section>
      </q-card>
    </template>
  </div>
</template>
