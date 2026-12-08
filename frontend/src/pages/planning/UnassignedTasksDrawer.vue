<script setup lang="ts">
import type { PlanningTask } from '@/api/planning'

import PlanningTaskBlock from './PlanningTaskBlock.vue'

defineProps<{
  modelValue: boolean
  tasks: PlanningTask[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  taskClick: [task: PlanningTask]
}>()
</script>

<template>
  <aside v-show="modelValue" class="planning-side-panel planning-side-panel--left">
    <div class="row items-center q-mb-md">
      <q-icon name="inbox" size="sm" class="q-mr-sm" />
      <div class="text-subtitle1 text-weight-medium">Sin asignar</div>
      <q-space />
      <q-chip dense color="warning" text-color="white">{{ tasks.length }}</q-chip>
      <q-btn flat round dense icon="close" size="sm"
             @click="emit('update:modelValue', false)" />
    </div>

    <div v-if="tasks.length === 0" class="text-center text-grey-7 q-pa-md">
      <q-icon name="check_circle" size="md" />
      <div class="q-mt-sm">Todo está asignado.</div>
    </div>

    <div class="column q-gutter-y-sm">
      <PlanningTaskBlock
        v-for="t in tasks"
        :key="t.id"
        :task="t"
        @click="emit('taskClick', t)"
      />
    </div>
  </aside>
</template>

<style scoped>
.planning-side-panel {
  width: 280px;
  flex-shrink: 0;
  background: #fafafa;
  padding: 12px;
  overflow-y: auto;
  align-self: stretch;
  max-height: calc(100vh - 180px);
}
.planning-side-panel--left {
  border-right: 1px solid #e0e0e0;
}
</style>
