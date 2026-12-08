<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  weekStart: string
  weekEnd: string
}>()

const emit = defineEmits<{
  prev: []
  next: []
  today: []
  pick: [iso: string]
}>()

const formatted = computed(() => {
  const start = parse(props.weekStart)
  const end = parse(props.weekEnd)
  const fmt = new Intl.DateTimeFormat('es-CL', { day: '2-digit', month: 'short' })
  return `${fmt.format(start)} – ${fmt.format(end)} ${end.getFullYear()}`
})

function parse(iso: string) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, (m || 1) - 1, d || 1)
}
</script>

<template>
  <div class="row items-center q-gutter-x-sm">
    <q-btn flat round icon="chevron_left" @click="emit('prev')" :title="'Semana anterior'" />
    <q-btn flat no-caps icon="today" label="Hoy" @click="emit('today')" />
    <div class="text-subtitle1 text-weight-medium" data-testid="week-range">{{ formatted }}</div>
    <q-btn flat round icon="chevron_right" @click="emit('next')" :title="'Semana siguiente'" />
  </div>
</template>
