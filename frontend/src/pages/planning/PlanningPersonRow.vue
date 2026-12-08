<script setup lang="ts">
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed } from 'vue'
import VChart from 'vue-echarts'

import type { PlanningRow } from '@/api/planning'

use([CanvasRenderer, BarChart, GridComponent, TooltipComponent])

const props = defineProps<{
  row: PlanningRow
}>()

const sparklineOption = computed(() => {
  return {
    grid: { top: 4, right: 4, bottom: 4, left: 4 },
    xAxis: {
      type: 'category',
      data: props.row.daily_load.map(d => d.date),
      show: false,
    },
    yAxis: { type: 'value', show: false, max: 100 },
    tooltip: {
      trigger: 'axis',
      formatter: (params: any) => {
        const p = Array.isArray(params) ? params[0] : params
        const cell = props.row.daily_load[p.dataIndex]
        return `<div class="text-caption">
          <strong>${cell.date}</strong><br>
          ${cell.assigned_hours}h / ${cell.capacity_hours}h<br>
          <strong>${cell.load_pct}%</strong>
        </div>`
      },
    },
    series: [{
      type: 'bar',
      data: props.row.daily_load.map(d => ({
        value: d.load_pct,
        itemStyle: { color: colorFor(d.load_pct) },
      })),
      barWidth: '70%',
    }],
  }
})

function colorFor(pct: number): string {
  if (pct >= 90) return '#C62828'
  if (pct >= 60) return '#F9A825'
  return '#2E7D32'
}
</script>

<template>
  <div class="row items-center no-wrap planning-person-header">
    <q-avatar size="32px" :color="row.kind === 'shift' ? 'purple-3' : 'primary'" text-color="white">
      <q-icon :name="row.kind === 'shift' ? 'groups' : 'person'" />
    </q-avatar>
    <div class="q-ml-sm col">
      <div class="text-body2 text-weight-medium ellipsis">{{ row.label }}</div>
      <div class="text-caption text-grey-7 ellipsis">{{ row.sublabel }}</div>
    </div>
    <div class="planning-sparkline">
      <v-chart :option="sparklineOption" autoresize />
    </div>
  </div>
</template>

<style scoped>
.planning-person-header {
  min-height: 56px;
  padding: 4px 8px;
}
.planning-sparkline {
  width: 96px;
  height: 32px;
}
</style>
