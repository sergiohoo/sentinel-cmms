<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'
import equipmentApi from '@/api/equipment'
import maintenanceApi, {
  type CauseCode,
  type FailureCode,
  type RemedyCode,
} from '@/api/maintenance'
import workOrdersApi from '@/api/workOrders'
import { isCorrective } from '@/utils/workOrderClassification'

interface EquipmentOption {
  id: string
  code: string
  name: string
  area_name?: string
}

interface UserOption {
  id: string
  username: string
  full_name?: string
  role?: string
}

interface CrewOption {
  id: string
  user: string
  user_name?: string
  user_username?: string
  shift: string
  shift_name?: string
  supervisor?: string | null
  supervisor_name?: string | null
  supervisor_username?: string | null
}

interface PlanOption {
  id: string
  code: string
  name: string
}

interface ProcedureOption {
  id: string
  name: string
  plan?: string | null
  estimated_duration_minutes?: number
}

const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const { t } = useI18n()

const isEdit = computed(() => !!route.params.id)
const woId = computed(() => route.params.id as string | undefined)

const step = ref('basics')
const loading = ref(false)
const saving = ref(false)

const equipmentList = ref<EquipmentOption[]>([])
const users = ref<UserOption[]>([])
const activeCrew = ref<CrewOption[]>([])
const plans = ref<PlanOption[]>([])
const procedures = ref<ProcedureOption[]>([])
const failureCodes = ref<FailureCode[]>([])
const causeCodes = ref<CauseCode[]>([])
const remedyCodes = ref<RemedyCode[]>([])

const equipmentSearch = ref('')
const equipmentOptions = ref<EquipmentOption[]>([])

const form = ref({
  equipment: '' as string,
  maintenance_type: 'CM_PLANNED',
  priority: 'MEDIUM',
  title: '',
  description: '',
  window_start: '',
  window_ideal: '',
  window_end: '',
  estimated_hours: '' as string,
  assigned_to: null as string | null,
  assigned_crew: [] as string[],
  plan: null as string | null,
  procedure: null as string | null,
  failure_code: null as string | null,
  cause_code: null as string | null,
  remedy_code: null as string | null,
})

const maintenanceTypeOptions = [
  { label: 'Preventivo - Tiempo', value: 'PM_TIME' },
  { label: 'Preventivo - Uso', value: 'PM_USAGE' },
  { label: 'Preventivo - Condición', value: 'PM_CONDITION' },
  { label: 'Correctivo - Planificado', value: 'CM_PLANNED' },
  { label: 'Correctivo - Emergencia', value: 'CM_EMERGENCY' },
  { label: 'Predictivo', value: 'PDM' },
  { label: 'Mejora', value: 'IMPROVEMENT' },
]

const priorityOptions = [
  { label: 'Crítica', value: 'CRITICAL' },
  { label: 'Alta', value: 'HIGH' },
  { label: 'Media', value: 'MEDIUM' },
  { label: 'Baja', value: 'LOW' },
]

const isPM = computed(() => form.value.maintenance_type.startsWith('PM_'))
const isCM = computed(() => isCorrective(form.value.maintenance_type))
const showClassification = computed(
  () => isCM.value || !!form.value.failure_code || !!form.value.cause_code || !!form.value.remedy_code,
)

const failureCodeOptions = computed(() =>
  failureCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)
const causeCodeOptions = computed(() =>
  causeCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)
const remedyCodeOptions = computed(() =>
  remedyCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)

const filteredProcedures = computed(() => {
  if (form.value.plan) {
    return procedures.value.filter(p => p.plan === form.value.plan)
  }
  return procedures.value
})

// Build a map user_id -> crew header string ("[Turno Día / Juan P.]") so we
// can prefix dropdown labels with the active crew the user belongs to. Users
// without an active crew fall back to "Sin cuadrilla".
const crewLabelByUser = computed(() => {
  const map = new Map<string, string>()
  for (const crew of activeCrew.value) {
    const shiftName = crew.shift_name || 'Turno'
    const supName = crew.supervisor_name || crew.supervisor_username
    const label = supName ? `[${shiftName} / ${supName}]` : `[${shiftName}]`
    map.set(crew.user, label)
  }
  return map
})

function labeledOption(u: UserOption, includeRole: boolean) {
  const crew = crewLabelByUser.value.get(u.id) || '[Sin cuadrilla]'
  const base = u.full_name || u.username
  const suffix = includeRole && u.role ? ` (${u.role})` : ''
  return { label: `${crew} ${base}${suffix}`, value: u.id }
}

