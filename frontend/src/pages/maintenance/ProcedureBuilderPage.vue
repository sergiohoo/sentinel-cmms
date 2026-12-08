<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'
import proceduresApi, { type UsedInPlan } from '@/api/procedures'
import AttachToPlanDialog from '@/components/maintenance/AttachToPlanDialog.vue'

interface ChecklistStep {
  id?: string
  order: number
  description: string
  step_type: 'CHECK' | 'MEASUREMENT' | 'PHOTO' | 'TEXT' | 'SELECTION' | 'TORQUE'
  min_value?: string | number | null
  max_value?: string | number | null
  unit?: string | null
  is_required: boolean
  safety_note?: string | null
  can_generate_work_order: boolean
  wo_generation_condition?: string | null
  wo_template_title?: string | null
  wo_template_priority?: string | null
  wo_template_type?: string | null
  estimated_duration_minutes?: number | null
  group_name?: string | null
}

interface Procedure {
  id?: string
  name: string
  estimated_duration_minutes: number
  required_personnel_count: number
  required_tools?: string | null
  safety_permits: string[]
  required_ppe: string[]
  checklist_items: ChecklistStep[]
}

interface ProcedureListItem {
  id: string
  name: string
  step_count?: number
  estimated_duration_minutes?: number
}

const $q = useQuasar()
const router = useRouter()
const { t } = useI18n()

const procedures = ref<ProcedureListItem[]>([])
const selectedId = ref<string | null>(null)
const loading = ref(false)
const saving = ref(false)
const search = ref('')

// Bloque 2.A.5 — usage indicator (M2M Plan↔Procedure exposed by the
// detail serializer). Updated on every loadProcedure().
const usedInPlans = ref<UsedInPlan[]>([])
const usedInPlansCount = ref(0)

// Bloque 2.A.5 — duplicate dialog state.
const duplicateDialogOpen = ref(false)
const duplicateName = ref('')
const duplicateSubmitting = ref(false)
const duplicateNameValid = computed(() => duplicateName.value.trim().length >= 3)

// Bloque 2.A.7 — attach-to-plan dialog state.
const attachDialogOpen = ref(false)
const excludePlanIds = computed(() => usedInPlans.value.map(p => p.id))

const emptyProcedure = (): Procedure => ({
  name: '',
  estimated_duration_minutes: 60,
  required_personnel_count: 1,
  required_tools: '',
  safety_permits: [],
  required_ppe: [],
  checklist_items: [],
})

const form = ref<Procedure>(emptyProcedure())

const stepTypeOptions = [
  { label: 'Verificación (sí/no)', value: 'CHECK' },
  { label: 'Medición', value: 'MEASUREMENT' },
  { label: 'Foto', value: 'PHOTO' },
  { label: 'Texto libre', value: 'TEXT' },
  { label: 'Selección', value: 'SELECTION' },
  { label: 'Torque', value: 'TORQUE' },
]

const woConditionOptions = [
  { label: 'Fuera de rango', value: 'OUT_OF_SPEC' },
  { label: 'Verificación fallida', value: 'FAILED_CHECK' },
  { label: 'Siempre', value: 'ALWAYS' },
  { label: 'Manual', value: 'MANUAL' },
]

const priorityOptions = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

const filteredProcedures = computed(() => {
  if (!search.value) return procedures.value
  const needle = search.value.toLowerCase()
  return procedures.value.filter(p => p.name.toLowerCase().includes(needle))
})

async function loadProcedures() {
  const { data } = await apiClient.get<{ results?: ProcedureListItem[] } | ProcedureListItem[]>('/maintenance-procedures/')
  const d = data as any
  procedures.value = Array.isArray(d) ? d : (d.results || [])
}

