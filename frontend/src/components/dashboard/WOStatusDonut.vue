<script setup lang="ts">
import { PieChart } from 'echarts/charts'
import { LegendComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed } from 'vue'
import VChart from 'vue-echarts'

use([CanvasRenderer, PieChart, TitleComponent, TooltipComponent, LegendComponent])

type DivisionStatusSummary = {
  preventive_count?: number
  corrective_count?: number
  total_work_orders?: number
}

const props = defineProps<{
  divisions: DivisionStatusSummary[]
}>()

function safeNumber(value?: number) {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

const option = computed(() => {
  const totalPrev = props.divisions.reduce((sum, division) => sum + safeNumber(division.preventive_count), 0)
  const totalCorr = props.divisions.reduce((sum, division) => sum + safeNumber(division.corrective_count), 0)
  const totalOther = props.divisions.reduce((sum, division) => {
    const total = safeNumber(division.total_work_orders)
    return sum + Math.max(0, total - safeNumber(division.preventive_count) - safeNumber(division.corrective_count))
  }, 0)

  return {
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { fontSize: 11 } },
    series: [{
      type: 'pie',
      radius: ['45%', '70%'],
      center: ['50%', '45%'],
      data: [
        { value: totalPrev, name: 'Preventivos', itemStyle: { color: '#2E7D32' } },
        { value: totalCorr, name: 'Correctivos', itemStyle: { color: '#C62828' } },
        { value: totalOther, name: 'Otros', itemStyle: { color: '#546E7A' } },
      ],
      label: { show: false },
      emphasis: {
        label: { show: true, fontSize: 14, fontWeight: 'bold' },
      },
    }],
  }
})
</script>

<template>
  <v-chart :option="option" autoresize style="height: 250px;" />
</template>