function sortByCrew(a: UserOption, b: UserOption) {
  const la = crewLabelByUser.value.get(a.id) || 'zz'
  const lb = crewLabelByUser.value.get(b.id) || 'zz'
  if (la === lb) {
    return (a.full_name || a.username).localeCompare(b.full_name || b.username)
  }
  return la.localeCompare(lb)
}

const assignableUsers = computed(() =>
  users.value
    .filter(u => u.role === 'TECHNICIAN' || u.role === 'SUPERVISOR')
    .slice()
    .sort(sortByCrew)
    .map(u => labeledOption(u, true)),
)

const crewOptions = computed(() =>
  users.value.slice().sort(sortByCrew).map(u => labeledOption(u, false)),
)

const planOptions = computed(() =>
  plans.value.map(p => ({ label: `${p.code} — ${p.name}`, value: p.id })),
)

const procedureOptions = computed(() =>
  filteredProcedures.value.map(p => ({ label: p.name, value: p.id })),
)

const selectedEquipment = computed(() =>
  equipmentList.value.find(e => e.id === form.value.equipment),
)

async function loadReferences() {
  loading.value = true
  try {
    const [
      eqResp, usersResp, plansResp, procsResp, crewResp,
      failureResp, causeResp, remedyResp,
    ] = await Promise.all([
      equipmentApi.list({ page_size: 500 }),
      apiClient.get<{ results?: UserOption[] } | UserOption[]>('/auth/users/'),
      apiClient.get<{ results?: PlanOption[] } | PlanOption[]>('/maintenance-plans/'),
      apiClient.get<{ results?: ProcedureOption[] } | ProcedureOption[]>('/maintenance-procedures/'),
      apiClient.get<{ results?: CrewOption[] } | CrewOption[]>('/auth/crew-assignments/', {
        params: { is_active: 'true', page_size: 500 },
      }),
      maintenanceApi.failureCodes.list(),
      maintenanceApi.causeCodes.list(),
      maintenanceApi.remedyCodes.list(),
    ])
    equipmentList.value = (eqResp.data.results || []) as EquipmentOption[]
    equipmentOptions.value = equipmentList.value
    const u = usersResp.data as any
    users.value = Array.isArray(u) ? u : (u.results || [])
    const pl = plansResp.data as any
    plans.value = Array.isArray(pl) ? pl : (pl.results || [])
    const pr = procsResp.data as any
    procedures.value = Array.isArray(pr) ? pr : (pr.results || [])
    const cw = crewResp.data as any
    activeCrew.value = Array.isArray(cw) ? cw : (cw.results || [])
    const fc = failureResp.data as any
    failureCodes.value = Array.isArray(fc) ? fc : (fc.results || [])
    const cc = causeResp.data as any
    causeCodes.value = Array.isArray(cc) ? cc : (cc.results || [])
    const rc = remedyResp.data as any
    remedyCodes.value = Array.isArray(rc) ? rc : (rc.results || [])
  } catch (err) {
    console.error('loadReferences failed', err)
  } finally {
    loading.value = false
  }
}

function filterEquipment(val: string, update: (fn: () => void) => void) {
  update(() => {
    if (!val) {
      equipmentOptions.value = equipmentList.value
      return
    }
    const needle = val.toLowerCase()
    equipmentOptions.value = equipmentList.value.filter(
      e => e.code.toLowerCase().includes(needle) || e.name.toLowerCase().includes(needle),
    )
  })
}

async function loadWorkOrder(id: string) {
  loading.value = true
  try {
    const { data } = await workOrdersApi.get(id)
    const d = data as any
    form.value = {
      equipment: d.equipment?.id || d.equipment || '',
      maintenance_type: d.maintenance_type ?? 'CM_PLANNED',
      priority: d.priority ?? 'MEDIUM',
      title: d.title ?? '',
      description: d.description ?? '',
      window_start: (d.window_start || '').slice(0, 16),
      window_ideal: (d.window_ideal || '').slice(0, 16),
      window_end: (d.window_end || '').slice(0, 16),
      estimated_hours: d.estimated_hours ? String(d.estimated_hours) : '',
      assigned_to: d.assigned_to?.id || d.assigned_to || null,
      assigned_crew: [],
      plan: d.plan?.id || d.plan || null,
      procedure: d.procedure?.id || d.procedure || null,
      failure_code: d.failure_code?.id || d.failure_code || null,
      cause_code: d.cause_code?.id || d.cause_code || null,
      remedy_code: d.remedy_code?.id || d.remedy_code || null,
    }
  } finally {
    loading.value = false
  }
}

