<script setup lang="ts">
import equipmentApiMod from '@/api/equipment'
import predictiveApi from '@/api/predictive'
import type { EquipmentDetail, PredictiveTrendPoint } from '@/types/domain'
import { LineChart } from 'echarts/charts'
import { GridComponent, MarkLineComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import VChart from 'vue-echarts'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

use([CanvasRenderer, LineChart, TitleComponent, TooltipComponent, GridComponent, MarkLineComponent])

const { t } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const equipment = ref<EquipmentDetail | null>(null)
const trends = ref<PredictiveTrendPoint[]>([])

async function loadTrendData(): Promise<void> {
  loading.value = true

  try {
    const equipmentId = String(route.params.equipmentId ?? '')
    if (!equipmentId) {
      equipment.value = null
      trends.value = []
      return
    }

    const [eqResp, trendsResp] = await Promise.all([
      equipmentApiMod.get(equipmentId),
      predictiveApi.trends({ equipment: equipmentId }),
    ])

    equipment.value = eqResp.data
    trends.value = trendsResp.data
  } catch {
    equipment.value = null
    trends.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadTrendData()
})

function buildChartOption(point: PredictiveTrendPoint) {
  const dates = point.readings.map((reading) => reading.date.substring(0, 10))
  const values = point.readings.map((reading) => reading.value)

  const markLines: Array<{
    yAxis: number | string
    lineStyle: { color: string; type: 'dashed' }
    label: { formatter: string; fontSize: number }
  }> = []

  const pushLine = (value: number | string | null | undefined, color: string, label: string) => {
    if (value == null) return
    markLines.push({
      yAxis: value,
      lineStyle: { color, type: 'dashed' },
      label: { formatter: label, fontSize: 10 },
    })
  }

  if (point.alarm_type === 'RANGE') {
    pushLine(point.critical_low, '#C62828', t('predictive.conditions.CRITICAL'))
    pushLine(point.warning_low, '#F57F17', t('predictive.conditions.WARNING'))
    pushLine(point.normal_min, '#2E7D32', t('predictive.conditions.NORMAL'))
    pushLine(point.normal_max, '#2E7D32', t('predictive.conditions.NORMAL'))
    pushLine(point.warning_high, '#F57F17', t('predictive.conditions.WARNING'))
    pushLine(point.critical_high, '#C62828', t('predictive.conditions.CRITICAL'))
  } else {
    pushLine(point.normal_max, '#2E7D32', t('predictive.conditions.NORMAL'))
    pushLine(point.warning_value, '#F57F17', t('predictive.conditions.WARNING'))
    pushLine(point.critical_value, '#C62828', t('predictive.conditions.CRITICAL'))
  }

  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 16, top: 30, bottom: 24 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10, formatter: `{value} ${point.unit ?? ''}` } },
    series: [
      {
        type: 'line',
        data: values,
        smooth: true,
        lineStyle: { width: 2, color: '#1565C0' },
        itemStyle: {
          color: (params: { dataIndex: number }) => {
            const condition = point.readings[params.dataIndex]?.condition
            return condition === 'CRITICAL'
              ? '#C62828'
              : condition === 'WARNING'
                ? '#F57F17'
                : condition === 'ALERT'
                  ? '#E65100'
                  : '#1565C0'
          },
        },
        markLine: { silent: true, data: markLines },
      },
    ],
  }
}

function getTrendMeta(trend?: string | null): { icon: string; color: string; text: string } {
  const trendLabels: Record<string, { icon: string; color: string; text: string }> = {
    INCREASING: { icon: 'trending_up', color: 'warning', text: t('predictive.trendLabels.INCREASING') },
    DECREASING: { icon: 'trending_down', color: 'info', text: t('predictive.trendLabels.DECREASING') },
    STABLE: { icon: 'trending_flat', color: 'positive', text: t('predictive.trendLabels.STABLE') },
    INSUFFICIENT_DATA: { icon: 'help', color: 'grey', text: t('predictive.trendLabels.INSUFFICIENT_DATA') },
  }

  return trendLabels[trend ?? ''] ?? trendLabels.INSUFFICIENT_DATA
}
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else>
      <div v-if="equipment" class="text-h5 text-weight-bold q-mb-sm">
        {{ equipment.code }} — {{ equipment.name }}
      </div>
      <div class="text-subtitle1 text-grey-7 q-mb-lg">{{ t('predictive.trends') }}</div>

      <div v-if="!trends.length" class="text-grey-5 text-center q-pa-xl">{{ t('common.noData') }}</div>

      <div class="column q-gutter-y-md">
        <q-card v-for="point in trends" :key="point.point_id">
          <q-card-section>
            <div class="row items-center q-mb-sm">
              <div class="col">
                <div class="text-subtitle2 text-weight-bold">{{ point.point_code }} — {{ point.point_name }}</div>
                <div class="text-caption text-grey-7">{{ point.technique }} | {{ point.parameter }}</div>
              </div>
              <div class="row items-center q-gutter-x-sm">
                <q-icon
                  v-if="point.trend?.trend"
                  :name="getTrendMeta(point.trend?.trend).icon"
                  :color="getTrendMeta(point.trend?.trend).color"
                  size="20px"
                />
                <span class="text-caption" :class="`text-${getTrendMeta(point.trend?.trend).color}`">
                  {{ getTrendMeta(point.trend?.trend).text }}
                </span>
                <q-badge v-if="point.trend?.days_to_warning" color="warning" class="q-ml-sm">
                  ~{{ point.trend.days_to_warning }}d → {{ t('predictive.conditions.WARNING') }}
                </q-badge>
                <q-badge v-if="point.trend?.days_to_critical" color="negative" class="q-ml-xs">
                  ~{{ point.trend.days_to_critical }}d → {{ t('predictive.conditions.CRITICAL') }}
                </q-badge>
              </div>
            </div>
            <v-chart
              v-if="point.readings.length >= 2"
              :option="buildChartOption(point)"
              autoresize
              style="height: 200px;"
            />
            <div v-else class="text-grey-5 text-center q-pa-md">{{ t('common.noData') }}</div>
          </q-card-section>
        </q-card>
      </div>
    </template>
  </div>
</template>
