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
import VChart from 'vue-echarts'

use([CanvasRenderer, LineChart, BarChart, TitleComponent, TooltipComponent, GridComponent, LegendComponent])

type CompliancePoint = {
  month: string
  compliance_pct: number
  total: number
}

const props = defineProps<{
  data: CompliancePoint[]
}>()

const option = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 40, right: 16, top: 30, bottom: 24 },
  xAxis: {
    type: 'category',
    data: props.data.map((point) => point.month),
    axisLabel: { fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    max: 100,
    axisLabel: { formatter: '{value}%', fontSize: 11 },
  },
  series: [
    {
      name: 'Cumplimiento PM',
      type: 'line',
      data: props.data.map((point) => point.compliance_pct),
      smooth: true,
      lineStyle: { width: 3, color: '#1565C0' },
      itemStyle: { color: '#1565C0' },
      areaStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(21,101,192,0.3)' },
            { offset: 1, color: 'rgba(21,101,192,0.02)' },
          ],
        },
      },
      markLine: {
        silent: true,
        data: [{ yAxis: 80, lineStyle: { color: '#2E7D32', type: 'dashed' } }],
        label: { formatter: 'Meta 80%', fontSize: 10 },
      },
    },
    {
      name: 'OTs Totales',
      type: 'bar',
      data: props.data.map((point) => point.total),
      itemStyle: { color: 'rgba(21,101,192,0.15)' },
      yAxisIndex: 0,
      barWidth: '40%',
    },
  ],
}))
</script>

<template>
  <v-chart :option="option" autoresize style="height: 280px;" />
</template>
