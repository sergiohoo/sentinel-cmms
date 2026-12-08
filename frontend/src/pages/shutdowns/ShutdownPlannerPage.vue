<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'
import equipmentApi from '@/api/equipment'
import shutdownsApi from '@/api/shutdowns'
import workOrdersApi from '@/api/workOrders'

interface Division { id: string; code: string; name: string }
interface EquipmentOption { id: string; code: string; name: string }
interface UserOption { id: string; username: string; full_name?: string; role?: string }
interface WorkOrderOption { id: string; number: string; title: string; equipment_code?: string; estimated_hours?: string | number }
interface Phase {
  id?: string
  name: string
  order: number
  planned_start: string
  planned_end: string
  status: 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'DELAYED'
}
interface WoRow {
  phaseIndex: number
  work_order: string
  sequence: number
  depends_on: string[]
  notes: string
  swo_id?: string
}

const $q = useQuasar()
const route = useRoute()
const router = useRouter()

const isEdit = computed(() => !!route.params.id)
const shutdownId = computed(() => route.params.id as string | undefined)

const step = ref('basics')
const loading = ref(false)
const saving = ref(false)

const divisions = ref<Division[]>([])
const equipmentList = ref<EquipmentOption[]>([])
const users = ref<UserOption[]>([])
const workOrders = ref<WorkOrderOption[]>([])

const form = ref({
  id: '' as string,
  division: '' as string,
  name: '',
  code: '',
  shutdown_type: 'SEMIANNUAL',
  planned_start: '',
  planned_end: '',
  planning_deadline: '',
  notification_date: '',
  estimated_man_hours: '0',
  estimated_cost: '' as string,
  coordinator: '' as string,
  equipment: [] as string[],
  notes: '',
  phases: [] as Phase[],
  work_orders: [] as WoRow[],
})

const typeOptions = [
  { label: 'Semestral', value: 'SEMIANNUAL' },
  { label: 'Anual', value: 'ANNUAL' },
  { label: 'Emergencia', value: 'EMERGENCY' },
  { label: 'Oportunidad', value: 'OPPORTUNITY' },
]

const phaseStatusOptions = [
  { label: 'Pendiente', value: 'PENDING' },
  { label: 'En curso', value: 'IN_PROGRESS' },
  { label: 'Completada', value: 'COMPLETED' },
  { label: 'Demorada', value: 'DELAYED' },
]

const divisionOptions = computed(() =>
  divisions.value.map(d => ({ label: `${d.code} — ${d.name}`, value: d.id })),
)

const equipmentOptions = computed(() =>
  equipmentList.value.map(e => ({ label: `${e.code} — ${e.name}`, value: e.id })),
)

