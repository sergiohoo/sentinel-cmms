<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'
import equipmentApi from '@/api/equipment'
import maintenancePlansApi, {
  type ProcedureAttachedRow,
} from '@/api/maintenancePlans'
import AddProcedureToPlanDialog from '@/components/maintenance/AddProcedureToPlanDialog.vue'

interface EquipmentOption { id: string; code: string; name: string }

interface Trigger {
  id?: string
  trigger_type: 'CALENDAR' | 'METER' | 'CONDITION'
  interval_days?: number | null
  cron_expression?: string
  meter_type?: string
  meter_interval?: string
  condition_parameter?: string
  condition_operator?: string
  condition_threshold?: string
  tolerance_before: number
  tolerance_after: number
}

interface PlanForm {
  id?: string
  code: string
  name: string
  description: string
  maintenance_type: string
  is_active: boolean
  equipment: string[]
  triggers: Trigger[]
}

const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const { t } = useI18n()

const isEdit = computed(() => !!route.params.id)
const planId = computed(() => route.params.id as string | undefined)

const loading = ref(false)
const saving = ref(false)
const equipmentList = ref<EquipmentOption[]>([])

// Bloque 2.A.7 — procedures attached to this plan via PlanProcedure.
const proceduresAttached = ref<ProcedureAttachedRow[]>([])
const addProcedureDialogOpen = ref(false)
const excludeProcedureIds = computed(
  () => proceduresAttached.value.map(r => r.procedure.id),
)
const procedureColumns = computed(() => [
  {
    name: 'order', label: t('plan.procedures.columnOrder'),
    field: (r: ProcedureAttachedRow) => r.order,
    align: 'left' as const, sortable: true,
  },
  {
    name: 'name', label: t('plan.procedures.columnName'),
    field: (r: ProcedureAttachedRow) => r.procedure.name,
    align: 'left' as const,
  },
  {
    name: 'duration', label: t('plan.procedures.columnDuration'),
    field: (r: ProcedureAttachedRow) =>
      `${r.procedure.estimated_duration_minutes} ${t('plan.procedures.minutesShort')}`,
    align: 'left' as const,
  },
  {
    name: 'frequency', label: t('plan.procedures.columnFrequency'),
    field: (r: ProcedureAttachedRow) => {
      const fo = r.frequency_override as { interval_days?: number } | null
      return fo && fo.interval_days
        ? `${fo.interval_days} ${t('plan.procedures.daysShort')}`
        : t('plan.procedures.frequencyDefault')
    },
    align: 'left' as const,
  },
  {
    name: 'actions', label: t('plan.procedures.columnActions'),
    field: 'actions', align: 'right' as const,
  },
])

const form = ref<PlanForm>({
  code: '',
  name: '',
  description: '',
  maintenance_type: 'PM_TIME',
  is_active: true,
  equipment: [],
  triggers: [],
})

const typeOptions = [
  { label: 'Preventivo - Tiempo', value: 'PM_TIME' },
  { label: 'Preventivo - Uso', value: 'PM_USAGE' },
  { label: 'Preventivo - Condición', value: 'PM_CONDITION' },
  { label: 'Predictivo', value: 'PDM' },
  { label: 'Mejora', value: 'IMPROVEMENT' },
]

const triggerTypeOptions = [
  { label: 'Calendario', value: 'CALENDAR' },
  { label: 'Medidor (horas, km, ciclos)', value: 'METER' },
  { label: 'Condición', value: 'CONDITION' },
]

const conditionOperatorOptions = ['>', '<', '>=', '<=', '=']

const equipmentOptions = computed(() =>
  equipmentList.value.map(e => ({ label: `${e.code} — ${e.name}`, value: e.id })),
)

async function loadRefs() {
  const { data } = await equipmentApi.list({ page_size: 500 })
  equipmentList.value = (data.results || []) as any
}

