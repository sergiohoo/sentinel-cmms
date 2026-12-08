<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { CrewAssignment, CrewAssignmentPayload } from '@/api/crew'
import type { Shift } from '@/api/shifts'
import type { TeamMember } from '@/api/team'
import { useCrewStore } from '@/stores/crew'
import { useShiftStore } from '@/stores/shifts'
import { useTeamStore } from '@/stores/team'

const $q = useQuasar()
const { t } = useI18n()
const crewStore = useCrewStore()
const shiftStore = useShiftStore()
const teamStore = useTeamStore()

const loading = ref(false)
const dialog = ref(false)
const form = ref<CrewAssignmentPayload & { user?: string }>({})
const dialogContext = ref<{ shiftId: string; supervisorId: string | null }>({ shiftId: '', supervisorId: null })

async function loadAll() {
  loading.value = true
  try {
    await Promise.all([
      crewStore.fetchList({ is_active: 'true' }),
      shiftStore.fetchList(),
      teamStore.fetchList({ include_inactive: 'true' }),
    ])
  } finally {
    loading.value = false
  }
}

// Supervisors available as matrix columns (company users with SUPERVISOR role,
// active only). An extra "no supervisor" column is always shown so assignments
// without a supervisor are still visible.
const supervisors = computed(() =>
  teamStore.items.filter(u => u.role === 'SUPERVISOR' && u.is_active),
)

// Rows = active shifts.
const shifts = computed(() =>
  shiftStore.items.filter(s => s.is_active),
)

// Technicians currently without an active assignment (pool).
const assignedUserIds = computed(() => new Set(crewStore.items.map(a => a.user)))

const technicianPool = computed(() =>
  teamStore.items.filter(
    u => u.role === 'TECHNICIAN' && u.is_active && !assignedUserIds.value.has(u.id),
  ),
)

function cellKey(shiftId: string, supervisorId: string | null) {
  return `${shiftId}|${supervisorId || 'none'}`
}

const byCell = computed(() => {
  const map = new Map<string, CrewAssignment[]>()
  for (const a of crewStore.items) {
    const key = cellKey(a.shift, a.supervisor || null)
    const arr = map.get(key) || []
    arr.push(a)
    map.set(key, arr)
  }
  return map
})

function cellAssignments(shiftId: string, supervisorId: string | null) {
  return byCell.value.get(cellKey(shiftId, supervisorId)) || []
}

