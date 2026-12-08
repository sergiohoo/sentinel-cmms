/**
 * useChecklist composable
 *
 * Encapsulates all checklist execution logic:
 * - Step grouping by group_name
 * - Dependency tracking (disabled steps until dependency is completed)
 * - Response management (local state + save)
 * - Step timing (started_at / duration_minutes)
 * - WO generation condition checking
 *
 * Designed for reuse in both online (ChecklistExecutor) and offline modes.
 */
import { computed, reactive, ref } from 'vue'

import type { ChecklistResponse, ChecklistTemplate } from '@/types/domain'

type ChecklistSavePayload = {
  template_id: string
  value_check?: boolean | null
  value_numeric?: number | null
  value_text?: string | null
  value_photo?: File | Blob | string | null
  notes?: string | null
  started_at?: string | null
  duration_minutes?: number | null
}

type ChecklistResponseState = ChecklistSavePayload & {
  generated_work_order?: string | null
  generated_wo_number?: string | null
  completed: boolean
  is_within_spec?: boolean | null
}

export function useChecklist(
  steps: ChecklistTemplate[] = [],
  existingResponses: ChecklistResponse[] = [],
  onSave: ((data: ChecklistSavePayload) => void) | null = null,
) {
  const currentStepIndex = ref(0)
  const stepTimers = reactive<Record<string, { startedAt: Date }>>({})
  const localResponses = reactive<Record<string, ChecklistResponseState>>({})

  for (const resp of existingResponses) {
    const templateId = resp.template?.id || resp.template_id
    if (templateId) {
      localResponses[templateId] = {
        template_id: templateId,
        value_check: resp.value_check,
        value_numeric: resp.value_numeric != null ? parseFloat(String(resp.value_numeric)) : null,
        value_text: resp.value_text,
        value_photo: resp.value_photo ?? null,
        notes: resp.notes,
        started_at: resp.started_at,
        duration_minutes: resp.duration_minutes,
        generated_work_order: (resp as ChecklistResponseState).generated_work_order,
        generated_wo_number: resp.generated_wo_number,
        completed: true,
      }
    }
  }

  const groupedSteps = computed(() => {
    const groups: Array<{ name: string | null; steps: ChecklistTemplate[] }> = []
    let currentGroup: { name: string | null; steps: ChecklistTemplate[] } | null = null

    for (const step of steps) {
      const groupName = step.group_name || null
      if (groupName !== currentGroup?.name) {
        currentGroup = { name: groupName, steps: [] }
        groups.push(currentGroup)
      }
      currentGroup.steps.push(step)
    }
    return groups
  })

  function isStepEnabled(step: ChecklistTemplate) {
    if (!step.depends_on) return true
    const depResp = localResponses[String(step.depends_on)]
    return depResp?.completed === true
  }

  function getResponse(stepId: string): ChecklistResponseState {
    if (!localResponses[stepId]) {
      localResponses[stepId] = {
        template_id: stepId,
        value_check: null,
        value_numeric: null,
        value_text: null,
        value_photo: null,
        notes: '',
        started_at: null,
        duration_minutes: null,
        generated_work_order: null,
        generated_wo_number: null,
        completed: false,
      }
    }
    return localResponses[stepId]
  }

  function setPhotoResponse(stepId: string, photo: File | string | null) {
    const resp = getResponse(stepId)
    resp.value_photo = photo
    if (photo) {
      resp.value_text = typeof photo === 'string' ? 'photo_captured' : photo.name || 'photo_captured'
    }
  }

  const currentStep = computed(() => steps[currentStepIndex.value] || null)

  const completedCount = computed(() =>
    steps.filter(step => localResponses[step.id]?.completed).length,
  )

  const allRequiredComplete = computed(() =>
    steps
      .filter(step => step.is_required)
      .every(step => localResponses[step.id]?.completed),
  )

  function isWithinSpec(step: ChecklistTemplate, value: number | string | null | undefined) {
    if (value == null || value === '') return null
    const num = parseFloat(String(value))
    if (Number.isNaN(num)) return null
    if (step.min_value != null && num < parseFloat(String(step.min_value))) return false
    if (step.max_value != null && num > parseFloat(String(step.max_value))) return false
    return true
  }

  function startStepTimer(stepId: string) {
    if (!stepTimers[stepId]) {
      stepTimers[stepId] = { startedAt: new Date() }
      const resp = getResponse(stepId)
      resp.started_at = new Date().toISOString()
    }
  }

  function stopStepTimer(stepId: string) {
    const timer = stepTimers[stepId]
    if (timer?.startedAt) {
      const elapsed = Math.round((Date.now() - timer.startedAt.getTime()) / 60000)
      const resp = getResponse(stepId)
      resp.duration_minutes = elapsed
    }
  }

  function shouldGenerateWO(step: ChecklistTemplate, response: ChecklistResponseState) {
    if (!step.can_generate_work_order) return false
    const condition = step.wo_generation_condition
    if (condition === 'ALWAYS') return true
    if (condition === 'MANUAL') return true
    if (condition === 'OUT_OF_SPEC' && (step.step_type === 'MEASUREMENT' || step.step_type === 'TORQUE')) {
      return isWithinSpec(step, response.value_numeric) === false
    }
    if (condition === 'FAILED_CHECK') {
      return response.value_check === false
    }
    return false
  }

  function buildSaveData(step: ChecklistTemplate, response: ChecklistResponseState): ChecklistSavePayload {
    return {
      template_id: step.id,
      value_check: response.value_check,
      value_numeric: response.value_numeric != null ? parseFloat(String(response.value_numeric)) : null,
      value_text: response.value_text,
      value_photo: response.value_photo ?? null,
      notes: response.notes || null,
      started_at: response.started_at,
      duration_minutes: response.duration_minutes,
    }
  }

  function completeStep(step: ChecklistTemplate) {
    const resp = getResponse(step.id)
    resp.completed = true
    stopStepTimer(step.id)

    if ((step.step_type === 'MEASUREMENT' || step.step_type === 'TORQUE') && resp.value_numeric != null) {
      resp.is_within_spec = isWithinSpec(step, resp.value_numeric)
    }

    const saveData = buildSaveData(step, resp)
    if (onSave) onSave(saveData)

    const nextIdx = steps.findIndex(
      (item, index) => index > currentStepIndex.value && !localResponses[item.id]?.completed && isStepEnabled(item),
    )
    if (nextIdx >= 0) {
      currentStepIndex.value = nextIdx
    }

    return {
      shouldShowWODialog: shouldGenerateWO(step, resp),
      woTemplateTitle: step.wo_template_title,
      woTemplatePriority: step.wo_template_priority,
      woTemplateType: step.wo_template_type,
    }
  }

  function buildAllResponses() {
    return steps
      .filter(step => localResponses[step.id]?.completed)
      .map(step => buildSaveData(step, localResponses[step.id]))
  }

  function goToStep(index: number) {
    currentStepIndex.value = index
    const step = steps[index]
    if (step && !localResponses[step.id]?.completed) {
      startStepTimer(step.id)
    }
  }

  return {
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
    completeStep,
    goToStep,
    startStepTimer,
    buildAllResponses,
    shouldGenerateWO,
  }
}
