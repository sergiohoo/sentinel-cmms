<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'

import apiClient from '@/api/client'
import equipmentApi from '@/api/equipment'
import type { Equipment } from '@/types/domain'
import { usePlanningStore } from '@/stores/planning'

interface QuickCreateProps {
  modelValue: boolean
  /** User UUID who will own the new WO. */
  assigneeId: string | null
  /** Display label for the assignee (e.g. "Felipe Reyes · TECHNICIAN"). */
  assigneeLabel: string
  /** Division UUID of the assignee — used to filter the equipment dropdown. */
  assigneeDivisionId: string | null
  /** ISO date (YYYY-MM-DD) where the user clicked. */
  dropDate: string | null
  /** Optional default start time HH:MM (e.g. coming from AvailabilityFinder). */
  defaultStartTime?: string
  /** Optional default end time HH:MM. */
  defaultEndTime?: string
}

const props = defineProps<QuickCreateProps>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  done: []
}>()

const $q = useQuasar()
const store = usePlanningStore()

type MaintTypeOption = { label: string; value: string; titlePrefix: string }

const MAINTENANCE_TYPES: MaintTypeOption[] = [
  { label: 'Correctiva', value: 'CM_PLANNED', titlePrefix: 'Correctiva' },
  { label: 'Emergencia', value: 'CM_EMERGENCY', titlePrefix: 'Emergencia' },
  { label: 'Preventiva', value: 'PM_TIME', titlePrefix: 'Preventiva' },
  { label: 'Mejora', value: 'IMPROVEMENT', titlePrefix: 'Mejora' },
]

const PRIORITY_OPTIONS = [
  { label: 'Crítica', value: 'CRITICAL' },
  { label: 'Alta', value: 'HIGH' },
  { label: 'Media', value: 'MEDIUM' },
  { label: 'Baja', value: 'LOW' },
]

const equipments = ref<Equipment[]>([])
const equipmentLoading = ref(false)
const selectedEquipmentId = ref<string | null>(null)
const maintenanceType = ref<string>('CM_PLANNED')
const priority = ref<string>('MEDIUM')
const titleOverride = ref<string>('')
const descriptionOverride = ref<string>('')
const startTime = ref<string>('08:00')
const endTime = ref<string>('12:00')
const submitting = ref(false)

const equipmentOptions = computed(() =>
  equipments.value.map(e => ({
    label: `${e.code} · ${e.name}`,
    value: e.id,
  })),
)

const selectedEquipment = computed<Equipment | null>(() =>
  equipments.value.find(e => e.id === selectedEquipmentId.value) ?? null,
)

const autoTitle = computed(() => {
  const eq = selectedEquipment.value
  const mt = MAINTENANCE_TYPES.find(m => m.value === maintenanceType.value)
  if (!eq || !mt) return ''
  return `${mt.titlePrefix} — ${eq.code} ${eq.name}`
})

const autoDescription = computed(() => {
  const eq = selectedEquipment.value
  if (!eq || !props.dropDate) return ''
  return `OT generada desde planificación.\n` +
    `Equipo: ${eq.code} — ${eq.name}.\n` +
    `Ventana: ${props.dropDate} ${startTime.value}–${endTime.value}.`
})

const effectiveTitle = computed(() => titleOverride.value.trim() || autoTitle.value)
const effectiveDescription = computed(() =>
  descriptionOverride.value.trim() || autoDescription.value)

const isPastDate = computed(() => {
  if (!props.dropDate) return false
  const [y, m, d] = props.dropDate.split('-').map(Number)
  const dropDt = new Date(y, m - 1, d)
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return dropDt < today
})

const isValid = computed(() => {
  if (!props.assigneeId || !props.dropDate) return false
  if (isPastDate.value) return false
  if (!selectedEquipmentId.value) return false
  if (!effectiveTitle.value) return false
  if (startTime.value >= endTime.value) return false
  return true
})

async function loadEquipments() {
  equipmentLoading.value = true
  try {
    const params: Record<string, unknown> = { page_size: 500, is_active: true }
    if (props.assigneeDivisionId) {
      params['area__division'] = props.assigneeDivisionId
    }
    const { data } = await equipmentApi.list(params)
    const list = Array.isArray(data) ? data : (data?.results || [])
    equipments.value = list as Equipment[]
  } finally {
    equipmentLoading.value = false
  }
}

watch(() => props.modelValue, (open) => {
  if (open) {
    selectedEquipmentId.value = null
    maintenanceType.value = 'CM_PLANNED'
    priority.value = 'MEDIUM'
    titleOverride.value = ''
    descriptionOverride.value = ''
    startTime.value = props.defaultStartTime || '08:00'
    endTime.value = props.defaultEndTime || '12:00'
    loadEquipments()
  }
})

function buildLocalIso(date: string, hhmm: string): string {
  const [y, m, d] = date.split('-').map(Number)
  const [hh, mm] = hhmm.split(':').map(Number)
  return new Date(y, m - 1, d, hh, mm, 0).toISOString()
}

