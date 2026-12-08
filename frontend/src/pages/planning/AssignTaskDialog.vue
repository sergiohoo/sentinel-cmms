<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'

import type { PlanningTask } from '@/api/planning'
import { usePlanningStore } from '@/stores/planning'

const props = defineProps<{
  modelValue: boolean
  task: PlanningTask | null
  candidateUsers: { id: string; label: string }[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  done: [task: PlanningTask]
}>()

const $q = useQuasar()
const store = usePlanningStore()

const selectedUser = ref<string | null>(null)
const reason = ref<string>('')

watch(() => props.modelValue, (v) => {
  if (v) {
    selectedUser.value = props.task?.assigned_to_id ?? null
    reason.value = ''
  }
})

const userOptions = computed(() =>
  props.candidateUsers.map(u => ({ label: u.label, value: u.id })),
)

const isReassignment = computed(() => !!props.task?.assigned_to_id)
const dialogTitle = computed(() =>
  isReassignment.value ? 'Reasignar OT' : 'Asignar OT')
const submitLabel = computed(() =>
  isReassignment.value ? 'Reasignar' : 'Asignar')
const successMsg = computed(() =>
  isReassignment.value ? 'OT reasignada' : 'OT asignada')

async function submit() {
  if (!props.task || !selectedUser.value) return
  try {
    await store.scheduleWO(
      props.task.id,
      { assigned_to: selectedUser.value, reason: reason.value },
      props.task.updated_at,
    )
    $q.notify({ type: 'positive', message: successMsg.value })
    emit('done', props.task)
    emit('update:modelValue', false)
  } catch (err: any) {
    const msg = err?.response?.data?.detail
      ?? 'No se pudo aplicar (¿la OT cambió desde otra sesión?)'
    $q.notify({ type: 'negative', message: msg })
  }
}
</script>

<template>
  <q-dialog
    :model-value="modelValue"
    @update:model-value="(v) => emit('update:modelValue', v)"
  >
    <q-card style="min-width: 360px;">
      <q-card-section class="row items-center q-mb-none">
        <div class="text-h6">{{ dialogTitle }}</div>
        <q-space />
        <q-btn flat round icon="close" v-close-popup />
      </q-card-section>
      <q-card-section v-if="task" class="q-pt-none">
        <div class="text-body2 text-weight-medium">{{ task.number }}</div>
        <div class="text-caption text-grey-8">{{ task.title }}</div>
      </q-card-section>
      <q-card-section class="q-gutter-y-sm">
        <q-select
          outlined
          v-model="selectedUser"
          :options="userOptions"
          map-options emit-value
          label="Asignar a"
          dense
        />
        <q-input outlined dense v-model="reason" label="Motivo (opcional)" />
      </q-card-section>
      <q-card-actions align="right">
        <q-btn flat label="Cancelar" v-close-popup />
        <q-btn unelevated color="primary" :label="submitLabel" :disable="!selectedUser"
               :loading="store.saving" @click="submit" />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>
