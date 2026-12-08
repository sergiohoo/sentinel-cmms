<script setup lang="ts">
import { useQuasar } from 'quasar'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import maintenancePlansApi from '@/api/maintenancePlans'
import proceduresApi, { type ProcedureSummary } from '@/api/procedures'

interface Props {
  modelValue: boolean
  planId: string
  excludeProcedureIds?: string[]
}

const props = withDefaults(defineProps<Props>(), {
  excludeProcedureIds: () => [],
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  added: [procedureId: string]
}>()

const { t } = useI18n()
const $q = useQuasar()

const search = ref('')
const procedureOptions = ref<ProcedureSummary[]>([])
const selectedProcedure = ref<ProcedureSummary | null>(null)
const order = ref<number | null>(null)
const frequencyDays = ref<number | null>(null)
const submitting = ref(false)
const searching = ref(false)

let searchToken = 0

async function runSearch(query: string) {
  const token = ++searchToken
  searching.value = true
  try {
    const { data } = await proceduresApi.searchProcedures(query)
    if (token !== searchToken) return
    const list = Array.isArray(data) ? data : (data.results ?? [])
    procedureOptions.value = list.filter(
      p => !props.excludeProcedureIds.includes(p.id),
    )
  } catch {
    if (token === searchToken) procedureOptions.value = []
  } finally {
    if (token === searchToken) searching.value = false
  }
}

function onSearchInput(value: string, update: (cb: () => void) => void) {
  if (value.length < 2) {
    update(() => { procedureOptions.value = [] })
    return
  }
  search.value = value
  runSearch(value).then(() => update(() => {}))
}

function reset() {
  search.value = ''
  procedureOptions.value = []
  selectedProcedure.value = null
  order.value = null
  frequencyDays.value = null
}

watch(() => props.modelValue, open => {
  if (open) reset()
})

function buildSublabel(p: ProcedureSummary): string {
  const parts: string[] = []
  if (p.estimated_duration_minutes != null) {
    parts.push(`${p.estimated_duration_minutes} ${t('plan.procedures.minutesShort')}`)
  }
  if (!p.used_in_plans_count) {
    parts.push(t('plan.procedures.noUsage'))
  } else {
    const codes = (p.used_in_plans_codes || []).slice(0, 3)
    let usage = `${t('plan.procedures.usedIn')}: ${codes.join(', ')}`
    const overflow = p.used_in_plans_count - codes.length
    if (overflow > 0) {
      usage += ` +${overflow} ${t('plan.procedures.more')}`
    }
    parts.push(usage)
  }
  return parts.join(' · ')
}

async function confirm() {
  if (!selectedProcedure.value || !props.planId) return
  submitting.value = true
  try {
    const body: {
      procedure_id: string
      order?: number
      frequency_override?: { interval_days: number } | null
    } = { procedure_id: selectedProcedure.value.id }
    if (order.value !== null && order.value > 0) body.order = order.value
    if (frequencyDays.value !== null && frequencyDays.value > 0) {
      body.frequency_override = { interval_days: frequencyDays.value }
    }
    const { data } = await maintenancePlansApi.attachProcedure(props.planId, body)
    const msg = data.created
      ? t('plan.procedures.addSuccess')
      : t('plan.procedures.alreadyAttached')
    $q.notify({ type: data.created ? 'positive' : 'info', message: msg })
    emit('added', selectedProcedure.value.id)
    emit('update:modelValue', false)
  } catch (err: any) {
    const detail = err?.response?.data
    let msg = t('plan.procedures.addError')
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
    <q-card style="min-width: 520px; max-width: 600px;" data-testid="add-procedure-dialog">
      <q-card-section class="row items-center">
        <div class="text-h6">{{ t('plan.procedures.dialogTitle') }}</div>
        <q-space />
        <q-btn flat round dense icon="close" @click="close" />
      </q-card-section>

      <q-separator />

      <q-card-section class="q-gutter-sm">
        <q-select
          v-model="selectedProcedure"
          :options="procedureOptions"
          :loading="searching"
          option-label="name"
          option-value="id"
          use-input
          input-debounce="300"
          fill-input
          hide-selected
          outlined dense
          :label="t('plan.procedures.searchLabel')"
          :placeholder="t('plan.procedures.searchPlaceholder')"
          data-testid="add-procedure-search"
          @filter="onSearchInput"
        >
          <template #no-option>
            <q-item>
              <q-item-section class="text-grey-6">
                {{ search.length < 2
                  ? t('plan.procedures.searchHint')
                  : t('plan.procedures.noResults') }}
              </q-item-section>
            </q-item>
          </template>
          <template #option="scope">
            <q-item v-bind="scope.itemProps" data-testid="add-procedure-option">
              <q-item-section>
                <q-item-label class="text-weight-medium">
                  {{ scope.opt.name }}
                </q-item-label>
                <q-item-label caption>
                  {{ buildSublabel(scope.opt) }}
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
              :label="t('plan.procedures.orderLabel')"
              :placeholder="t('plan.procedures.orderHint')"
              data-testid="add-procedure-order-input"
            />
          </div>
          <div class="col-6">
            <q-input
              v-model.number="frequencyDays"
              type="number"
              outlined dense min="1"
              :label="t('plan.procedures.frequencyLabel')"
              :placeholder="t('plan.procedures.frequencyHint')"
              data-testid="add-procedure-frequency-input"
            />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-actions align="right">
        <q-btn flat no-caps :label="t('procedure.attach.cancel')" @click="close" />
        <q-btn
          color="primary" no-caps
          :label="t('plan.procedures.add')"
          :loading="submitting"
          :disable="!selectedProcedure"
          data-testid="add-procedure-confirm-button"
          @click="confirm"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>
