<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import planningApi, { type PlanningRow, type PlanningTask } from '@/api/planning'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const selectedDate = ref<string>(new Date().toISOString().slice(0, 10))
const loading = ref(false)
const rowForUser = ref<PlanningRow | null>(null)
const taskDetail = ref<PlanningTask | null>(null)
const detailOpen = ref(false)

function openTaskDetail(task: PlanningTask) {
  taskDetail.value = task
  detailOpen.value = true
}

const fmtHourFmt = new Intl.DateTimeFormat('es-CL', {
  hour: '2-digit', minute: '2-digit', hour12: false,
})

interface AgendaSlot {
  kind: 'free' | 'task'
  startIso: string
  endIso: string
  task?: PlanningTask
}

const dayTasks = computed<PlanningTask[]>(() => {
  if (!rowForUser.value) return []
  const day = selectedDate.value
  return rowForUser.value.tasks
    .filter(t => t.window_start.slice(0, 10) <= day && day <= t.window_end.slice(0, 10))
    .slice()
    .sort((a, b) => a.window_start.localeCompare(b.window_start))
})

const slots = computed<AgendaSlot[]>(() => {
  const day = selectedDate.value
  const [y, m, d] = day.split('-').map(Number)
  const dayStart = new Date(y, m - 1, d, 6, 0, 0).getTime()
  const dayEnd = new Date(y, m - 1, d, 22, 0, 0).getTime()
  const tasks = dayTasks.value
  const out: AgendaSlot[] = []
  let cursor = dayStart
  for (const t of tasks) {
    const tStart = Math.max(dayStart, new Date(t.window_start).getTime())
    const tEnd = Math.min(dayEnd, new Date(t.window_end).getTime())
    if (tStart > cursor) {
      out.push({
        kind: 'free',
        startIso: new Date(cursor).toISOString(),
        endIso: new Date(tStart).toISOString(),
      })
    }
    out.push({
      kind: 'task',
      startIso: new Date(tStart).toISOString(),
      endIso: new Date(tEnd).toISOString(),
      task: t,
    })
    cursor = Math.max(cursor, tEnd)
  }
  if (cursor < dayEnd) {
    out.push({
      kind: 'free',
      startIso: new Date(cursor).toISOString(),
      endIso: new Date(dayEnd).toISOString(),
    })
  }
  return out
})

const dayLabel = computed(() => {
  const [y, m, d] = selectedDate.value.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  return new Intl.DateTimeFormat('es-CL', {
    weekday: 'long', day: 'numeric', month: 'short',
  }).format(dt)
})

function fmtRange(startIso: string, endIso: string): string {
  return `${fmtHourFmt.format(new Date(startIso))} – ${fmtHourFmt.format(new Date(endIso))}`
}

function priorityClass(p: string): string {
  switch (p) {
    case 'CRITICAL': return 'bg-red-2 text-red-9'
    case 'HIGH': return 'bg-orange-2 text-orange-9'
    case 'MEDIUM': return 'bg-blue-2 text-blue-9'
    default: return 'bg-grey-3 text-grey-9'
  }
}

function shiftDay(deltaDays: number) {
  const [y, m, d] = selectedDate.value.split('-').map(Number)
  const dt = new Date(y, m - 1, d + deltaDays)
  selectedDate.value = dt.toISOString().slice(0, 10)
}

function onSwipe(detail: { direction: 'left' | 'right' | 'up' | 'down' }) {
  if (detail.direction === 'left') shiftDay(1)
  else if (detail.direction === 'right') shiftDay(-1)
}

function mondayOf(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  const day = (dt.getDay() + 6) % 7
  dt.setDate(dt.getDate() - day)
  return dt.toISOString().slice(0, 10)
}

async function load() {
  if (!auth.user) return
  loading.value = true
  try {
    const monday = mondayOf(selectedDate.value)
    const { data } = await planningApi.calendar({
      week: monday,
      dimension: 'people',
      user: auth.user.id,
    })
    rowForUser.value = data.rows.find(r => r.id === auth.user!.id) || null
  } finally {
    loading.value = false
  }
}

watch(selectedDate, () => { load() })
onMounted(load)
</script>

<template>
  <q-page class="q-pa-sm" v-touch-swipe.mouse.horizontal="onSwipe">
    <div class="row items-center q-mb-sm q-gutter-x-sm">
      <q-btn flat round icon="chevron_left" @click="shiftDay(-1)" />
      <div class="text-h6 col text-center text-capitalize">{{ dayLabel }}</div>
      <q-btn flat round icon="chevron_right" @click="shiftDay(1)" />
    </div>
    <q-input outlined dense type="date" v-model="selectedDate" class="q-mb-md" />

    <q-spinner v-if="loading" color="primary" />
    <div v-else-if="!rowForUser" class="text-center text-grey-7 q-pa-lg">
      <q-icon name="event_busy" size="md" />
      <div class="q-mt-sm">No hay datos de planificación para ti.</div>
    </div>

    <div v-else class="column q-gutter-y-sm">
      <q-card
        v-for="(slot, idx) in slots"
        :key="idx"
        flat bordered
        :class="slot.kind === 'free' ? 'bg-green-1' : priorityClass(slot.task!.priority)"
        :clickable="slot.kind === 'task'"
        @click="slot.kind === 'task' && openTaskDetail(slot.task!)"
      >
        <q-card-section class="row no-wrap items-center">
          <q-icon
            :name="slot.kind === 'free' ? 'event_available' : 'engineering'"
            size="sm" class="q-mr-sm"
          />
          <div class="col">
            <div v-if="slot.kind === 'free'" class="text-body2 text-weight-medium">
              LIBRE
            </div>
            <template v-else>
              <div class="text-body2 text-weight-medium">{{ slot.task!.number }}</div>
              <div class="text-caption">{{ slot.task!.title }}</div>
              <div class="text-caption">{{ slot.task!.equipment_code }} · {{ slot.task!.priority }}</div>
            </template>
          </div>
          <div class="text-caption text-right">{{ fmtRange(slot.startIso, slot.endIso) }}</div>
        </q-card-section>
      </q-card>
    </div>

    <q-bottom-sheet v-model="detailOpen" persistent>
      <q-list v-if="taskDetail" class="bg-white">
        <q-item-label header>{{ taskDetail.number }} · {{ taskDetail.title }}</q-item-label>
        <q-item>
          <q-item-section>
            <q-item-label caption>Equipo</q-item-label>
            <q-item-label>{{ taskDetail.equipment_code }} – {{ taskDetail.equipment_name }}</q-item-label>
          </q-item-section>
        </q-item>
        <q-item>
          <q-item-section>
            <q-item-label caption>Ventana</q-item-label>
            <q-item-label>{{ fmtRange(taskDetail.window_start, taskDetail.window_end) }}</q-item-label>
          </q-item-section>
        </q-item>
        <q-item>
          <q-item-section>
            <q-item-label caption>Prioridad / estado</q-item-label>
            <q-item-label>{{ taskDetail.priority }} · {{ taskDetail.status }}</q-item-label>
          </q-item-section>
        </q-item>
        <q-item clickable v-close-popup>
          <q-item-section>Cerrar</q-item-section>
        </q-item>
      </q-list>
    </q-bottom-sheet>
  </q-page>
</template>
