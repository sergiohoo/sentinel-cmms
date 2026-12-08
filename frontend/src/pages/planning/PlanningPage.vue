<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'

import apiClient from '@/api/client'
import type { AvailabilityCandidate, PlanningDimension, PlanningTask } from '@/api/planning'
import teamApi, { type TeamMember } from '@/api/team'
import { usePlanningStore } from '@/stores/planning'

import AssignTaskDialog from './AssignTaskDialog.vue'
import AvailabilityFinder from './AvailabilityFinder.vue'
import PlanningCalendarGrid from './PlanningCalendarGrid.vue'
import PlanningProposalsTray from './PlanningProposalsTray.vue'
import QuickCreateWorkOrderDialog from './QuickCreateWorkOrderDialog.vue'
import UnassignedTasksDrawer from './UnassignedTasksDrawer.vue'
import WeekNavigator from './WeekNavigator.vue'

interface Division {
  id: string
  code: string
  name: string
}

const $q = useQuasar()
const store = usePlanningStore()

const divisions = ref<Division[]>([])
const teamMembers = ref<TeamMember[]>([])

const tab = ref<PlanningDimension>('people')
const selectedTask = ref<PlanningTask | null>(null)
const assignOpen = ref(false)
const availabilityOpen = ref(false)
const proposalsOpen = ref(true)
const unassignedOpen = ref(true)

// Quick-create WO from an empty cell of a person row OR from an availability pick.
const quickCreateOpen = ref(false)
const quickCreateAssigneeId = ref<string | null>(null)
const quickCreateAssigneeLabel = ref<string>('')
const quickCreateAssigneeDivisionId = ref<string | null>(null)
const quickCreateDate = ref<string | null>(null)
const quickCreateStartTime = ref<string | undefined>()
const quickCreateEndTime = ref<string | undefined>()

const userOptions = computed(() =>
  teamMembers.value
    .filter(m => m.is_active)
    .map(m => ({
      id: m.id,
      label: `${m.full_name || m.username} · ${m.role}${m.division_name ? ' · ' + m.division_name : ''}`,
    })),
)

const weekEnd = computed(() => {
  const [y, m, d] = store.weekStart.split('-').map(Number)
  const end = new Date(y, m - 1, d + 6)
  return end.toISOString().slice(0, 10)
})

async function refreshAll() {
  try {
    await Promise.all([
      store.loadCalendar({ dimension: tab.value }),
      store.loadProposals({ status: 'PENDING' }),
    ])
  } catch (err: any) {
    $q.notify({ type: 'negative', message: err?.message || 'Error al cargar el calendario' })
  }
}

async function loadFiltersOnce() {
  try {
    const { data } = await apiClient.get<{ results?: Division[] } | Division[]>('/divisions/', {
      params: { page_size: 200 },
    })
    divisions.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    /* the user may not have access to /divisions/ — leave empty */
  }
  try {
    const { data } = await teamApi.list({ page_size: 500, is_active: true })
    teamMembers.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    /* technicians may not be able to list users — keep empty */
  }
}

function onTaskClick(task: PlanningTask) {
  selectedTask.value = task
  assignOpen.value = true
}

const ASSIGNABLE_ROLES = new Set(['TECHNICIAN', 'SUPERVISOR'])

function onCellClick(payload: { rowId: string; date: string }) {
  // 'crews' dimension: empty-cell action is deferred (a Shift is not a direct
  // user assignment — would require picking a crew member first).
  if (tab.value !== 'people') return
  const row = store.rows.find(r => r.id === payload.rowId)
  if (!row || row.kind !== 'user') return
  if (!row.role || !ASSIGNABLE_ROLES.has(row.role)) {
    $q.notify({
      type: 'info',
      message: `${row.label} (${row.role}) no puede recibir OTs asignadas. Solo técnicos y supervisores.`,
      timeout: 4000,
    })
    return
  }
  quickCreateAssigneeId.value = row.id
  quickCreateAssigneeLabel.value = row.label
  quickCreateAssigneeDivisionId.value = row.division?.id ?? null
  quickCreateDate.value = payload.date
  quickCreateStartTime.value = undefined
  quickCreateEndTime.value = undefined
  quickCreateOpen.value = true
}

function onAvailabilityPick(payload: {
  candidate: AvailabilityCandidate
  atIso: string
  durationHours: number
}) {
  const { candidate, atIso, durationHours } = payload
  const at = new Date(atIso)

  // Block past dates here too — same rule as cell-click. The backend
  // already rejects, but failing fast in the UI is better UX.
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const atDay = new Date(at.getFullYear(), at.getMonth(), at.getDate())
  if (atDay < today) {
    $q.notify({
      type: 'warning',
      message: 'No se pueden crear OTs en fechas pasadas. Cambia la fecha de Disponibilidad.',
      timeout: 4000,
    })
    return
  }

  const pad = (n: number) => String(n).padStart(2, '0')
  const dropDate = `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`
  const startTime = `${pad(at.getHours())}:${pad(at.getMinutes())}`
  const endMinutes = Math.min(
    at.getHours() * 60 + at.getMinutes() + Math.round(durationHours * 60),
    23 * 60 + 59,
  )
  const endTime = `${pad(Math.floor(endMinutes / 60))}:${pad(endMinutes % 60)}`

  // Close availability and pop the QuickCreate with assignee + date + range pre-filled.
  availabilityOpen.value = false
  quickCreateAssigneeId.value = candidate.user_id
  quickCreateAssigneeLabel.value = `${candidate.name} · ${candidate.role}`
  quickCreateAssigneeDivisionId.value = candidate.division?.id ?? null
  quickCreateDate.value = dropDate
  quickCreateStartTime.value = startTime
  quickCreateEndTime.value = endTime
  quickCreateOpen.value = true
}

