<script setup lang="ts">
import { computed } from 'vue'

import type { PlanningTask } from '@/api/planning'

const props = defineProps<{
  task: PlanningTask
  compact?: boolean
}>()

const emit = defineEmits<{
  click: [task: PlanningTask]
}>()

const priorityClass = computed(() => {
  switch (props.task.priority) {
    case 'CRITICAL': return 'bg-red-2 text-red-9'
    case 'HIGH': return 'bg-orange-2 text-orange-9'
    case 'MEDIUM': return 'bg-blue-2 text-blue-9'
    default: return 'bg-grey-3 text-grey-9'
  }
})

const timeRange = computed(() => {
  const fmt = new Intl.DateTimeFormat('es-CL', { hour: '2-digit', minute: '2-digit', hour12: false })
  return `${fmt.format(new Date(props.task.window_start))}–${fmt.format(new Date(props.task.window_end))}`
})
</script>

<template>
  <q-card flat bordered class="q-pa-xs cursor-pointer planning-task-block"
          :class="priorityClass"
          @click.stop="emit('click', task)">
    <div class="row no-wrap items-center">
      <q-icon v-if="task.assigned_via === 'crew'" name="groups" size="xs" class="q-mr-xs" />
      <div class="text-caption text-weight-medium ellipsis">
        {{ task.number }}
      </div>
      <q-space />
      <div class="text-caption">{{ timeRange }}</div>
    </div>
    <div v-if="!compact" class="text-caption ellipsis q-mt-xs">{{ task.title }}</div>
    <div v-if="!compact" class="text-caption text-grey-7 ellipsis">
      {{ task.equipment_code }}
    </div>
  </q-card>
</template>

<style scoped>
.planning-task-block {
  font-size: 11px;
  line-height: 1.2;
}
</style>
