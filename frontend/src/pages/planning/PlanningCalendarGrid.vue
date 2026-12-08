<script setup lang="ts">
import { computed } from 'vue'

import type { PlanningRow, PlanningTask } from '@/api/planning'

import PlanningPersonRow from './PlanningPersonRow.vue'
import PlanningTaskBlock from './PlanningTaskBlock.vue'

const props = defineProps<{
  rows: PlanningRow[]
  weekStart: string
  loading?: boolean
  truncated?: boolean
}>()

const emit = defineEmits<{
  taskClick: [task: PlanningTask]
  cellClick: [payload: { rowId: string; date: string }]
}>()

function localIsoOf(dt: Date): string {
  const y = dt.getFullYear()
  const m = String(dt.getMonth() + 1).padStart(2, '0')
  const d = String(dt.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

const todayIso = computed(() => localIsoOf(new Date()))

const days = computed(() => {
  const out: { iso: string; label: string; weekday: string }[] = []
  const fmtWk = new Intl.DateTimeFormat('es-CL', { weekday: 'short' })
  const fmtDay = new Intl.DateTimeFormat('es-CL', { day: '2-digit', month: 'short' })
  const [y, m, d] = props.weekStart.split('-').map(Number)
  for (let i = 0; i < 7; i += 1) {
    const dt = new Date(y, m - 1, d + i)
    out.push({
      iso: localIsoOf(dt),
      label: fmtDay.format(dt),
      weekday: fmtWk.format(dt),
    })
  }
  return out
})

function tasksFor(row: PlanningRow, dayIso: string): PlanningTask[] {
  return row.tasks.filter(t => {
    return t.window_start.slice(0, 10) <= dayIso && dayIso <= t.window_end.slice(0, 10)
  })
}
</script>

<template>
  <div class="planning-grid">
    <q-banner v-if="truncated" dense class="bg-orange-2 q-mb-sm text-caption">
      Mostrando primeras 200 filas. Aplicá un filtro para reducir la lista.
    </q-banner>
    <div class="planning-grid-header">
      <div class="planning-grid-corner" />
      <div
        v-for="d in days" :key="d.iso"
        class="planning-grid-day-header"
        :class="{ 'planning-grid-today-header': d.iso === todayIso }"
      >
        <div class="text-caption text-weight-medium">
          {{ d.weekday }}
          <span v-if="d.iso === todayIso" class="text-caption text-amber-9">· hoy</span>
        </div>
        <div class="text-caption" :class="d.iso === todayIso ? 'text-amber-9' : 'text-grey-7'">
          {{ d.label }}
        </div>
      </div>
    </div>

    <div v-if="rows.length === 0 && !loading" class="text-center text-grey-7 q-pa-lg">
      <q-icon name="event_busy" size="md" />
      <div class="q-mt-sm">Sin filas para mostrar</div>
    </div>

    <div v-for="row in rows" :key="row.id" class="planning-grid-row">
      <div class="planning-grid-row-header">
        <PlanningPersonRow :row="row" />
      </div>
      <div
        v-for="d in days"
        :key="d.iso"
        class="planning-grid-cell"
        :class="{ 'planning-grid-today-cell': d.iso === todayIso }"
        @click="emit('cellClick', { rowId: row.id, date: d.iso })"
      >
        <PlanningTaskBlock
          v-for="t in tasksFor(row, d.iso)"
          :key="`${t.id}-${d.iso}`"
          :task="t"
          compact
          @click="emit('taskClick', t)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.planning-grid {
  border: 1px solid #e0e0e0;
  border-radius: 6px;
  overflow: hidden;
  background: #fff;
}
.planning-grid-header,
.planning-grid-row {
  display: grid;
  grid-template-columns: 240px repeat(7, minmax(0, 1fr));
  border-bottom: 1px solid #f0f0f0;
}
.planning-grid-header {
  background: #fafafa;
  position: sticky;
  top: 0;
  z-index: 1;
}
.planning-grid-corner,
.planning-grid-day-header {
  padding: 8px;
  border-right: 1px solid #f0f0f0;
  text-align: center;
}
.planning-grid-row-header {
  border-right: 1px solid #f0f0f0;
}
.planning-grid-cell {
  border-right: 1px solid #f0f0f0;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 64px;
  cursor: pointer;
}
.planning-grid-cell:last-child,
.planning-grid-day-header:last-child {
  border-right: none;
}
.planning-grid-cell:hover {
  background: #f5fafd;
}
.planning-grid-today-header {
  background: #ffecb3;
}
.planning-grid-today-cell {
  background: #fff8e1;
}
.planning-grid-today-cell:hover {
  background: #ffe082;
}
</style>
