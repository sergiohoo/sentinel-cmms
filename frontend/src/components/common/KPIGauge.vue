<script setup lang="ts">
import { computed } from 'vue'

type GaugeSize = 'sm' | 'md' | 'lg'
type GaugeThresholds = {
  good: number
  warning: number
}

const props = withDefaults(defineProps<{
  value: number
  label: string
  unit?: string
  min?: number
  max?: number
  thresholds?: GaugeThresholds
  inverse?: boolean
  size?: GaugeSize
}>(), {
  unit: '%',
  min: 0,
  max: 100,
  thresholds: () => ({ good: 80, warning: 60 }),
  inverse: false,
  size: 'md',
})

const percentage = computed(() => {
  const range = props.max - props.min
  if (range === 0) return 0
  return Math.min(100, Math.max(0, ((props.value - props.min) / range) * 100))
})

const color = computed(() => {
  const val = props.value
  if (props.inverse) {
    if (val <= props.thresholds.good) return 'positive'
    if (val <= props.thresholds.warning) return 'warning'
    return 'negative'
  }
  if (val >= props.thresholds.good) return 'positive'
  if (val >= props.thresholds.warning) return 'warning'
  return 'negative'
})

const sizeConfig = computed(() => {
  const map: Record<GaugeSize, { circle: string; font: string; label: string }> = {
    sm: { circle: '80px', font: 'text-subtitle2', label: 'text-caption' },
    md: { circle: '110px', font: 'text-h5', label: 'text-body2' },
    lg: { circle: '140px', font: 'text-h4', label: 'text-subtitle1' },
  }
  return map[props.size] || map.md
})
</script>

<template>
  <div class="column items-center q-pa-sm">
    <q-circular-progress
      :value="percentage"
      :color="color"
      track-color="grey-3"
      :size="sizeConfig.circle"
      :thickness="0.2"
      rounded
      show-value
    >
      <div class="column items-center">
        <span :class="sizeConfig.font" class="text-weight-bold">
          {{ typeof value === 'number' ? (Number.isInteger(value) ? value : value.toFixed(1)) : value }}
        </span>
        <span class="text-caption text-grey-7">{{ unit }}</span>
      </div>
    </q-circular-progress>
    <div :class="[sizeConfig.label, 'text-center', 'text-grey-8', 'q-mt-xs']" style="max-width: 120px;">
      {{ label }}
    </div>
  </div>
</template>
