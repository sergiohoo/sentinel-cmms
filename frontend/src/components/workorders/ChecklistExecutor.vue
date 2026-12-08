<script setup lang="ts">
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useChecklist } from '@/composables/useChecklist'
import type { ChecklistResponse, ChecklistTemplate } from '@/types/domain'

type GenerateWorkOrderPayload = {
  template_id: string
  title?: string | null
  priority?: string | null
  type?: string | null
}

const props = withDefaults(defineProps<{
  steps: ChecklistTemplate[]
  responses?: ChecklistResponse[]
  readonly?: boolean
}>(), {
  responses: () => [],
  readonly: false,
})

const emit = defineEmits<{
  (e: 'submit', payload: ChecklistResponse[]): void
  (e: 'step-complete', payload: ChecklistResponse): void
  (e: 'generate-wo', payload: GenerateWorkOrderPayload): void
}>()

const { t, te } = useI18n()
const $q = useQuasar()
const photoInputs = ref<Record<string, HTMLInputElement | null>>({})

const {
  currentStepIndex,
  currentStep,
  localResponses,
  groupedSteps,
  completedCount,
  allRequiredComplete,
  getResponse,
  setPhotoResponse,
  isStepEnabled,
  isWithinSpec,
  completeStep: doCompleteStep,
  goToStep,
  buildAllResponses,
} = useChecklist(props.steps, props.responses, (data) => emit('step-complete', data))

function setPhotoInputRef(stepId: string, element: HTMLInputElement | null) {
  if (element) {
    photoInputs.value[stepId] = element
  }
}

function triggerPhoto(stepId: string) {
  photoInputs.value[stepId]?.click()
}

async function compressPhoto(file: File, maxDim = 1600, quality = 0.75): Promise<Blob> {
  try {
    const bitmap = await createImageBitmap(file)
    let { width, height } = bitmap
    if (width > maxDim || height > maxDim) {
      const ratio = Math.min(maxDim / width, maxDim / height)
      width = Math.round(width * ratio)
      height = Math.round(height * ratio)
    }
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) return file
    ctx.drawImage(bitmap, 0, 0, width, height)
    const blob: Blob | null = await new Promise(resolve => {
      canvas.toBlob(b => resolve(b), 'image/jpeg', quality)
    })
    return blob || file
  } catch {
    return file
  }
}

async function handlePhotoSelected(stepId: string, event: Event) {
  const file = (event.target as HTMLInputElement | null)?.files?.[0]
  if (!file) return
  const compressed = await compressPhoto(file)
  // Wrap as File so downstream consumers that rely on a name keep working.
  const finalFile = compressed instanceof File
    ? compressed
    : new File([compressed], file.name.replace(/\.(png|heic|webp)$/i, '.jpg') || 'photo.jpg', {
        type: 'image/jpeg',
        lastModified: Date.now(),
      })
  setPhotoResponse(stepId, finalFile)
}

function getPhotoLabel(stepId: string) {
  const photo = getResponse(stepId).value_photo
  if (!photo) return ''
  if (typeof photo === 'string') return t('checklist.photoCaptured')
  if (typeof File !== 'undefined' && photo instanceof File) {
    return photo.name || t('checklist.photoCaptured')
  }
  return t('checklist.photoCaptured')
}

function stepTypeLabel(step: ChecklistTemplate) {
  const key = `checklist.stepTypes.${step.step_type}`
  return te(key) ? t(key) : step.step_type
}

function measurementProgress(step: ChecklistTemplate, value: number | string | null | undefined) {
  const numericValue = value != null ? parseFloat(String(value)) : Number.NaN
  const minValue = step.min_value != null ? parseFloat(String(step.min_value)) : Number.NaN
  const maxValue = step.max_value != null ? parseFloat(String(step.max_value)) : Number.NaN

  if ([numericValue, minValue, maxValue].some(Number.isNaN) || maxValue <= minValue) {
    return 0
  }

  return Math.min(1, Math.max(0, (numericValue - minValue) / (maxValue - minValue)))
}

function handleCompleteStep(step: ChecklistTemplate) {
  if (props.readonly) return

  const result = doCompleteStep(step)

  if (result.shouldShowWODialog) {
    $q.dialog({
      title: t('checklist.woDetected'),
      message: t('checklist.woDetectedMessage', { title: result.woTemplateTitle || step.description }),
      cancel: { label: t('common.cancel'), flat: true },
      ok: { label: t('checklist.generateWO'), color: 'warning' },
      persistent: true,
    }).onOk(() => {
      emit('generate-wo', {
        template_id: step.id,
        title: result.woTemplateTitle,
        priority: result.woTemplatePriority,
        type: result.woTemplateType,
      })
    })
  }
}

function submitAll() {
  if (props.readonly) return
  emit('submit', buildAllResponses())
}
</script>