async function loadProcedure(id: string) {
  loading.value = true
  try {
    const { data } = await apiClient.get<any>(`/maintenance-procedures/${id}/`)
    form.value = {
      id: data.id,
      name: data.name ?? '',
      estimated_duration_minutes: data.estimated_duration_minutes ?? 60,
      required_personnel_count: data.required_personnel_count ?? 1,
      required_tools: data.required_tools ?? '',
      safety_permits: Array.isArray(data.safety_permits) ? data.safety_permits : [],
      required_ppe: Array.isArray(data.required_ppe) ? data.required_ppe : [],
      checklist_items: (data.checklist_items || []).map((i: any) => ({
        id: i.id,
        order: i.order,
        description: i.description ?? '',
        step_type: i.step_type,
        min_value: i.min_value,
        max_value: i.max_value,
        unit: i.unit,
        is_required: i.is_required ?? true,
        safety_note: i.safety_note,
        can_generate_work_order: i.can_generate_work_order ?? false,
        wo_generation_condition: i.wo_generation_condition,
        wo_template_title: i.wo_template_title,
        wo_template_priority: i.wo_template_priority,
        wo_template_type: i.wo_template_type,
        estimated_duration_minutes: i.estimated_duration_minutes,
        group_name: i.group_name,
      })),
    }
    usedInPlans.value = Array.isArray(data.used_in_plans) ? data.used_in_plans : []
    usedInPlansCount.value = data.used_in_plans_count ?? 0
    selectedId.value = id
  } finally {
    loading.value = false
  }
}

function newProcedure() {
  form.value = emptyProcedure()
  selectedId.value = null
  usedInPlans.value = []
  usedInPlansCount.value = 0
}

function openDuplicateDialog() {
  duplicateName.value = ''
  duplicateDialogOpen.value = true
}

async function confirmDuplicate() {
  if (!selectedId.value || !duplicateNameValid.value) return
  duplicateSubmitting.value = true
  try {
    const { data } = await proceduresApi.duplicate(
      selectedId.value,
      duplicateName.value.trim(),
    )
    $q.notify({ type: 'positive', message: t('procedure.duplicate.success') })
    duplicateDialogOpen.value = false
    await loadProcedures()
    await loadProcedure(data.id)
  } catch (err: any) {
    const status = err?.response?.status
    const detail = err?.response?.data
    let msg = t('procedure.duplicate.errorGeneric')
    if (status === 400 && detail?.name) {
      const backendMsg = Array.isArray(detail.name) ? detail.name[0] : detail.name
      msg = backendMsg || t('procedure.duplicate.errorDuplicateName')
    }
    $q.notify({ type: 'negative', message: msg })
  } finally {
    duplicateSubmitting.value = false
  }
}

function openPlanFromUsage(planId: string) {
  // The plan detail/edit page lives at /maintenance/plans/:id/edit
  // (see router; there is no read-only detail route).
  router.push(`/maintenance/plans/${planId}/edit`)
}

function openAttachDialog() {
  if (!selectedId.value) return
  attachDialogOpen.value = true
}

async function onAttached() {
  // Re-fetch the procedure to refresh used_in_plans + count.
  if (selectedId.value) await loadProcedure(selectedId.value)
}

function addStep() {
  form.value.checklist_items.push({
    order: form.value.checklist_items.length + 1,
    description: '',
    step_type: 'CHECK',
    is_required: true,
    can_generate_work_order: false,
  })
}

function removeStep(index: number) {
  form.value.checklist_items.splice(index, 1)
  form.value.checklist_items.forEach((s, i) => { s.order = i + 1 })
}

function moveUp(index: number) {
  if (index === 0) return
  const items = form.value.checklist_items
  ;[items[index - 1], items[index]] = [items[index], items[index - 1]]
  items.forEach((s, i) => { s.order = i + 1 })
}

function moveDown(index: number) {
  const items = form.value.checklist_items
  if (index >= items.length - 1) return
  ;[items[index], items[index + 1]] = [items[index + 1], items[index]]
  items.forEach((s, i) => { s.order = i + 1 })
}

