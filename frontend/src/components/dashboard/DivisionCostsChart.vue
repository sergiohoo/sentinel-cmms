<script setup lang="ts">
import { BarChart } from 'echarts/charts'
import { GridComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed } from 'vue'
import VChart from 'vue-echarts'

use([CanvasRenderer, BarChart, TitleComponent, TooltipComponent, GridComponent])

type DivisionCostSummary = {
  division_name: string
  backlog_hours?: number
  corrective_count?: number
  preventive_count?: number
}

const props = defineProps<{
  divisions: DivisionCostSummary[]
}>()

function safeNumber(value?: number) {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

const option = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 50, right: 16, top: 16, bottom: 24 },
  xAxis: {
    type: 'category',
    data: props.divisions.map((division) => division.division_name),
    axisLabel: { fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    axisLabel: { fontSize: 11 },
  },
  series: [
    {
      name: 'Backlog (hrs)',
      type: 'bar',
      data: props.divisions.map((division) => safeNumber(division.backlog_hours)),
      itemStyle: { color: '#F57F17' },
      barWidth: '25%',
    },
    {
      name: 'Correctivos',
      type: 'bar',
      data: props.divisions.map((division) => safeNumber(division.corrective_count)),
      itemStyle: { color: '#C62828' },
      barWidth: '25%',
    },
    {
      name: 'Preventivos',
      type: 'bar',
      data: props.divisions.map((division) => safeNumber(division.preventive_count)),
      itemStyle: { color: '#2E7D32' },
      barWidth: '25%',
    },
  ],
}))
</script>

<template>
  <v-chart :option="option" autoresize style="height: 250px;" />
</template>
