<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'

import type { PlanningProposal } from '@/api/planning'
import { usePlanningStore } from '@/stores/planning'

defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const $q = useQuasar()
const store = usePlanningStore()
const decisionNotes = ref<Record<string, string>>({})

const pending = computed(() =>
  store.pendingProposals.filter(p => p.status === 'PENDING'),
)

function sourceLabel(s: PlanningProposal['source']) {
  switch (s) {
    case 'AI_ASSISTANT': return '🤖 Asistente IA'
    case 'AUTOMATION': return '⚙ Automatización (n8n)'
    default: return '👤 Manual'
  }
}

async function approve(p: PlanningProposal) {
  try {
    await store.applyProposal(p.id, decisionNotes.value[p.id] || '')
    $q.notify({ type: 'positive', message: 'Propuesta aprobada' })
  } catch (err: any) {
    const detail = err?.response?.data?.detail
    $q.notify({ type: 'negative', message: detail || 'No se pudo aprobar' })
  }
}

async function reject(p: PlanningProposal) {
  try {
    await store.rejectProposal(p.id, decisionNotes.value[p.id] || '')
    $q.notify({ type: 'info', message: 'Propuesta rechazada' })
  } catch (err: any) {
    const detail = err?.response?.data?.detail
    $q.notify({ type: 'negative', message: detail || 'No se pudo rechazar' })
  }
}
</script>

<template>
  <aside v-show="modelValue" class="planning-side-panel planning-side-panel--right">
    <div class="row items-center q-mb-md">
      <q-icon name="auto_awesome" size="sm" class="q-mr-sm" />
      <div class="text-subtitle1 text-weight-medium">Propuestas pendientes</div>
      <q-space />
      <q-chip dense color="primary" text-color="white">{{ pending.length }}</q-chip>
      <q-btn flat round dense icon="close" size="sm"
             @click="emit('update:modelValue', false)" />
    </div>

    <div v-if="pending.length === 0" class="text-center text-grey-7 q-pa-md">
      <q-icon name="psychology" size="md" />
      <div class="q-mt-sm">Sin propuestas pendientes.</div>
    </div>

    <div class="column q-gutter-y-md">
      <q-card v-for="p in pending" :key="p.id" flat bordered>
        <q-card-section class="q-pb-xs">
          <div class="text-caption text-grey-7">{{ sourceLabel(p.source) }}</div>
          <div class="text-subtitle2 text-weight-medium">
            {{ p.work_order.number }}: {{ p.work_order.title }}
          </div>
        </q-card-section>
        <q-card-section class="q-pt-none text-caption text-grey-8">
          <div v-if="p.proposed_assigned_to">
            <strong>Asignar a:</strong> {{ p.proposed_assigned_to.name }}
          </div>
          <div v-if="p.proposed_window_start">
            <strong>Cuándo:</strong> {{ new Date(p.proposed_window_start).toLocaleString('es-CL') }}
          </div>
          <div v-if="p.proposed_cancellation" class="text-warning">
            Propuesta de cancelación
          </div>
          <div v-if="p.rationale" class="q-mt-xs">{{ p.rationale }}</div>
        </q-card-section>
        <q-card-section class="q-pt-none">
          <q-input
            outlined dense type="textarea" rows="2"
            v-model="decisionNotes[p.id]"
            placeholder="Notas (opcional)"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat color="negative" label="Rechazar" no-caps
                 @click="reject(p)" :loading="store.saving" />
          <q-btn unelevated color="primary" label="Aprobar" no-caps
                 @click="approve(p)" :loading="store.saving" />
        </q-card-actions>
      </q-card>
    </div>
  </aside>
</template>

<style scoped>
.planning-side-panel {
  width: 320px;
  flex-shrink: 0;
  background: #fafafa;
  padding: 12px;
  overflow-y: auto;
  align-self: stretch;
  max-height: calc(100vh - 180px);
}
.planning-side-panel--right {
  border-left: 1px solid #e0e0e0;
}
</style>