async function loadPlan(id: string) {
  loading.value = true
  try {
    const { data } = await apiClient.get<any>(`/maintenance-plans/${id}/`)
    form.value = {
      id: data.id,
      code: data.code,
      name: data.name,
      description: data.description ?? '',
      maintenance_type: data.maintenance_type,
      is_active: data.is_active,
      equipment: (data.equipment_list || []).map((e: any) => e.id),
      triggers: (data.triggers || []).map((t: any) => ({
        id: t.id,
        trigger_type: t.trigger_type,
        interval_days: t.interval_days,
        cron_expression: t.cron_expression ?? '',
        meter_type: t.meter_type ?? '',
        meter_interval: t.meter_interval ? String(t.meter_interval) : '',
        condition_parameter: t.condition_parameter ?? '',
        condition_operator: t.condition_operator ?? '',
        condition_threshold: t.condition_threshold ? String(t.condition_threshold) : '',
        tolerance_before: t.tolerance_before ?? 3,
        tolerance_after: t.tolerance_after ?? 3,
      })),
    }
    proceduresAttached.value = Array.isArray(data.procedures_attached)
      ? (data.procedures_attached as ProcedureAttachedRow[])
      : []
  } finally {
    loading.value = false
  }
}

async function refreshAttached() {
  if (!planId.value) return
  const { data } = await apiClient.get<any>(`/maintenance-plans/${planId.value}/`)
  proceduresAttached.value = Array.isArray(data.procedures_attached)
    ? (data.procedures_attached as ProcedureAttachedRow[])
    : []
}

function openAddProcedureDialog() {
  if (!planId.value) return
  addProcedureDialogOpen.value = true
}

async function onProcedureAdded() {
  await refreshAttached()
}

function confirmDetach(row: ProcedureAttachedRow) {
  if (!planId.value) return
  $q.dialog({
    title: t('plan.procedures.detachConfirmTitle'),
    message: t('plan.procedures.detachConfirmMessage'),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await maintenancePlansApi.detachProcedure(planId.value!, row.procedure.id)
      $q.notify({ type: 'positive', message: t('plan.procedures.detachSuccess') })
      await refreshAttached()
    } catch {
      $q.notify({ type: 'negative', message: t('plan.procedures.detachError') })
    }
  })
}

function addTrigger() {
  form.value.triggers.push({
    trigger_type: 'CALENDAR',
    interval_days: 30,
    tolerance_before: 3,
    tolerance_after: 3,
  })
}

function removeTrigger(idx: number) {
  form.value.triggers.splice(idx, 1)
}

function cleanTrigger(t: Trigger) {
  const base: any = {
    trigger_type: t.trigger_type,
    tolerance_before: t.tolerance_before,
    tolerance_after: t.tolerance_after,
  }
  if (t.id) base.id = t.id
  if (t.trigger_type === 'CALENDAR') {
    if (t.interval_days) base.interval_days = t.interval_days
    if (t.cron_expression) base.cron_expression = t.cron_expression
  } else if (t.trigger_type === 'METER') {
    base.meter_type = t.meter_type
    base.meter_interval = t.meter_interval
  } else if (t.trigger_type === 'CONDITION') {
    base.condition_parameter = t.condition_parameter
    base.condition_operator = t.condition_operator
    base.condition_threshold = t.condition_threshold
  }
  return base
}