onMounted(async () => {
  await loadFiltersOnce()
  await refreshAll()
})
</script>

<template>
  <q-page class="q-pa-md">
    <div class="row items-center q-mb-md q-gutter-x-sm">
      <div class="text-h5 text-weight-bold">
        <q-icon name="calendar_view_week" class="q-mr-sm" />
        Planificación operacional
      </div>
      <q-space />
      <WeekNavigator
        :week-start="store.weekStart"
        :week-end="weekEnd"
        @prev="() => { store.previousWeek(); refreshAll() }"
        @today="() => { store.jumpToToday(); refreshAll() }"
        @next="() => { store.nextWeek(); refreshAll() }"
      />
      <q-select
        outlined dense
        v-model="store.filterDivision"
        :options="[{ label: 'Todas', value: null }, ...divisions.map(d => ({ label: d.name, value: d.id }))]"
        emit-value map-options
        label="División"
        style="min-width: 180px;"
        @update:model-value="refreshAll"
      />
      <q-btn color="warning" icon="bolt" no-caps label="Disponibilidad"
             @click="availabilityOpen = true" />
      <q-btn flat icon="auto_awesome" no-caps :label="`Propuestas (${store.pendingProposalsCount})`"
             @click="proposalsOpen = !proposalsOpen" />
      <q-btn flat icon="inbox" no-caps :label="`Sin asignar (${store.unassignedTasks.length})`"
             @click="unassignedOpen = !unassignedOpen" />
    </div>

    <q-tabs v-model="tab" dense align="left" no-caps active-color="primary"
            indicator-color="primary" inline-label class="q-mb-sm"
            @update:model-value="refreshAll">
      <q-tab name="people" icon="person" label="Personas" />
      <q-tab name="crews" icon="groups" label="Cuadrillas" />
    </q-tabs>

    <div class="row items-center q-gutter-x-md q-mb-sm text-caption text-grey-8">
      <div class="row items-center q-gutter-x-xs">
        <span class="text-weight-medium">Prioridad OT:</span>
        <q-chip dense square size="sm" class="bg-red-2 text-red-9">Crítica</q-chip>
        <q-chip dense square size="sm" class="bg-orange-2 text-orange-9">Alta</q-chip>
        <q-chip dense square size="sm" class="bg-blue-2 text-blue-9">Media</q-chip>
        <q-chip dense square size="sm" class="bg-grey-3 text-grey-9">Baja</q-chip>
      </div>
      <q-separator vertical />
      <div class="row items-center q-gutter-x-xs">
        <span class="text-weight-medium">Carga del día:</span>
        <q-chip dense square size="sm" style="background:#2E7D32;color:#fff;">&lt; 60%</q-chip>
        <q-chip dense square size="sm" style="background:#F9A825;color:#fff;">60–90%</q-chip>
        <q-chip dense square size="sm" style="background:#C62828;color:#fff;">≥ 90%</q-chip>
        <span class="text-grey-7">(barras junto al nombre, lun→dom)</span>
      </div>
    </div>

    <div class="row no-wrap planning-layout">
      <UnassignedTasksDrawer
        v-model="unassignedOpen"
        :tasks="store.unassignedTasks"
        @task-click="onTaskClick"
      />
      <div class="col q-px-sm">
        <q-spinner v-if="store.loading" color="primary" />
        <PlanningCalendarGrid
          v-else
          :rows="store.rows"
          :week-start="store.weekStart"
          :truncated="store.truncated"
          @task-click="onTaskClick"
          @cell-click="onCellClick"
        />
      </div>
      <PlanningProposalsTray v-model="proposalsOpen" />
    </div>
    <AvailabilityFinder
      v-model="availabilityOpen"
      :default-division-id="store.filterDivision"
      :divisions="divisions"
      @pick="onAvailabilityPick"
    />
    <AssignTaskDialog
      v-model="assignOpen"
      :task="selectedTask"
      :candidate-users="userOptions"
      @done="refreshAll"
    />
    <QuickCreateWorkOrderDialog
      v-model="quickCreateOpen"
      :assignee-id="quickCreateAssigneeId"
      :assignee-label="quickCreateAssigneeLabel"
      :assignee-division-id="quickCreateAssigneeDivisionId"
      :drop-date="quickCreateDate"
      :default-start-time="quickCreateStartTime"
      :default-end-time="quickCreateEndTime"
      @done="refreshAll"
    />
  </q-page>
</template>
