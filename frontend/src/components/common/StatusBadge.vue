<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

type BadgeType = 'status' | 'priority' | 'maintenance' | 'equipment' | 'window'
type BadgeSize = 'sm' | 'md'

const props = withDefaults(defineProps<{
  status: string
  type?: BadgeType
  size?: BadgeSize
}>(), {
  type: 'status',
  size: 'md',
})

const { t, te } = useI18n()

const colorMap: Record<string, string> = {
  // WO Status
  REQUESTED: 'blue-grey',
  PLANNED: 'blue',
  SCHEDULED: 'indigo',
  IN_PROGRESS: 'primary',
  ON_HOLD: 'warning',
  COMPLETED: 'positive',
  CLOSED: 'grey',
  RESCHEDULED: 'orange',
  CANCELLED: 'negative',
  // Priority
  CRITICAL: 'negative',
  HIGH: 'deep-orange',
  MEDIUM: 'warning',
  LOW: 'grey',
  // Equipment status
  OPERATIONAL: 'positive',
  DEGRADED: 'warning',
  OUT_OF_SERVICE: 'negative',
  DECOMMISSIONED: 'grey',
  // Criticality
  A_CRITICAL: 'negative',
  B_IMPORTANT: 'warning',
  C_GENERAL: 'grey',
  // Window status
  OVERDUE: 'negative',
  AMBER: 'warning',
  GREEN: 'positive',
  FUTURE: 'blue-grey',
  DONE: 'grey',
}

const color = computed(() => colorMap[props.status] || 'grey')

const label = computed(() => {
  const key = `${props.type}.${props.status}`
  if (te(key)) return t(key)
  // Fallback: humanize the status string
  return props.status
    .toLowerCase()
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (character) => character.toUpperCase())
})
</script>

<template>
  <q-badge
    :color="color"
    :label="label"
    :class="[`text-${size === 'sm' ? 'caption' : 'body2'}`]"
    :style="{ padding: size === 'sm' ? '2px 6px' : '4px 10px', fontWeight: 500 }"
    rounded
  />
</template>