async function save() {
  if (!form.value.code.trim() || !form.value.name.trim()) {
    $q.notify({ type: 'negative', message: 'Código y nombre son obligatorios.' })
    return
  }
  if (!form.value.triggers.length) {
    $q.notify({ type: 'negative', message: 'Agrega al menos un trigger.' })
    return
  }
  saving.value = true
  try {
    const payload: any = {
      code: form.value.code,
      name: form.value.name,
      description: form.value.description,
      maintenance_type: form.value.maintenance_type,
      is_active: form.value.is_active,
      equipment: form.value.equipment,
      triggers: form.value.triggers.map(cleanTrigger),
    }
    if (isEdit.value && planId.value) {
      await apiClient.put(`/maintenance-plans/${planId.value}/`, payload)
      $q.notify({ type: 'positive', message: 'Plan actualizado' })
    } else {
      await apiClient.post('/maintenance-plans/', payload)
      $q.notify({ type: 'positive', message: 'Plan creado' })
    }
    router.push({ name: 'maintenance-plans' })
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
  router.push({ name: 'maintenance-plans' })
}

onMounted(async () => {
  await loadRefs()
  if (isEdit.value && planId.value) {
    await loadPlan(planId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="cancel" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="event_repeat" class="q-mr-sm" />
        {{ isEdit ? 'Editar plan de mantenimiento' : 'Nuevo plan de mantenimiento' }}
      </div>
    </div>

    <q-card>
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Información general</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-4">
            <q-input v-model="form.code" label="Código *" outlined dense :disable="isEdit" />
          </div>
          <div class="col-12 col-md-8">
            <q-input v-model="form.name" label="Nombre *" outlined dense />
          </div>
          <div class="col-12 col-md-6">
            <q-select
              v-model="form.maintenance_type"
              :options="typeOptions"
              emit-value map-options
              label="Tipo de mantenimiento"
              outlined dense
            />
          </div>
          <div class="col-12 col-md-6 flex items-center">
            <q-toggle v-model="form.is_active" label="Activo" />
          </div>
          <div class="col-12">
            <q-input v-model="form.description" label="Descripción" type="textarea" autogrow outlined dense />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Equipos asociados</div>
        <q-select
          v-model="form.equipment"
          :options="equipmentOptions"
          emit-value map-options multiple use-chips use-input input-debounce="300"
          label="Equipos"
          outlined dense
        />
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="row items-center q-mb-md">
          <div class="text-subtitle1 text-weight-bold">Triggers ({{ form.triggers.length }})</div>
          <q-space />
          <q-btn color="primary" icon="add" label="Agregar trigger" no-caps dense @click="addTrigger" />
        </div>

        <div v-if="!form.triggers.length" class="text-grey-6 text-center q-pa-md">
          Agrega al menos un trigger para que el plan genere OTs automáticamente.
        </div>

        <q-list separator>
          <q-expansion-item
            v-for="(trig, idx) in form.triggers"
            :key="idx"
            expand-separator
          >
            <template #header>
              <q-item-section avatar>
                <q-avatar color="primary" text-color="white" size="32px" icon="event" />
              </q-item-section>
              <q-item-section>
                <q-item-label class="text-weight-medium">
                  Trigger {{ idx + 1 }} — {{ triggerTypeOptions.find(o => o.value === trig.trigger_type)?.label }}
                </q-item-label>
                <q-item-label caption>
                  <span v-if="trig.trigger_type === 'CALENDAR' && trig.interval_days">
                    Cada {{ trig.interval_days }} días
                  </span>
                  <span v-else-if="trig.trigger_type === 'METER'">
                    {{ trig.meter_type }} cada {{ trig.meter_interval }}
                  </span>
                  <span v-else-if="trig.trigger_type === 'CONDITION'">
                    {{ trig.condition_parameter }} {{ trig.condition_operator }} {{ trig.condition_threshold }}
                  </span>
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <q-btn flat dense round icon="delete" color="negative" @click.stop="removeTrigger(idx)" />
              </q-item-section>
            </template>

            <q-card flat>
              <q-card-section class="q-gutter-sm">
                <q-select
                  v-model="trig.trigger_type"
                  :options="triggerTypeOptions"
                  emit-value map-options
                  label="Tipo de trigger"
                  outlined dense
                />

                <template v-if="trig.trigger_type === 'CALENDAR'">
                  <div class="row q-col-gutter-sm">
                    <q-input v-model.number="trig.interval_days" class="col" label="Intervalo (días)" type="number" outlined dense />
                    <q-input v-model="trig.cron_expression" class="col" label="Cron (opcional)" outlined dense placeholder="0 8 * * 1" />
                  </div>
                </template>

                <template v-if="trig.trigger_type === 'METER'">
                  <div class="row q-col-gutter-sm">
                    <q-input v-model="trig.meter_type" class="col" label="Tipo de medidor *" outlined dense placeholder="hours, km, cycles" />
                    <q-input v-model="trig.meter_interval" class="col" label="Intervalo *" type="number" step="0.01" outlined dense />
                  </div>
                </template>

                <template v-if="trig.trigger_type === 'CONDITION'">
                  <div class="row q-col-gutter-sm">
                    <q-input v-model="trig.condition_parameter" class="col" label="Parámetro *" outlined dense placeholder="vibration_mm_s" />
                    <q-select v-model="trig.condition_operator" :options="conditionOperatorOptions" class="col-3" label="Operador *" outlined dense />
                    <q-input v-model="trig.condition_threshold" class="col" label="Umbral *" type="number" step="0.01" outlined dense />
                  </div>
                </template>

                <div class="row q-col-gutter-sm">
                  <q-input v-model.number="trig.tolerance_before" class="col" label="Tolerancia antes (días)" type="number" outlined dense />
                  <q-input v-model.number="trig.tolerance_after" class="col" label="Tolerancia después (días)" type="number" outlined dense />
                </div>
              </q-card-section>
            </q-card>
          </q-expansion-item>
        </q-list>
      </q-card-section>

      <q-separator v-if="isEdit" />

      <!-- Bloque 2.A.7 — procedimientos asociados (sólo en modo edit). -->
      <q-card-section v-if="isEdit && planId" data-testid="plan-procedures-section">
        <div class="row items-center q-mb-md">
          <div class="text-subtitle1 text-weight-bold">
            {{ t('plan.procedures.title') }} ({{ proceduresAttached.length }})
          </div>
          <q-space />
          <q-btn
            color="primary" icon="add" no-caps dense
            :label="t('plan.procedures.add')"
            data-testid="plan-procedures-add-button"
            @click="openAddProcedureDialog"
          />
        </div>

        <q-banner
          v-if="!proceduresAttached.length"
          dense rounded
          class="bg-grey-2 text-grey-8"
          data-testid="plan-procedures-empty"
        >
          <template #avatar><q-icon name="info" color="grey-7" /></template>
          {{ t('plan.procedures.empty') }}
        </q-banner>

        <q-table
          v-else
          :rows="proceduresAttached"
          :columns="procedureColumns"
          row-key="id"
          flat bordered dense
          hide-pagination
          :pagination="{ rowsPerPage: 0 }"
          data-testid="plan-procedures-table"
        >
          <template #body-cell-actions="slotProps">
            <q-td :props="slotProps" auto-width>
              <q-btn
                flat dense round icon="delete" color="negative"
                :title="t('plan.procedures.detach')"
                :data-testid="`plan-procedures-detach-${slotProps.row.procedure.id}`"
                @click="confirmDetach(slotProps.row)"
              />
            </q-td>
          </template>
        </q-table>
      </q-card-section>

      <q-separator />
      <q-card-actions align="right">
        <q-btn flat label="Cancelar" no-caps @click="cancel" />
        <q-btn color="primary" label="Guardar" no-caps :loading="saving" @click="save" />
      </q-card-actions>
    </q-card>

    <!-- Bloque 2.A.7 — add procedure dialog -->
    <AddProcedureToPlanDialog
      v-if="isEdit && planId"
      v-model="addProcedureDialogOpen"
      :plan-id="planId"
      :exclude-procedure-ids="excludeProcedureIds"
      @added="onProcedureAdded"
    />

    <q-inner-loading :showing="loading" />
  </div>
</template>