<template>
  <div class="checklist-executor">
    <!-- Progress bar -->
    <div class="row items-center q-mb-md q-px-sm">
      <q-linear-progress
        :value="completedCount / steps.length"
        color="positive" track-color="grey-3" size="8px" rounded class="col"
      />
      <span class="text-caption text-grey-7 q-ml-md" style="white-space: nowrap;">
        {{ completedCount }}/{{ steps.length }} {{ t('checklist.steps') }}
      </span>
    </div>

    <!-- Grouped step navigation -->
    <div v-for="group in groupedSteps" :key="group.name || '_default'" class="q-mb-sm q-px-sm">
      <div v-if="group.name" class="text-caption text-weight-bold text-uppercase text-grey-7 q-mb-xs q-mt-sm">
        {{ group.name }}
      </div>
      <div class="row q-gutter-xs" style="flex-wrap: wrap;">
        <q-btn
          v-for="step in group.steps"
          :key="step.id"
          :color="localResponses[step.id]?.completed ? 'positive' : steps.indexOf(step) === currentStepIndex ? 'primary' : isStepEnabled(step) ? 'grey-4' : 'grey-2'"
          :text-color="localResponses[step.id]?.completed || steps.indexOf(step) === currentStepIndex ? 'white' : 'grey-7'"
          :label="String(step.order)"
          :disable="props.readonly || (!isStepEnabled(step) && !localResponses[step.id]?.completed)"
          dense round size="sm"
          style="min-width: 36px; min-height: 36px;"
          @click="goToStep(steps.indexOf(step))"
        >
          <q-tooltip v-if="!isStepEnabled(step) && !localResponses[step.id]?.completed">
            {{ t('checklist.dependencyPending') }}
          </q-tooltip>
        </q-btn>
      </div>
    </div>

    <!-- Current step -->
    <q-card v-if="currentStep" class="q-mb-md q-mt-md">
      <!-- Dependency lock banner -->
      <q-banner v-if="!isStepEnabled(currentStep)" class="bg-grey-2 text-grey-7" rounded>
        <template #avatar><q-icon name="lock" /></template>
        {{ t('checklist.dependencyPending') }}
      </q-banner>

      <q-card-section :class="{ 'disabled-step': !isStepEnabled(currentStep) }">
        <!-- Safety note -->
        <q-banner v-if="currentStep.safety_note" class="bg-red-1 text-negative q-mb-md" rounded>
          <template #avatar><q-icon name="warning" color="negative" /></template>
          {{ currentStep.safety_note }}
        </q-banner>

        <!-- Group header if this step starts a group -->
        <div v-if="currentStep.group_name" class="text-overline text-primary text-weight-bold q-mb-xs">
          {{ currentStep.group_name }}
        </div>

        <div class="text-overline text-grey-6 q-mb-xs">
          {{ t('checklist.step') }} {{ currentStep.order }} {{ t('common.of') }} {{ steps.length }}
          <q-badge v-if="currentStep.is_required" color="negative" :label="t('checklist.required')" class="q-ml-sm" />
          <q-badge color="blue-grey" :label="stepTypeLabel(currentStep)" class="q-ml-xs" />
          <q-badge v-if="currentStep.estimated_duration_minutes" color="grey" class="q-ml-xs">
            ~{{ currentStep.estimated_duration_minutes }} min
          </q-badge>
          <q-badge v-if="currentStep.can_generate_work_order" color="warning" icon="build" class="q-ml-xs">
            {{ t('checklist.canGenerateWO') }}
          </q-badge>
        </div>

        <div class="text-subtitle1 text-weight-medium q-mb-lg">
          {{ currentStep.description }}
        </div>

        <!-- CHECK type -->
        <div v-if="currentStep.step_type === 'CHECK'" class="row justify-center q-gutter-lg q-mb-md">
          <q-btn
            :color="getResponse(currentStep.id).value_check === true ? 'positive' : 'grey-3'"
            :text-color="getResponse(currentStep.id).value_check === true ? 'white' : 'grey-7'"
            icon="check" :label="t('checklist.ok')" size="xl"
            style="min-width: 120px; min-height: 80px;"
            :disable="props.readonly || !isStepEnabled(currentStep)"
            @click="getResponse(currentStep.id).value_check = true"
          />
          <q-btn
            :color="getResponse(currentStep.id).value_check === false ? 'negative' : 'grey-3'"
            :text-color="getResponse(currentStep.id).value_check === false ? 'white' : 'grey-7'"
            icon="close" :label="t('checklist.notOk')" size="xl"
            style="min-width: 120px; min-height: 80px;"
            :disable="props.readonly || !isStepEnabled(currentStep)"
            @click="getResponse(currentStep.id).value_check = false"
          />
        </div>

        <!-- MEASUREMENT / TORQUE type -->
        <div v-else-if="currentStep.step_type === 'MEASUREMENT' || currentStep.step_type === 'TORQUE'" class="q-mb-md">
          <div v-if="currentStep.min_value != null" class="text-caption text-grey-6 q-mb-sm">
            {{ t('checklist.acceptableRange') }}: {{ currentStep.min_value }} — {{ currentStep.max_value }} {{ currentStep.unit }}
          </div>
          <q-input
            v-model.number="getResponse(currentStep.id).value_numeric"
            type="number"
            :label="`${t('checklist.value')} (${currentStep.unit || ''})`"
            outlined :disable="props.readonly || !isStepEnabled(currentStep)"
            input-style="font-size: 24px; text-align: center; min-height: 48px;"
          >
            <template #after>
              <q-icon
                v-if="getResponse(currentStep.id).value_numeric != null"
                :name="isWithinSpec(currentStep, getResponse(currentStep.id).value_numeric) ? 'check_circle' : 'error'"
                :color="isWithinSpec(currentStep, getResponse(currentStep.id).value_numeric) ? 'positive' : 'negative'"
                size="32px"
              />
            </template>
          </q-input>
          <div v-if="currentStep.min_value != null && getResponse(currentStep.id).value_numeric != null" class="q-mt-sm">
            <q-linear-progress
              :value="measurementProgress(currentStep, getResponse(currentStep.id).value_numeric)"
              :color="isWithinSpec(currentStep, getResponse(currentStep.id).value_numeric) ? 'positive' : 'negative'"
              size="12px" rounded
            />
          </div>
        </div>

        <!-- TEXT type -->
        <div v-else-if="currentStep.step_type === 'TEXT'" class="q-mb-md">
          <q-input
            v-model="getResponse(currentStep.id).value_text"
            type="textarea" :label="t('checklist.observations')" outlined rows="3"
            :disable="props.readonly || !isStepEnabled(currentStep)" style="min-height: 48px;"
          />
        </div>

        <!-- SELECTION type -->
        <div v-else-if="currentStep.step_type === 'SELECTION'" class="q-mb-md">
          <div class="row q-gutter-sm justify-center">
            <q-btn
              v-for="opt in (currentStep.options || [])" :key="opt"
              :color="getResponse(currentStep.id).value_text === opt ? 'primary' : 'grey-3'"
              :text-color="getResponse(currentStep.id).value_text === opt ? 'white' : 'grey-8'"
              :label="opt" size="lg" :disable="props.readonly || !isStepEnabled(currentStep)"
              style="min-height: 56px; min-width: 100px;"
              @click="getResponse(currentStep.id).value_text = opt"
            />
          </div>
        </div>

        <!-- PHOTO type -->
        <div v-else-if="currentStep.step_type === 'PHOTO'" class="q-mb-md text-center">
          <input
            :ref="el => setPhotoInputRef(currentStep.id, el as HTMLInputElement | null)"
            type="file"
            accept="image/*"
            capture="environment"
            style="display: none"
            @change="handlePhotoSelected(currentStep.id, $event)"
          >
          <q-btn
            color="primary" icon="photo_camera" :label="t('checklist.takePhoto')"
            size="xl" :disable="props.readonly || !isStepEnabled(currentStep)"
            style="min-height: 80px; min-width: 200px;"
            @click="triggerPhoto(currentStep.id)"
          />
          <div v-if="getResponse(currentStep.id).value_photo || getResponse(currentStep.id).value_text" class="text-positive q-mt-sm">
            <q-icon name="check_circle" /> {{ getPhotoLabel(currentStep.id) || t('checklist.photoCaptured') }}
          </div>
        </div>

        <!-- Notes -->
        <q-input
          v-model="getResponse(currentStep.id).notes"
          :label="t('checklist.optionalNotes')" outlined dense
          :disable="props.readonly || !isStepEnabled(currentStep)"
          class="q-mt-md" style="min-height: 48px;"
        />

        <!-- Generated WO indicator -->
        <q-banner v-if="getResponse(currentStep.id).generated_wo_number" class="bg-amber-1 q-mt-md" rounded>
          <template #avatar><q-icon name="build" color="warning" /></template>
          {{ t('checklist.woGenerated') }}: {{ getResponse(currentStep.id).generated_wo_number }}
        </q-banner>
      </q-card-section>

      <!-- Step action buttons -->
      <q-card-actions class="q-pa-md">
        <q-btn
          v-if="currentStepIndex > 0"
          flat icon="arrow_back" :label="t('common.back')"
          @click="goToStep(currentStepIndex - 1)"
          style="min-height: 48px;"
        />
        <q-space />
        <q-btn
          v-if="!getResponse(currentStep.id).completed && isStepEnabled(currentStep)"
          color="primary" icon="check" :label="t('checklist.confirmStep')"
          @click="handleCompleteStep(currentStep)" size="lg"
          style="min-height: 56px;"
        />
        <q-btn
          v-else-if="getResponse(currentStep.id).completed"
          color="positive" icon="check_circle" :label="t('checklist.completed')" disable
          style="min-height: 56px;"
        />
        <q-btn
          v-else
          color="grey" icon="lock" :label="t('checklist.locked')" disable
          style="min-height: 56px;"
        />
      </q-card-actions>
    </q-card>

    <!-- Submit all -->
    <div class="row justify-center q-mt-lg">
      <q-btn
        color="positive" icon="send" :label="t('checklist.submitAll')"
        size="lg" :disable="props.readonly || !allRequiredComplete" @click="submitAll"
        style="min-height: 56px; min-width: 280px;"
      />
    </div>
  </div>
</template>

<style scoped>
.disabled-step {
  opacity: 0.5;
  pointer-events: none;
}
</style>
