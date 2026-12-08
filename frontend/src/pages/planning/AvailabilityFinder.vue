<script setup lang="ts">
import { useQuasar } from 'quasar'
import { ref, watch } from 'vue'

import type { AvailabilityCandidate } from '@/api/planning'
import { usePlanningStore } from '@/stores/planning'

const props = defineProps<{
  modelValue: boolean
  defaultDivisionId?: string | null
  divisions?: Array<{ id: string; name: string }>
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  pick: [payload: { candidate: AvailabilityCandidate; atIso: string; durationHours: number }]
}>()

const $q = useQuasar()
const store = usePlanningStore()

const at = ref<string>(localISONow())
const durationHours = ref<number>(2)
const divisionId = ref<string | null>(props.defaultDivisionId ?? null)

function localISONow(): string {
  const d = new Date()
  d.setSeconds(0, 0)
  return d.toISOString().slice(0, 16)
}

async function refresh() {
  try {
    await store.loadAvailability({
      at: new Date(at.value).toISOString(),
      durationHours: durationHours.value,
      division: divisionId.value || undefined,
      limit: 30,
    })
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo cargar disponibilidad' })
  }
}

watch(() => props.modelValue, (open) => {
  if (open) {
    // Re-sync from the page's filter every time the modal opens, so changing
    // the division filter outside and reopening picks up the new value.
    divisionId.value = props.defaultDivisionId ?? null
    at.value = localISONow()
    refresh()
  }
})

// If the page changes the filter while the modal is already open, follow it.
watch(() => props.defaultDivisionId, (val) => {
  if (props.modelValue) {
    divisionId.value = val ?? null
    refresh()
  }
})

function badgeClass(score: number) {
  if (score >= 0.8) return 'bg-positive text-white'
  if (score >= 0.5) return 'bg-warning text-white'
  return 'bg-grey-5 text-white'
}
</script>

<template>
  <q-dialog
    :model-value="modelValue"
    @update:model-value="(v) => emit('update:modelValue', v)"
    full-width
  >
    <q-card style="max-width: 800px;">
      <q-card-section class="row items-center">
        <q-icon name="bolt" size="md" color="warning" />
        <div class="text-h6 q-ml-sm">¿Quién está disponible?</div>
        <q-space />
        <q-btn flat round icon="close" v-close-popup />
      </q-card-section>

      <q-card-section class="q-gutter-y-sm">
        <div class="row q-gutter-x-sm items-end">
          <q-input
            outlined dense
            v-model="at"
            type="datetime-local"
            label="Cuándo"
            class="col-grow"
            @update:model-value="refresh"
          />
          <q-input
            outlined dense type="number"
            v-model.number="durationHours"
            label="Duración (h)"
            min="0.5" step="0.5"
            style="width: 130px;"
            @blur="refresh"
          />
          <q-btn flat icon="refresh" @click="refresh" :loading="store.availabilityLoading" />
        </div>
        <q-select
          outlined dense
          v-model="divisionId"
          :options="[
            { label: 'Todas las divisiones', value: null },
            ...(divisions || []).map(d => ({ label: d.name, value: d.id }))
          ]"
          emit-value map-options
          label="División afectada"
          @update:model-value="refresh"
        />
      </q-card-section>

      <q-separator />

      <q-card-section style="max-height: 60vh; overflow: auto;">
        <q-list separator>
          <q-item v-for="c in store.candidates" :key="c.user_id">
            <q-item-section avatar>
              <q-avatar :color="c.same_division ? 'primary' : 'grey-5'" text-color="white">
                <q-icon name="person" />
              </q-avatar>
            </q-item-section>
            <q-item-section>
              <q-item-label class="text-weight-medium">{{ c.name }}</q-item-label>
              <q-item-label caption>
                {{ c.role }} · {{ c.division?.name ?? 'sin división' }}
              </q-item-label>
              <q-item-label caption>
                Libre {{ c.free_window_hours }}h · carga hoy {{ c.load_today_pct }}%
              </q-item-label>
              <q-item-label caption class="q-mt-xs">
                <q-chip dense v-for="r in c.reasons" :key="r" size="sm">{{ r }}</q-chip>
              </q-item-label>
            </q-item-section>
            <q-item-section side>
              <q-chip dense size="md" :class="badgeClass(c.score)">
                {{ Math.round(c.score * 100) }}
              </q-chip>
              <q-btn flat dense color="primary" no-caps label="Asignar"
                     @click="emit('pick', {
                       candidate: c,
                       atIso: new Date(at).toISOString(),
                       durationHours,
                     })" />
            </q-item-section>
          </q-item>
        </q-list>
        <div v-if="store.candidates.length === 0 && !store.availabilityLoading"
             class="text-center text-grey-7 q-pa-md">
          Sin candidatos para esos parámetros.
        </div>
      </q-card-section>

      <q-card-section class="text-caption text-grey-7">
        Mostrando top {{ store.candidates.length }} de
        {{ store.availabilityTotal }} candidatos evaluados.
        <span v-if="divisionId">
          El filtro de división <strong>solo afecta el ranking</strong>:
          los de esa división reciben un +0.2 de score, no excluye a los demás.
        </span>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>
