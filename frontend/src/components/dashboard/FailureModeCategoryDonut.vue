<script setup lang="ts">
import { PieChart } from 'echarts/charts'
import { LegendComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import VChart from 'vue-echarts'

import type { FailureModeCategory } from '@/api/reports'

use([CanvasRenderer, PieChart, TitleComponent, TooltipComponent, LegendComponent])

const props = defineProps<{
  categories: Partial<Record<FailureModeCategory, number>>
}>()

const { t } = useI18n()

const CATEGORY_COLORS: Record<FailureModeCategory, string> = {
  MECHANICAL: '#1565C0',
  ELECTRICAL: '#F57F17',
  INSTRUMENTATION: '#00838F',
  STRUCTURAL: '#6A1B9A',
  PROCESS: '#2E7D32',
  OTHER: '#546E7A',
}

const CATEGORY_ORDER: FailureModeCategory[] = [
  'MECHANICAL',
  'ELECTRICAL',
  'INSTRUMENTATION',
  'STRUCTURAL',
  'PROCESS',
  'OTHER',
]

const rows = computed(() =>
  CATEGORY_ORDER
    .map((cat) => ({ category: cat, value: props.categories[cat] ?? 0 }))
    .filter((row) => row.value > 0),
)

const option = computed(() => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
  legend: { bottom: 0, textStyle: { fontSize: 11 } },
  series: [
    {
      type: 'pie',
      radius: ['45%', '70%'],
      center: ['50%', '45%'],
      data: rows.value.map((row) => ({
        value: row.value,
        name: t(`reports.failureModes.categories.${row.category}`),
        itemStyle: { color: CATEGORY_COLORS[row.category] },
      })),
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold' } },
    },
  ],
}))
</script>

<template>
  <v-chart
    v-if="rows.length"
    :option="option"
    autoresize
    style="height: 280px;"
  />
  <div v-else class="text-grey-5 text-center q-pa-lg">
    {{ t('reports.failureModes.empty') }}
  </div>
</template>