const coordinatorOptions = computed(() =>
  users.value
    .filter(u => ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'].includes(u.role || ''))
    .map(u => ({ label: `${u.full_name || u.username} (${u.role})`, value: u.id })),
)

const woOptions = computed(() =>
  workOrders.value.map(w => ({
    label: `${w.number} — ${w.title}${w.equipment_code ? ' · ' + w.equipment_code : ''}`,
    value: w.id,
  })),
)

async function loadRefs() {
  const [divResp, eqResp, usersResp, woResp] = await Promise.all([
    apiClient.get<any>('/divisions/'),
    equipmentApi.list({ page_size: 500 }),
    apiClient.get<any>('/auth/users/'),
    workOrdersApi.list({ page_size: 300 }),
  ])
  divisions.value = divResp.data.results || divResp.data
  equipmentList.value = (eqResp.data.results || []) as any
  users.value = usersResp.data.results || usersResp.data
  const wData = woResp.data as any
  workOrders.value = Array.isArray(wData) ? wData : (wData.results || [])
}

async function loadShutdown(id: string) {
  loading.value = true
  try {
    const { data } = await shutdownsApi.get(id)
    const d = data as any
    form.value.id = d.id
    form.value.division = d.division
    form.value.name = d.name ?? ''
    form.value.code = d.code ?? ''
    form.value.shutdown_type = d.shutdown_type ?? 'SEMIANNUAL'
    form.value.planned_start = (d.planned_start || '').slice(0, 16)
    form.value.planned_end = (d.planned_end || '').slice(0, 16)
    form.value.planning_deadline = (d.planning_deadline || '').slice(0, 10)
    form.value.notification_date = (d.notification_date || '').slice(0, 10)
    form.value.estimated_man_hours = d.estimated_man_hours ? String(d.estimated_man_hours) : '0'
    form.value.estimated_cost = d.estimated_cost ? String(d.estimated_cost) : ''
    form.value.coordinator = d.coordinator ?? ''
    form.value.notes = d.notes ?? ''
    form.value.equipment = (d.equipment_list || []).map((e: any) => e.id)
    form.value.phases = (d.phases || []).map((p: any) => ({
      id: p.id,
      name: p.name,
      order: p.order,
      planned_start: (p.planned_start || '').slice(0, 16),
      planned_end: (p.planned_end || '').slice(0, 16),
      status: p.status,
    }))
    form.value.work_orders = (d.shutdown_work_orders || []).map((swo: any) => ({
      phaseIndex: form.value.phases.findIndex(p => p.id === swo.phase),
      work_order: swo.work_order,
      sequence: swo.sequence,
      depends_on: (swo.depends_on_ids || []).map((x: any) => String(x)),
      notes: swo.notes || '',
      swo_id: swo.id,
    }))
  } finally {
    loading.value = false
  }
}

function addPhase() {
  form.value.phases.push({
    name: '',
    order: form.value.phases.length + 1,
    planned_start: form.value.planned_start,
    planned_end: form.value.planned_end,
    status: 'PENDING',
  })
}

function removePhase(idx: number) {
  form.value.phases.splice(idx, 1)
  form.value.phases.forEach((p, i) => { p.order = i + 1 })
  // Shift work orders assigned to later phases
  form.value.work_orders = form.value.work_orders.filter(w => w.phaseIndex !== idx)
  form.value.work_orders.forEach(w => {
    if (w.phaseIndex > idx) w.phaseIndex -= 1
  })
}

function addWorkOrderToPhase(phaseIndex: number) {
  form.value.work_orders.push({
    phaseIndex,
    work_order: '',
    sequence: form.value.work_orders.filter(w => w.phaseIndex === phaseIndex).length + 1,
    depends_on: [],
    notes: '',
  })
}

function removeWorkOrder(idx: number) {
  form.value.work_orders.splice(idx, 1)
}

function validateBasics() {
  if (!form.value.division) return 'Selecciona la división.'
  if (!form.value.name.trim()) return 'Ingresa un nombre.'
  if (!form.value.code.trim()) return 'Ingresa un código.'
  if (!form.value.planned_start || !form.value.planned_end) return 'Completa las fechas.'
  if (form.value.planned_start >= form.value.planned_end) return 'El fin debe ser posterior al inicio.'
  if (!form.value.planning_deadline) return 'Define la deadline de planificación.'
  if (!form.value.notification_date) return 'Define la fecha de notificación.'
  return null
}

function validatePhases() {
  if (!form.value.phases.length) return 'Agrega al menos una fase.'
  for (const [i, p] of form.value.phases.entries()) {
    if (!p.name.trim()) return `Fase ${i + 1}: ingresa un nombre.`
    if (!p.planned_start || !p.planned_end) return `Fase ${i + 1}: completa las fechas.`
    if (p.planned_start >= p.planned_end) return `Fase ${i + 1}: el fin debe ser posterior al inicio.`
  }
  return null
}

function next(target: string) {
  if (step.value === 'basics') {
    const err = validateBasics(); if (err) { $q.notify({ type: 'negative', message: err }); return }
  } else if (step.value === 'phases') {
    const err = validatePhases(); if (err) { $q.notify({ type: 'negative', message: err }); return }
  }
  step.value = target
}

function toShutdownPayload() {
  return {
    division: form.value.division,
    name: form.value.name,
    code: form.value.code,
    shutdown_type: form.value.shutdown_type,
    planned_start: new Date(form.value.planned_start).toISOString(),
    planned_end: new Date(form.value.planned_end).toISOString(),
    planning_deadline: form.value.planning_deadline,
    notification_date: form.value.notification_date,
    estimated_man_hours: form.value.estimated_man_hours,
    estimated_cost: form.value.estimated_cost || null,
    coordinator: form.value.coordinator || null,
    equipment: form.value.equipment,
    notes: form.value.notes,
    phases: form.value.phases.map(p => ({
      ...(p.id ? { id: p.id } : {}),
      name: p.name,
      order: p.order,
      planned_start: new Date(p.planned_start).toISOString(),
      planned_end: new Date(p.planned_end).toISOString(),
      status: p.status,
    })),
  }
}

async function save() {
  const b = validateBasics(); if (b) { $q.notify({ type: 'negative', message: b }); step.value = 'basics'; return }
  const p = validatePhases(); if (p) { $q.notify({ type: 'negative', message: p }); step.value = 'phases'; return }
  saving.value = true
  try {
    const payload = toShutdownPayload()
    let sid: string
    let createdPhases: any[] = []
    if (isEdit.value && shutdownId.value) {
      const { data } = await apiClient.put<any>(`/shutdowns/${shutdownId.value}/`, payload)
      sid = data.id
    } else {
      const { data } = await shutdownsApi.create(payload as any)
      sid = (data as any).id
    }
    // Refetch detail to get the phase ids
    const { data: detail } = await shutdownsApi.get(sid)
    createdPhases = (detail as any).phases || []

    // Push unassigned work orders to the add_work_order endpoint
    for (const wo of form.value.work_orders) {
      if (wo.swo_id) continue // already linked
      const phase = createdPhases[wo.phaseIndex]
      if (!phase || !wo.work_order) continue
      try {
        await shutdownsApi.addWorkOrder(sid, {
          phase: phase.id,
          work_order: wo.work_order,
          sequence: wo.sequence,
          notes: wo.notes,
        })
      } catch (err: any) {
        console.warn('Failed to add WO', wo, err?.response?.data)
      }
    }

    $q.notify({ type: 'positive', message: isEdit.value ? 'Parada actualizada' : 'Parada creada' })
    router.push({ name: 'shutdown-detail', params: { id: sid } })
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : JSON.stringify(v)}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

function cancel() {
  if (isEdit.value && shutdownId.value) {
    router.push({ name: 'shutdown-detail', params: { id: shutdownId.value } })
  } else {
    router.push({ name: 'shutdowns' })
  }
}

onMounted(async () => {
  await loadRefs()
  if (isEdit.value && shutdownId.value) {
    await loadShutdown(shutdownId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="cancel" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="event_busy" class="q-mr-sm" />
        {{ isEdit ? 'Editar parada' : 'Nueva parada de planta' }}
      </div>
    </div>

    <q-stepper v-model="step" color="primary" animated header-nav class="q-mb-md">
      <q-step name="basics" title="Datos básicos" icon="info" :done="step !== 'basics'">
        <div class="q-gutter-md">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.code" label="Código *" outlined :disable="isEdit" />
            </div>
            <div class="col-12 col-md-8">
              <q-input v-model="form.name" label="Nombre *" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-select v-model="form.division" :options="divisionOptions" emit-value map-options label="División *" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-select v-model="form.shutdown_type" :options="typeOptions" emit-value map-options label="Tipo" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.planned_start" label="Inicio planificado *" type="datetime-local" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.planned_end" label="Fin planificado *" type="datetime-local" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.planning_deadline" label="Deadline planificación *" type="date" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.notification_date" label="Fecha notificación *" type="date" outlined />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.estimated_man_hours" label="HH estimadas" type="number" step="0.01" outlined />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.estimated_cost" label="Costo estimado" type="number" step="0.01" outlined />
            </div>
            <div class="col-12 col-md-4">
              <q-select v-model="form.coordinator" :options="coordinatorOptions" emit-value map-options clearable label="Coordinador" outlined />
            </div>
            <div class="col-12">
              <q-input v-model="form.notes" label="Notas" type="textarea" autogrow outlined />
            </div>
          </div>
        </div>
        <q-stepper-navigation>
          <q-btn color="primary" label="Siguiente" no-caps @click="next('equipment')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="equipment" title="Equipos afectados" icon="precision_manufacturing" :done="['phases','work_orders','review'].includes(step)">
        <q-select
          v-model="form.equipment"
          :options="equipmentOptions"
          emit-value map-options multiple use-chips use-input input-debounce="300"
          label="Equipos afectados por la parada"
          outlined
        />
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'basics'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('phases')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="phases" title="Fases" icon="timeline" :done="['work_orders','review'].includes(step)">
        <div class="row items-center q-mb-md">
          <div class="text-subtitle1">Fases de la parada ({{ form.phases.length }})</div>
          <q-space />
          <q-btn color="primary" icon="add" label="Agregar fase" no-caps @click="addPhase" />
        </div>
        <div v-if="!form.phases.length" class="text-grey-6 text-center q-pa-md">
          Agrega al menos una fase para continuar.
        </div>
        <q-list separator>
          <q-item v-for="(phase, idx) in form.phases" :key="idx" class="q-py-md">
            <q-item-section avatar>
              <q-avatar color="primary" text-color="white" size="36px">{{ phase.order }}</q-avatar>
            </q-item-section>
            <q-item-section>
              <div class="row q-col-gutter-sm">
                <q-input v-model="phase.name" class="col-12 col-md-4" label="Nombre" outlined dense />
                <q-input v-model="phase.planned_start" class="col-12 col-md-3" type="datetime-local" label="Inicio" outlined dense />
                <q-input v-model="phase.planned_end" class="col-12 col-md-3" type="datetime-local" label="Fin" outlined dense />
                <q-select v-model="phase.status" :options="phaseStatusOptions" emit-value map-options class="col-12 col-md-2" label="Estado" outlined dense />
              </div>
            </q-item-section>
            <q-item-section side>
              <q-btn flat dense round icon="delete" color="negative" @click="removePhase(idx)" />
            </q-item-section>
          </q-item>
        </q-list>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'equipment'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('work_orders')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="work_orders" title="Órdenes de trabajo" icon="assignment" :done="step === 'review'">
        <div v-if="!form.phases.length" class="text-grey-6 text-center q-pa-md">
          Vuelve al paso anterior y agrega fases primero.
        </div>
        <div v-for="(phase, pIdx) in form.phases" :key="pIdx" class="q-mb-md">
          <q-card flat bordered>
            <q-card-section class="row items-center bg-blue-1">
              <div class="text-subtitle1 text-weight-medium">
                Fase {{ phase.order }}: {{ phase.name || '(sin nombre)' }}
              </div>
              <q-space />
              <q-btn color="primary" icon="add" label="Agregar OT" no-caps dense @click="addWorkOrderToPhase(pIdx)" />
            </q-card-section>
            <q-list separator>
              <q-item v-for="(wo, wIdx) in form.work_orders.filter(w => w.phaseIndex === pIdx)" :key="wIdx">
                <q-item-section>
                  <div class="row q-col-gutter-sm">
                    <q-select
                      v-model="wo.work_order"
                      :options="woOptions"
                      emit-value map-options use-input input-debounce="300"
                      class="col-12 col-md-6"
                      label="OT *"
                      outlined dense
                    />
                    <q-input v-model.number="wo.sequence" class="col-6 col-md-2" type="number" label="Sec." outlined dense />
                    <q-select
                      v-model="wo.depends_on"
                      :options="form.work_orders.filter(x => x !== wo && x.swo_id).map(x => ({ label: `Sec ${x.sequence}`, value: x.swo_id }))"
                      emit-value map-options multiple use-chips
                      class="col-12 col-md-4"
                      label="Depende de (ya guardadas)"
                      outlined dense
                    />
                    <q-input v-model="wo.notes" class="col-12" label="Notas" outlined dense />
                  </div>
                </q-item-section>
                <q-item-section side>
                  <q-btn flat dense round icon="delete" color="negative" @click="removeWorkOrder(form.work_orders.indexOf(wo))" />
                </q-item-section>
              </q-item>
            </q-list>
          </q-card>
        </div>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'phases'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('review')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="review" title="Revisión" icon="check_circle">
        <q-list bordered separator>
          <q-item>
            <q-item-section>
              <q-item-label caption>Código / Nombre</q-item-label>
              <q-item-label>{{ form.code }} — {{ form.name }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Ventana</q-item-label>
              <q-item-label>{{ form.planned_start }} → {{ form.planned_end }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Equipos afectados</q-item-label>
              <q-item-label>{{ form.equipment.length }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Fases</q-item-label>
              <q-item-label>{{ form.phases.length }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Órdenes de trabajo vinculadas</q-item-label>
              <q-item-label>{{ form.work_orders.length }}</q-item-label>
            </q-item-section>
          </q-item>
        </q-list>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'work_orders'" />
          <q-btn color="primary" :label="isEdit ? 'Guardar cambios' : 'Crear parada'" class="q-ml-sm" no-caps :loading="saving" @click="save" />
        </q-stepper-navigation>
      </q-step>
    </q-stepper>

    <q-inner-loading :showing="loading" />
  </div>
</template>