async function save() {
  if (!form.value.name.trim()) { $q.notify({ type: 'negative', message: 'Ingresa un nombre.' }); return }
  saving.value = true
  try {
    // Bloque 2.A.6.bb — el procedure se crea/edita standalone (sin
    // plan en el body, el backend rechaza 'plan' con 400). La
    // asociación a planes vive en el endpoint dedicado de 2.A.7.
    const payload = form.value
    if (selectedId.value) {
      await apiClient.put(`/maintenance-procedures/${selectedId.value}/`, payload)
      $q.notify({ type: 'positive', message: 'Procedimiento actualizado' })
    } else {
      const { data } = await apiClient.post<any>('/maintenance-procedures/', payload)
      selectedId.value = data.id
      form.value.id = data.id
      $q.notify({ type: 'positive', message: 'Procedimiento creado' })
    }
    await loadProcedures()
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

async function removeProcedure() {
  if (!selectedId.value) return
  $q.dialog({
    title: 'Eliminar procedimiento',
    message: `¿Eliminar "${form.value.name}"? No se puede deshacer.`,
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await apiClient.delete(`/maintenance-procedures/${selectedId.value}/`)
      $q.notify({ type: 'positive', message: 'Procedimiento eliminado' })
      newProcedure()
      await loadProcedures()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

onMounted(async () => {
  await loadProcedures()
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.back()" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="checklist" class="q-mr-sm" />
        Constructor de procedimientos
      </div>
    </div>

    <div class="row q-col-gutter-md">
      <!-- Left: procedure list -->
      <div class="col-12 col-md-4">
        <q-card>
          <q-card-section class="row items-center q-gutter-sm">
            <div class="text-subtitle1 text-weight-bold">Procedimientos</div>
            <q-space />
            <q-btn color="primary" icon="add" dense no-caps label="Nuevo" @click="newProcedure" />
          </q-card-section>
          <q-separator />
          <q-card-section>
            <q-input v-model="search" dense outlined placeholder="Buscar..." clearable>
              <template #prepend><q-icon name="search" /></template>
            </q-input>
          </q-card-section>
          <q-list separator>
            <q-item
              v-for="p in filteredProcedures"
              :key="p.id"
              clickable
              :active="selectedId === p.id"
              active-class="bg-blue-1 text-primary"
              @click="loadProcedure(p.id)"
            >
              <q-item-section>
                <q-item-label>{{ p.name }}</q-item-label>
                <q-item-label caption>
                  {{ p.step_count || 0 }} pasos · {{ p.estimated_duration_minutes || 0 }} min
                </q-item-label>
              </q-item-section>
            </q-item>
            <q-item v-if="!filteredProcedures.length">
              <q-item-section class="text-grey-6 text-center">Sin procedimientos</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </div>

      <!-- Right: editor -->
      <div class="col-12 col-md-8">
        <q-card>
          <q-card-section class="row items-center">
            <div class="text-subtitle1 text-weight-bold">
              {{ selectedId ? 'Editar procedimiento' : 'Nuevo procedimiento' }}
            </div>
            <q-space />
            <q-btn
              v-if="selectedId"
              flat dense color="primary" icon="content_copy"
              :label="t('procedure.duplicate.button')"
              no-caps class="q-mr-sm"
              data-testid="procedure-duplicate-button"
              @click="openDuplicateDialog"
            />
            <q-btn
              v-if="selectedId"
              flat dense color="negative" icon="delete" label="Eliminar" no-caps
              @click="removeProcedure"
            />
          </q-card-section>
          <q-separator />
          <!-- Bloque 2.A.5 — usage indicator (M2M Plan↔Procedure)
               Bloque 2.A.6.bb — botón disabled "Asociar a un plan"
               (endpoint dedicado se entrega en 2.A.7). -->
          <q-card-section v-if="selectedId" class="q-gutter-sm" data-testid="procedure-usage">
            <div class="row items-center q-gutter-sm">
              <q-icon name="link" />
              <div class="text-subtitle2 text-weight-medium">
                {{ t('procedure.usage.title') }}
              </div>
              <q-chip
                v-if="usedInPlansCount > 0"
                color="primary" text-color="white" dense
                data-testid="procedure-usage-count"
              >
                {{ t('procedure.usage.usedInPlans', { count: usedInPlansCount }, usedInPlansCount) }}
              </q-chip>
              <q-space />
              <q-btn
                flat dense color="primary" icon="add_link" no-caps
                :label="t('procedure.attach.button')"
                data-testid="procedure-attach-button"
                @click="openAttachDialog"
              />
            </div>
            <q-banner
              v-if="usedInPlansCount === 0"
              dense rounded
              class="bg-grey-2 text-grey-8 q-mt-sm"
              data-testid="procedure-usage-empty"
            >
              <template #avatar><q-icon name="info" color="grey-7" /></template>
              {{ t('procedure.usage.empty') }}
            </q-banner>
            <q-list v-else dense bordered separator class="q-mt-sm rounded-borders" data-testid="procedure-usage-list">
              <q-item
                v-for="p in usedInPlans"
                :key="p.id"
                clickable
                @click="openPlanFromUsage(p.id)"
              >
                <q-item-section avatar>
                  <q-icon name="event_note" color="primary" />
                </q-item-section>
                <q-item-section>
                  <q-item-label class="text-weight-medium">{{ p.name }}</q-item-label>
                  <q-item-label caption>{{ p.code }}</q-item-label>
                </q-item-section>
                <q-item-section side>
                  <q-icon name="open_in_new" />
                </q-item-section>
              </q-item>
            </q-list>
          </q-card-section>

          <q-separator v-if="selectedId" />

          <q-card-section class="q-gutter-sm">
            <q-input v-model="form.name" label="Nombre del procedimiento *" outlined dense />
            <div class="row q-col-gutter-sm">
              <div class="col-6 col-md-4">
                <q-input v-model.number="form.estimated_duration_minutes" label="Duración (min)" type="number" outlined dense />
              </div>
              <div class="col-6 col-md-4">
                <q-input v-model.number="form.required_personnel_count" label="N° personas" type="number" outlined dense />
              </div>
            </div>
            <q-input v-model="form.required_tools" label="Herramientas requeridas" outlined dense type="textarea" autogrow />
            <q-select
              v-model="form.required_ppe"
              :options="['Casco', 'Lentes', 'Guantes', 'Zapatos seguridad', 'Arnés', 'Respirador', 'Protección auditiva']"
              multiple use-chips
              label="EPP requerido"
              outlined dense
            />
            <q-select
              v-model="form.safety_permits"
              :options="['Trabajo en altura', 'Espacio confinado', 'Trabajo en caliente', 'Bloqueo y etiquetado', 'Izaje', 'Trabajo eléctrico']"
              multiple use-chips
              label="Permisos de seguridad"
              outlined dense
            />
          </q-card-section>

          <q-separator />

          <q-card-section>
            <div class="row items-center q-mb-sm">
              <div class="text-subtitle2 text-weight-bold">
                Pasos del checklist ({{ form.checklist_items.length }})
              </div>
              <q-space />
              <q-btn color="primary" icon="add" dense no-caps label="Agregar paso" @click="addStep" />
            </div>

            <div v-if="!form.checklist_items.length" class="text-grey-6 text-center q-pa-md">
              Sin pasos. Haz clic en "Agregar paso" para comenzar.
            </div>

            <q-list separator>
              <q-expansion-item
                v-for="(step, idx) in form.checklist_items"
                :key="idx"
                expand-separator
              >
                <template #header>
                  <q-item-section avatar>
                    <q-avatar color="primary" text-color="white" size="32px">{{ step.order }}</q-avatar>
                  </q-item-section>
                  <q-item-section>
                    <q-item-label class="text-weight-medium">
                      {{ step.description || '(sin descripción)' }}
                    </q-item-label>
                    <q-item-label caption>
                      {{ stepTypeOptions.find(o => o.value === step.step_type)?.label }}
                      <span v-if="step.is_required"> · Obligatorio</span>
                      <span v-if="step.can_generate_work_order"> · Genera OT</span>
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <div class="row q-gutter-xs">
                      <q-btn flat dense round icon="arrow_upward" size="sm" :disable="idx === 0" @click.stop="moveUp(idx)" />
                      <q-btn flat dense round icon="arrow_downward" size="sm" :disable="idx === form.checklist_items.length - 1" @click.stop="moveDown(idx)" />
                      <q-btn flat dense round icon="delete" size="sm" color="negative" @click.stop="removeStep(idx)" />
                    </div>
                  </q-item-section>
                </template>

                <q-card flat>
                  <q-card-section class="q-gutter-sm">
                    <q-input v-model="step.description" label="Descripción *" outlined dense type="textarea" autogrow />
                    <div class="row q-col-gutter-sm">
                      <div class="col-12 col-md-4">
                        <q-select
                          v-model="step.step_type"
                          :options="stepTypeOptions"
                          emit-value map-options
                          label="Tipo de paso"
                          outlined dense
                        />
                      </div>
                      <div v-if="step.step_type === 'MEASUREMENT' || step.step_type === 'TORQUE'" class="col-6 col-md-2">
                        <q-input v-model="step.min_value" label="Mín." type="number" outlined dense />
                      </div>
                      <div v-if="step.step_type === 'MEASUREMENT' || step.step_type === 'TORQUE'" class="col-6 col-md-2">
                        <q-input v-model="step.max_value" label="Máx." type="number" outlined dense />
                      </div>
                      <div v-if="step.step_type === 'MEASUREMENT' || step.step_type === 'TORQUE'" class="col-12 col-md-4">
                        <q-input v-model="step.unit" label="Unidad" outlined dense />
                      </div>
                    </div>
                    <q-input v-model="step.safety_note" label="Nota de seguridad" outlined dense />
                    <div class="row q-col-gutter-sm items-center">
                      <q-toggle v-model="step.is_required" label="Obligatorio" />
                      <q-toggle v-model="step.can_generate_work_order" label="Puede generar OT" />
                    </div>
                    <div v-if="step.can_generate_work_order" class="row q-col-gutter-sm">
                      <div class="col-12 col-md-4">
                        <q-select
                          v-model="step.wo_generation_condition"
                          :options="woConditionOptions"
                          emit-value map-options clearable
                          label="Condición"
                          outlined dense
                        />
                      </div>
                      <div class="col-12 col-md-5">
                        <q-input v-model="step.wo_template_title" label="Título de OT generada" outlined dense />
                      </div>
                      <div class="col-6 col-md-3">
                        <q-select
                          v-model="step.wo_template_priority"
                          :options="priorityOptions"
                          clearable
                          label="Prioridad"
                          outlined dense
                        />
                      </div>
                    </div>
                  </q-card-section>
                </q-card>
              </q-expansion-item>
            </q-list>
          </q-card-section>

          <q-separator />
          <q-card-actions align="right">
            <q-btn flat label="Cancelar" no-caps @click="newProcedure" />
            <q-btn color="primary" label="Guardar" no-caps :loading="saving" @click="save" />
          </q-card-actions>
        </q-card>
      </div>
    </div>

    <q-inner-loading :showing="loading" />

    <!-- Bloque 2.A.5 — duplicate dialog -->
    <q-dialog v-model="duplicateDialogOpen" persistent>
      <q-card style="min-width: 360px" data-testid="procedure-duplicate-dialog">
        <q-card-section class="row items-center q-gutter-sm">
          <q-icon name="content_copy" color="primary" size="md" />
          <div class="text-h6">{{ t('procedure.duplicate.dialogTitle') }}</div>
        </q-card-section>
        <q-card-section>
          <q-input
            v-model="duplicateName"
            :label="t('procedure.duplicate.nameLabel')"
            :hint="t('procedure.duplicate.nameHint')"
            maxlength="200"
            outlined autofocus
            data-testid="procedure-duplicate-name-input"
            @keyup.enter="duplicateNameValid && confirmDuplicate()"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn
            flat no-caps
            :label="t('procedure.duplicate.cancel')"
            :disable="duplicateSubmitting"
            v-close-popup
          />
          <q-btn
            color="primary" no-caps
            :label="t('procedure.duplicate.confirm')"
            :loading="duplicateSubmitting"
            :disable="!duplicateNameValid"
            data-testid="procedure-duplicate-confirm"
            @click="confirmDuplicate"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Bloque 2.A.7 — attach to plan dialog -->
    <AttachToPlanDialog
      v-if="selectedId"
      v-model="attachDialogOpen"
      :procedure-id="selectedId"
      :exclude-plan-ids="excludePlanIds"
      @attached="onAttached"
    />
  </div>
</template>