function validateBasics() {
  if (!form.value.equipment) return 'Selecciona el equipo.'
  if (!form.value.title.trim()) return 'Ingresa un título.'
  if (!form.value.description.trim()) return 'Ingresa una descripción.'
  return null
}

function validateScheduling() {
  if (!form.value.window_start || !form.value.window_ideal || !form.value.window_end) {
    return 'Completa las tres fechas de la ventana.'
  }
  if (form.value.window_start > form.value.window_ideal) return 'El inicio no puede ser posterior a la fecha ideal.'
  if (form.value.window_ideal > form.value.window_end) return 'La fecha ideal no puede ser posterior al fin de ventana.'
  return null
}

function next(target: string) {
  if (step.value === 'basics') {
    const err = validateBasics()
    if (err) { $q.notify({ type: 'negative', message: err }); return }
  } else if (step.value === 'scheduling') {
    const err = validateScheduling()
    if (err) { $q.notify({ type: 'negative', message: err }); return }
  }
  step.value = target
}

function toPayload() {
  const p: Record<string, unknown> = {
    equipment: form.value.equipment,
    maintenance_type: form.value.maintenance_type,
    priority: form.value.priority,
    title: form.value.title,
    description: form.value.description,
    window_start: new Date(form.value.window_start).toISOString(),
    window_ideal: new Date(form.value.window_ideal).toISOString(),
    window_end: new Date(form.value.window_end).toISOString(),
  }
  if (form.value.estimated_hours) p.estimated_hours = form.value.estimated_hours
  if (form.value.assigned_to) p.assigned_to = form.value.assigned_to
  if (form.value.assigned_crew.length) p.assigned_crew = form.value.assigned_crew
  if (form.value.plan) p.plan = form.value.plan
  if (form.value.procedure) p.procedure = form.value.procedure
  if (isEdit.value) {
    p.failure_code = form.value.failure_code || null
    p.cause_code = form.value.cause_code || null
    p.remedy_code = form.value.remedy_code || null
  }
  return p
}

