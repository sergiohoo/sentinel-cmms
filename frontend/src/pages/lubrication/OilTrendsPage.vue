<script setup lang="ts">
import lubricationApi from '@/api/lubrication'
import type { OilSample } from '@/types/domain'
import { LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkLineComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import VChart from 'vue-echarts'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

type OilTrendChartKey = 'viscosity_40' | 'tan_value' | 'water_content_pct' | 'fe_ppm' | 'cu_ppm' | 'si_ppm'

use([CanvasRenderer, LineChart, TitleComponent, TooltipComponent, GridComponent, MarkLineComponent, LegendComponent])

const { t, locale } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const trends = ref<OilSample[]>([])

const conditionColors: Record<string, string> = {
  NORMAL: 'positive',
  WATCH: 'info',
  ALERT: 'warning',
  CRITICAL: 'negative',
}

function formatDate(value?: string | null): string {
  if (!value) return ''

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleDateString(localeCode)
}

async function loadTrends(): Promise<void> {
  loading.value = true

  try {
    const pointId = String(route.params.pointId ?? '')
    if (!pointId) {
      trends.value = []
      return
    }

    const { data } = await lubricationApi.oilTrends({ point: pointId })
    trends.value = data
  } catch {
    trends.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadTrends()
})

function buildChart(paramKey: OilTrendChartKey) {
  const dates = trends.value.map((sample) => sample.sampled_at?.substring(0, 10) || '')
  const values = trends.value.map((sample) => {
    const rawValue = sample[paramKey]
    return rawValue != null ? Number.parseFloat(String(rawValue)) : null
  })

  if (values.every((value) => value == null)) {
    return null
  }

  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 16, top: 20, bottom: 24 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10, formatter: '{value}' } },
    series: [
      {
        type: 'line',
        data: values,
        smooth: true,
        lineStyle: { width: 2, color: '#1565C0' },
        itemStyle: { color: '#1565C0' },
        connectNulls: true,
      },
    ],
  }
}

const charts = computed<Array<{ key: OilTrendChartKey; label: string; unit: string }>>(() => [
  { key: 'viscosity_40', label: t('oilAnalysis.charts.viscosity40'), unit: 'cSt' },
  { key: 'tan_value', label: 'TAN', unit: 'mg KOH/g' },
  { key: 'water_content_pct', label: t('oilAnalysis.charts.water'), unit: '%' },
  { key: 'fe_ppm', label: t('oilAnalysis.charts.iron'), unit: 'ppm' },
  { key: 'cu_ppm', label: t('oilAnalysis.charts.copper'), unit: 'ppm' },
  { key: 'si_ppm', label: t('oilAnalysis.charts.silicon'), unit: 'ppm' },
])

const historyColumns = computed<QTableColumn<OilSample>[]>(() => [
  { name: 'number', label: t('lubrication.sampleNumber'), field: 'sample_number', align: 'left' },
  {
    name: 'date',
    label: t('common.date'),
    field: 'sampled_at',
    align: 'center',
    format: (value) => formatDate(typeof value === 'string' ? value : null),
  },
  { name: 'hours', label: t('oilAnalysis.oilHours'), field: 'oil_hours', align: 'center' },
  { name: 'condition', label: t('oilAnalysis.condition'), field: 'overall_condition', align: 'center' },
])
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />
    <div class="text-h5 text-weight-bold q-mb-lg">{{ t('oilAnalysis.trends') }}</div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else>
      <!-- Samples table -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('oilAnalysis.sampleHistory') }}</div>
          <q-table
            :rows="trends" dense flat bordered hide-bottom :rows-per-page-options="[0]"
            :columns="historyColumns"
            row-key="sample_number"
          >
            <template #body-cell-condition="props">
              <q-td :props="props">
                <q-badge v-if="props.value" :color="conditionColors[props.value]" :label="props.value" />
                <span v-else class="text-grey-5">—</span>
              </q-td>
            </template>
          </q-table>
        </q-card-section>
      </q-card>

      <!-- Trend charts -->
      <div class="row q-col-gutter-md">
        <div v-for="chart in charts" :key="chart.key" class="col-12 col-md-6">
          <q-card v-if="buildChart(chart.key)">
            <q-card-section>
              <div class="text-subtitle2 text-weight-bold q-mb-sm">{{ chart.label }} ({{ chart.unit }})</div>
              <v-chart :option="buildChart(chart.key)" autoresize style="height: 200px;" />
            </q-card-section>
          </q-card>
        </div>
      </div>

      <div v-if="!trends.length" class="text-grey-5 text-center q-pa-xl">{{ t('common.noData') }}</div>
    </template>
  </div>
</template>
