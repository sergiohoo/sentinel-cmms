<script setup lang="ts">
import { BarChart, LineChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import VChart from 'vue-echarts'

import type { FailureModeRow } from '@/api/reports'

use([CanvasRenderer, BarChart, LineChart, TitleComponent, TooltipComponent, GridComponent, LegendComponent])

const props = defineProps<{
  modes: FailureModeRow[]
}>()

const { t } = useI18n()

const option = computed(() => {
  const sorted = [...props.modes].sort((a, b) => b.count - a.count)
  const categories = sorted.map((mode) => mode.code)
  const counts = sorted.map((mode) => mode.count)
  const total = counts.reduce((acc, c) => acc + c, 0)

  let running = 0
  const cumulative = counts.map((c) => {
    running += c
    return total ? Math.round((running / total) * 100) : 0
  })

  const labels = sorted.map((mode) => mode.description)

  return {
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: Array<{ dataIndex: number; seriesName: string; value: number }>) => {
        const idx = params[0]?.dataIndex ?? 0
        const lines = [
          `<strong>${categories[idx] ?? ''}</strong>`,
          labels[idx] ?? '',
        ]
        for (const p of params) {
          const suffix = p.seriesName === t('reports.failureModes.cumulative') ? '%' : ''
          lines.push(`${p.seriesName}: ${p.value}${suffix}`)
        }
        return lines.join('<br/>')
      },
    },
    legend: { bottom: 0, textStyle: { fontSize: 11 } },
    grid: { left: 48, right: 48, top: 20, bottom: 40 },
    xAxis: {
      type: 'category',
      data: categories,
      axisLabel: { fontSize: 11, rotate: categories.length > 6 ? 30 : 0 },
    },
    yAxis: [
      {
        type: 'value',
        name: t('reports.failureModes.count'),
        nameTextStyle: { fontSize: 10 },
        axisLabel: { fontSize: 10 },
      },
      {
        type: 'value',
        name: '%',
        min: 0,
        max: 100,
        axisLabel: { formatter: '{value}%', fontSize: 10 },
      },
    ],
    series: [
      {
        name: t('reports.failureModes.count'),
        type: 'bar',
        data: counts,
        itemStyle: { color: '#1565C0' },
        barMaxWidth: 36,
      },
      {
        name: t('reports.failureModes.cumulative'),
        type: 'line',
        yAxisIndex: 1,
        data: cumulative,
        smooth: true,
        symbol: 'circle',
        symbolSize: 8,
        lineStyle: { width: 3, color: '#F57F17' },
        itemStyle: { color: '#F57F17' },
        markLine: {
          silent: true,
          data: [{ yAxis: 80, lineStyle: { color: '#2E7D32', type: 'dashed' } }],
          label: { formatter: '80%', fontSize: 10 },
        },
      },
    ],
  }
})
</script>

<template>
  <v-chart
    v-if="modes.length"
    :option="option"
    autoresize
    style="height: 320px;"
  />
  <div v-else class="text-grey-5 text-center q-pa-lg">
    {{ t('reports.failureModes.empty') }}
  </div>
</template>