async function save() {
  const basicsErr = validateBasics()
  if (basicsErr) { $q.notify({ type: 'negative', message: basicsErr }); step.value = 'basics'; return }
  const schedErr = validateScheduling()
  if (schedErr) { $q.notify({ type: 'negative', message: schedErr }); step.value = 'scheduling'; return }

  saving.value = true
  try {
    const payload = toPayload()
    if (isEdit.value && woId.value) {
      const { data } = await workOrdersApi.update(woId.value, payload)
      $q.notify({ type: 'positive', message: 'OT actualizada' })
      router.push({ name: 'work-order-detail', params: { id: (data as any).id || woId.value } })
    } else {
      const { data } = await workOrdersApi.create(payload)
      $q.notify({ type: 'positive', message: `OT creada: ${(data as any).number}` })
      router.push({ name: 'work-order-detail', params: { id: (data as any).id } })
    }
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

function cancel() {
  if (isEdit.value && woId.value) {
    router.push({ name: 'work-order-detail', params: { id: woId.value } })
  } else {
    router.push({ name: 'work-orders' })
  }
}

onMounted(async () => {
  await loadReferences()
  if (isEdit.value && woId.value) {
    await loadWorkOrder(woId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="cancel" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        {{ isEdit ? 'Editar OT' : 'Nueva OT' }}
      </div>
    </div>

    <q-stepper
      v-model="step"
      color="primary"
      animated
      header-nav
      class="q-mb-md"
    >
      <q-step name="basics" title="Datos básicos" icon="description" :done="step !== 'basics'">
        <div class="q-gutter-md">
          <q-select
            v-model="form.equipment"
            :options="equipmentOptions.map(e => ({ label: `${e.code} — ${e.name}`, value: e.id }))"
            emit-value map-options
            use-input
            input-debounce="300"
            label="Equipo *"
            outlined
            @filter="filterEquipment"
          />
          <q-input v-model="form.title" label="Título *" outlined />
          <q-input v-model="form.description" label="Descripción *" type="textarea" autogrow outlined />
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-6">
              <q-select
                v-model="form.maintenance_type"
                :options="maintenanceTypeOptions"
                emit-value map-options
                label="Tipo de mantenimiento"
                outlined
              />
            </div>
            <div class="col-12 col-md-6">
              <q-select
                v-model="form.priority"
                :options="priorityOptions"
                emit-value map-options
                label="Prioridad"
                outlined
              />
            </div>
          </div>
        </div>
        <q-stepper-navigation>
          <q-btn color="primary" label="Siguiente" no-caps @click="next('scheduling')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="scheduling" title="Programación" icon="event" :done="['procedure','review'].includes(step)">
        <div class="q-gutter-md">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.window_start" label="Inicio ventana *" type="datetime-local" outlined />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.window_ideal" label="Fecha ideal *" type="datetime-local" outlined />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.window_end" label="Fin ventana *" type="datetime-local" outlined />
            </div>
          </div>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.estimated_hours" label="Horas estimadas" type="number" step="0.25" outlined />
            </div>
            <div class="col-12 col-md-8">
              <q-select
                v-model="form.assigned_to"
                :options="assignableUsers"
                emit-value map-options
                clearable
                label="Asignado a"
                outlined
              />
            </div>
          </div>
          <q-select
            v-model="form.assigned_crew"
            :options="crewOptions"
            emit-value map-options multiple use-chips
            label="Cuadrilla"
            outlined
          />
        </div>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'basics'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('procedure')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="procedure" title="Procedimiento" icon="checklist" :done="step === 'review'">
        <q-banner v-if="isPM && !form.plan" class="bg-amber-1 text-amber-10 q-mb-md" rounded>
          <q-icon name="warning" class="q-mr-sm" />
          Para OTs preventivas se recomienda vincular un plan y un procedimiento.
        </q-banner>
        <div class="q-gutter-md">
          <q-select
            v-model="form.plan"
            :options="planOptions"
            emit-value map-options clearable
            label="Plan de mantenimiento"
            outlined
          />
          <q-select
            v-model="form.procedure"
            :options="procedureOptions"
            emit-value map-options clearable
            label="Procedimiento (checklist)"
            outlined
            :hint="form.plan ? 'Filtrado por el plan seleccionado' : ''"
          />

          <template v-if="showClassification">
            <q-separator class="q-my-sm" />
            <div class="text-subtitle2 text-weight-bold">
              {{ t('workOrder.form.classificationSection') }}
            </div>
            <q-banner v-if="isCM" class="bg-amber-1 text-amber-10 q-my-sm" rounded dense>
              <q-icon name="warning" class="q-mr-sm" />
              {{ t('workOrder.form.classificationRequired') }}
            </q-banner>
            <q-select
              v-model="form.failure_code"
              :options="failureCodeOptions"
              emit-value map-options clearable
              use-input input-debounce="200"
              :label="t('workOrder.form.failureCode')"
              outlined
              @filter="(val, update) => update(() => {})"
            />
            <q-select
              v-model="form.cause_code"
              :options="causeCodeOptions"
              emit-value map-options clearable
              use-input input-debounce="200"
              :label="t('workOrder.form.causeCode')"
              outlined
              @filter="(val, update) => update(() => {})"
            />
            <q-select
              v-model="form.remedy_code"
              :options="remedyCodeOptions"
              emit-value map-options clearable
              use-input input-debounce="200"
              :label="t('workOrder.form.remedyCode')"
              outlined
              @filter="(val, update) => update(() => {})"
            />
          </template>
        </div>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'scheduling'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('review')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="review" title="Revisión" icon="check_circle">
        <q-list bordered separator>
          <q-item>
            <q-item-section>
              <q-item-label caption>Equipo</q-item-label>
              <q-item-label>{{ selectedEquipment ? `${selectedEquipment.code} — ${selectedEquipment.name}` : '—' }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Título</q-item-label>
              <q-item-label>{{ form.title }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Tipo / Prioridad</q-item-label>
              <q-item-label>{{ form.maintenance_type }} — {{ form.priority }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Ventana</q-item-label>
              <q-item-label>
                {{ form.window_start }} → {{ form.window_ideal }} → {{ form.window_end }}
              </q-item-label>
            </q-item-section>
          </q-item>
          <q-item v-if="form.assigned_to">
            <q-item-section>
              <q-item-label caption>Asignado</q-item-label>
              <q-item-label>{{ assignableUsers.find(u => u.value === form.assigned_to)?.label }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item v-if="form.procedure">
            <q-item-section>
              <q-item-label caption>Procedimiento</q-item-label>
              <q-item-label>{{ procedureOptions.find(p => p.value === form.procedure)?.label }}</q-item-label>
            </q-item-section>
          </q-item>
        </q-list>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'procedure'" />
          <q-btn color="primary" :label="isEdit ? 'Guardar cambios' : 'Crear OT'" class="q-ml-sm" :loading="saving" no-caps @click="save" />
        </q-stepper-navigation>
      </q-step>
    </q-stepper>

    <q-inner-loading :showing="loading" />
  </div>
</template>