function openAssignDialog(shift: Shift, supervisor: TeamMember | null) {
  dialogContext.value = {
    shiftId: shift.id,
    supervisorId: supervisor ? supervisor.id : null,
  }
  form.value = {
    user: undefined,
    shift: shift.id,
    supervisor: supervisor ? supervisor.id : null,
    start_date: new Date().toISOString().slice(0, 10),
    notes: '',
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return t('crew.errors.unexpected')
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return t('crew.errors.unexpected')
}

async function submit() {
  if (!form.value.user) {
    $q.notify({ type: 'warning', message: t('crew.notify.selectTechnician') })
    return
  }
  try {
    await crewStore.createAssignment({
      user: form.value.user,
      shift: form.value.shift,
      supervisor: form.value.supervisor,
      start_date: form.value.start_date,
      notes: form.value.notes,
    })
    $q.notify({ type: 'positive', message: t('crew.notify.assigned') })
    dialog.value = false
    await loadAll()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function terminate(assignment: CrewAssignment) {
  $q.dialog({
    title: t('crew.terminateDialog.title'),
    message: t('crew.terminateDialog.message', {
      name: assignment.user_name || assignment.user_username,
    }),
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await crewStore.terminate(assignment.id)
      $q.notify({ type: 'positive', message: t('crew.notify.terminated') })
      await loadAll()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

const supervisorOptions = computed(() => supervisors.value)

onMounted(loadAll)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <div class="text-h5 text-weight-bold">
        <q-icon name="groups" class="q-mr-sm" />
        {{ $t('crew.title') }}
      </div>
      <q-space />
      <q-btn flat no-caps icon="refresh" :label="$t('crew.reload')" :loading="loading" @click="loadAll" />
    </div>

    <div class="row q-col-gutter-md">
      <!-- Matrix -->
      <div class="col-12 col-md-9">
        <q-card flat bordered>
          <q-card-section class="text-subtitle2">
            {{ $t('crew.matrix.title') }}
            <span class="text-caption text-grey-6 q-ml-sm">
              {{ $t('crew.matrix.hint') }}
            </span>
          </q-card-section>
          <q-separator />
          <div v-if="!shifts.length" class="q-pa-lg text-center text-grey-6">
            {{ $t('crew.matrix.noShifts') }}
          </div>
          <div v-else class="q-pa-md" style="overflow-x: auto">
            <table class="crew-matrix">
              <thead>
                <tr>
                  <th class="axis">{{ $t('crew.matrix.axisLabel') }}</th>
                  <th v-for="sv in supervisorOptions" :key="sv.id">
                    {{ sv.full_name || sv.username }}
                  </th>
                  <th class="no-supervisor">{{ $t('crew.matrix.noSupervisor') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="shift in shifts" :key="shift.id">
                  <th class="axis">
                    <div>{{ shift.name }}</div>
                    <div class="text-caption text-grey-6">
                      {{ shift.days_on }}×{{ shift.days_off }} · {{ shift.start_time }}–{{ shift.end_time }}
                    </div>
                  </th>
                  <td
                    v-for="sv in supervisorOptions"
                    :key="sv.id"
                    class="cell"
                    @click="openAssignDialog(shift, sv)"
                  >
                    <div class="cell-body">
                      <q-chip
                        v-for="a in cellAssignments(shift.id, sv.id)"
                        :key="a.id"
                        dense removable color="primary" text-color="white"
                        @click.stop
                        @remove="terminate(a)"
                      >
                        {{ a.user_name || a.user_username }}
                      </q-chip>
                      <div v-if="!cellAssignments(shift.id, sv.id).length" class="add-hint">
                        {{ $t('crew.matrix.addHint') }}
                      </div>
                    </div>
                  </td>
                  <td class="cell" @click="openAssignDialog(shift, null)">
                    <div class="cell-body">
                      <q-chip
                        v-for="a in cellAssignments(shift.id, null)"
                        :key="a.id"
                        dense removable color="grey"
                        @click.stop
                        @remove="terminate(a)"
                      >
                        {{ a.user_name || a.user_username }}
                      </q-chip>
                      <div v-if="!cellAssignments(shift.id, null).length" class="add-hint">
                        {{ $t('crew.matrix.addHint') }}
                      </div>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </q-card>
      </div>

      <!-- Pool -->
      <div class="col-12 col-md-3">
        <q-card flat bordered>
          <q-card-section class="text-subtitle2">
            {{ $t('crew.pool.title') }}
            <div class="text-caption text-grey-6">
              {{ $t('crew.pool.count', { count: technicianPool.length }) }}
            </div>
          </q-card-section>
          <q-separator />
          <q-list dense>
            <q-item v-for="u in technicianPool" :key="u.id">
              <q-item-section avatar>
                <q-avatar size="28px" color="grey-3" text-color="grey-9">
                  {{ (u.first_name || u.username).charAt(0).toUpperCase() }}
                </q-avatar>
              </q-item-section>
              <q-item-section>
                <q-item-label>{{ u.full_name || u.username }}</q-item-label>
                <q-item-label caption>{{ u.username }}</q-item-label>
              </q-item-section>
            </q-item>
            <q-item v-if="!technicianPool.length">
              <q-item-section class="text-grey-6 text-caption">
                {{ $t('crew.pool.allAssigned') }}
              </q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </div>
    </div>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 420px">
        <q-card-section>
          <div class="text-h6">{{ $t('crew.dialog.title') }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-model="form.user"
            :options="technicianPool.map(u => ({ label: u.full_name || u.username, value: u.id }))"
            emit-value map-options
            :label="$t('crew.dialog.technicianRequired')" outlined dense
            :disable="!technicianPool.length"
            :hint="technicianPool.length ? '' : $t('crew.dialog.noPoolHint')"
          />
          <q-input
            v-model="form.start_date"
            :label="$t('crew.dialog.startDateRequired')"
            outlined dense type="date"
          />
          <q-input
            v-model="form.notes"
            :label="$t('crew.dialog.notes')"
            outlined dense type="textarea" autogrow
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="$t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="$t('crew.dialog.assignButton')"
            :loading="crewStore.saving"
            @click="submit"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>

<style scoped>
.crew-matrix {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
}
.crew-matrix th,
.crew-matrix td {
  border: 1px solid #e0e0e0;
  padding: 8px;
  vertical-align: top;
}
.crew-matrix th.axis {
  background: #f5f5f5;
  text-align: left;
  min-width: 160px;
}
.crew-matrix thead th {
  background: #fafafa;
  font-weight: 600;
  position: sticky;
  top: 0;
}
.crew-matrix td.cell {
  min-width: 160px;
  cursor: pointer;
  transition: background 150ms ease;
}
.crew-matrix td.cell:hover {
  background: #e3f2fd;
}
.cell-body {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-height: 48px;
  align-items: center;
}
.add-hint {
  color: #9e9e9e;
  font-style: italic;
  font-size: 12px;
}
</style>
