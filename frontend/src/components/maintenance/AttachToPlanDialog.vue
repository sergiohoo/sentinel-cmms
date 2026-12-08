<script setup lang="ts">
import { useQuasar } from 'quasar'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import maintenancePlansApi, {
  type MaintenancePlanSummary,
} from '@/api/maintenancePlans'

interface Props {
  modelValue: boolean
  procedureId: string
  excludePlanIds?: string[]
}

const props = withDefaults(defineProps<Props>(), {
  excludePlanIds: () => [],
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  attached: [response: { plan: MaintenancePlanSummary; created: boolean }]
}>()

const { t } = useI18n()
const $q = useQuasar()

const search = ref('')
const planOptions = ref<MaintenancePlanSummary[]>([])
const selectedPlan = ref<MaintenancePlanSummary | null>(null)
const order = ref<number | null>(null)
const frequencyDays = ref<number | null>(null)
const submitting = ref(false)
const searching = ref(false)

let searchToken = 0

async function runSearch(query: string) {
  const token = ++searchToken
  searching.value = true
  try {
    const { data } = await maintenancePlansApi.searchPlans(query)
    if (token !== searchToken) return
    const list = Array.isArray(data) ? data : (data.results ?? [])
    planOptions.value = list.filter(p => !props.excludePlanIds.includes(p.id))
  } catch {
    if (token === searchToken) planOptions.value = []
  } finally {
    if (token === searchToken) searching.value = false
  }
}

function onSearchInput(value: string, update: (cb: () => void) => void) {
  if (value.length < 2) {
    update(() => { planOptions.value = [] })
    return
  }
  search.value = value
  runSearch(value).then(() => update(() => {}))
}

function reset() {
  search.value = ''
  planOptions.value = []
  selectedPlan.value = null
  order.value = null
  frequencyDays.value = null
}

watch(() => props.modelValue, open => {
  if (open) reset()
})

async function confirm() {
  if (!selectedPlan.value || !props.procedureId) return
  submitting.value = true
  try {
    const body: {
      procedure_id: string
      order?: number
      frequency_override?: { interval_days: number } | null
    } = { procedure_id: props.procedureId }
    if (order.value !== null && order.value > 0) body.order = order.value
    if (frequencyDays.value !== null && frequencyDays.value > 0) {
      body.frequency_override = { interval_days: frequencyDays.value }
    }
    const { data } = await maintenancePlansApi.attachProcedure(
      selectedPlan.value.id, body,
    )
    const msg = data.created
      ? t('procedure.attach.success')
      : t('procedure.attach.alreadyAttached')
    $q.notify({ type: data.created ? 'positive' : 'info', message: msg })
    emit('attached', { plan: selectedPlan.value, created: data.created })
    emit('update:modelValue', false)
  } catch (err: any) {
    const detail = err?.response?.data
    let msg = t('procedure.attach.errorGeneric')
    if (typeof detail === 'object' && detail) {
      const first = Object.values(detail).flat()[0]
      if (typeof first === 'string') msg = first
    }
    $q.notify({ type: 'negative', message: msg })
  } finally {
    submitting.value = false
  }
}

function close() {
  emit('update:modelValue', false)
}
</script>

<template>
  <q-dialog
    :model-value="modelValue"
    @update:model-value="(v: boolean) => emit('update:modelValue', v)"
    persistent
  >
    <q-card style="min-width: 480px; max-width: 560px;" data-testid="attach-to-plan-dialog">
      <q-card-section class="row items-center">
        <div class="text-h6">{{ t('procedure.attach.dialogTitle') }}</div>
        <q-space />
        <q-btn flat round dense icon="close" @click="close" />
      </q-card-section>

      <q-separator />

      <q-card-section class="q-gutter-sm">
        <q-select
          v-model="selectedPlan"
          :options="planOptions"
          :loading="searching"
          option-label="name"
          option-value="id"
          use-input
          input-debounce="300"
          fill-input
          hide-selected
          outlined dense
          :label="t('procedure.attach.searchLabel')"
          :placeholder="t('procedure.attach.searchPlaceholder')"
          data-testid="attach-plan-search"
          @filter="onSearchInput"
        >
          <template #no-option>
            <q-item>
              <q-item-section class="text-grey-6">
                {{ search.length < 2
                  ? t('procedure.attach.searchHint')
                  : t('procedure.attach.noResults') }}
              </q-item-section>
            </q-item>
          </template>
          <template #option="scope">
            <q-item v-bind="scope.itemProps" data-testid="attach-plan-option">
              <q-item-section>
                <q-item-label class="text-weight-medium">
                  {{ scope.opt.code }} · {{ scope.opt.name }}
                </q-item-label>
                <q-item-label v-if="scope.opt.maintenance_type" caption>
                  {{ scope.opt.maintenance_type }}
                </q-item-label>
              </q-item-section>
            </q-item>
          </template>
        </q-select>

        <div class="row q-col-gutter-sm">
          <div class="col-6">
            <q-input
              v-model.number="order"
              type="number"
              outlined dense min="1"
              :label="t('procedure.attach.orderLabel')"
              :placeholder="t('procedure.attach.orderHint')"
              data-testid="attach-order-input"
            />
          </div>
          <div class="col-6">
            <q-input
              v-model.number="frequencyDays"
              type="number"
              outlined dense min="1"
              :label="t('procedure.attach.frequencyLabel')"
              :placeholder="t('procedure.attach.frequencyHint')"
              data-testid="attach-frequency-input"
            />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-actions align="right">
        <q-btn
          flat no-caps
          :label="t('procedure.attach.cancel')"
          @click="close"
        />
        <q-btn
          color="primary" no-caps
          :label="t('procedure.attach.confirm')"
          :loading="submitting"
          :disable="!selectedPlan"
          data-testid="attach-confirm-button"
          @click="confirm"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>