async function submit() {
  if (!isValid.value) return
  if (!props.assigneeId || !props.dropDate) return
  const windowStart = buildLocalIso(props.dropDate, startTime.value)
  const windowEnd = buildLocalIso(props.dropDate, endTime.value)
  const windowIdeal = windowStart  // start ≤ ideal ≤ end is enforced by backend

  const payload = {
    equipment: selectedEquipmentId.value,
    maintenance_type: maintenanceType.value,
    priority: priority.value,
    title: effectiveTitle.value,
    description: effectiveDescription.value || effectiveTitle.value,
    window_start: windowStart,
    window_ideal: windowIdeal,
    window_end: windowEnd,
    assigned_to: props.assigneeId,
  }

  submitting.value = true
  try {
    await apiClient.post('/work-orders/', payload)
    $q.notify({ type: 'positive', message: 'OT creada y asignada' })
    emit('done')
    emit('update:modelValue', false)
    await store.loadCalendar({ dimension: store.dimension })
  } catch (err: any) {
    $q.notify({
      type: 'negative',
      message: extractDrfError(err) || 'No se pudo crear la OT',
      timeout: 6000,
    })
  } finally {
    submitting.value = false
  }
}

/**
 * Convert a DRF error response into a single human-readable string.
 *
 * DRF returns one of:
 *  - { detail: "msg" } for top-level errors (auth, throttle, 404…)
 *  - { field_name: ["msg", "msg"] } for serializer field errors
 *  - { non_field_errors: ["msg"] } for serializer.validate() errors
 *  - a plain string in some edge cases
 */
function extractDrfError(err: any): string {
  const data = err?.response?.data
  if (!data) return ''
  if (typeof data === 'string') return data
  if (data.detail) return String(data.detail)
  const messages: string[] = []
  for (const [field, value] of Object.entries(data)) {
    const msgs = Array.isArray(value) ? value : [value]
    for (const m of msgs) {
      messages.push(field === 'non_field_errors' ? String(m) : `${field}: ${m}`)
    }
  }
  return messages.join(' · ')
}
</script>

<template>
  <q-dialog
    :model-value="modelValue"
    @update:model-value="(v) => emit('update:modelValue', v)"
  >
    <q-card style="min-width: 460px; max-width: 540px;">
      <q-card-section class="row items-center q-mb-none">
        <q-icon name="add_task" size="md" color="primary" class="q-mr-sm" />
        <div class="text-h6">Crear OT rápida</div>
        <q-space />
        <q-btn flat round icon="close" v-close-popup />
      </q-card-section>

      <q-card-section class="q-pt-none">
        <div class="text-caption text-grey-8">
          <q-icon name="person" size="xs" /> <strong>{{ assigneeLabel }}</strong>
          <span class="q-mx-sm">·</span>
          <q-icon name="event" size="xs" /> {{ dropDate }}
          <span class="q-mx-sm">·</span>
          <q-icon name="schedule" size="xs" /> {{ startTime }}–{{ endTime }}
        </div>
      </q-card-section>

      <q-separator />

      <q-banner v-if="isPastDate" dense class="bg-orange-2 text-orange-9 q-mx-md q-mt-sm">
        <template #avatar>
          <q-icon name="event_busy" />
        </template>
        No se pueden crear OTs en fechas pasadas. Para reasignar una OT existente
        que quedó incompleta, haz click sobre el bloque correspondiente.
      </q-banner>

      <!-- ─── Express section: lo único obligatorio ─── -->
      <q-card-section class="q-gutter-y-md">
        <q-select
          outlined
          v-model="selectedEquipmentId"
          :options="equipmentOptions"
          map-options emit-value
          use-input
          input-debounce="200"
          label="Equipo *"
          autofocus
          :loading="equipmentLoading"
          :no-options-message-text="equipmentLoading
            ? 'Cargando equipos…'
            : 'Sin equipos en esta división'"
        />

        <div>
          <div class="text-caption text-grey-7 q-mb-xs">Tipo</div>
          <q-btn-toggle
            v-model="maintenanceType"
            :options="MAINTENANCE_TYPES"
            no-caps spread dense
            toggle-color="primary"
          />
        </div>

        <div>
          <div class="text-caption text-grey-7 q-mb-xs">Prioridad</div>
          <q-btn-toggle
            v-model="priority"
            :options="PRIORITY_OPTIONS"
            no-caps spread dense
            toggle-color="primary"
          />
        </div>

        <div v-if="autoTitle" class="text-caption text-grey-7">
          <q-icon name="auto_fix_high" size="xs" class="q-mr-xs" />
          Título: <em>{{ autoTitle }}</em>
        </div>
      </q-card-section>

      <!-- ─── Personalizar (colapsado por default) ─── -->
      <q-expansion-item
        icon="tune"
        label="Personalizar (opcional)"
        header-class="text-caption text-grey-7"
      >
        <q-card-section class="q-gutter-y-sm">
          <q-input
            outlined dense
            v-model="titleOverride"
            label="Título personalizado"
            maxlength="300"
            :placeholder="autoTitle"
          />
          <q-input
            outlined dense type="textarea" rows="3"
            v-model="descriptionOverride"
            label="Descripción"
            :placeholder="autoDescription"
          />
          <div class="row q-gutter-x-sm">
            <q-input
              outlined dense type="time"
              v-model="startTime"
              label="Inicio"
              class="col"
            />
            <q-input
              outlined dense type="time"
              v-model="endTime"
              label="Fin"
              class="col"
            />
          </div>
        </q-card-section>
      </q-expansion-item>

      <q-card-actions align="right" class="q-pa-md">
        <q-btn flat label="Cancelar" v-close-popup />
        <q-btn
          unelevated color="primary"
          icon="add" label="Crear OT" no-caps size="md"
          :disable="!isValid"
          :loading="submitting"
          @click="submit"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>
