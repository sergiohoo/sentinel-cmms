<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'
import maintenanceApi, {
  type CauseCode,
  type FailureCode,
  type RemedyCode,
} from '@/api/maintenance'
import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import { usePermissions } from '@/composables/usePermissions'
import { useWorkOrder } from '@/composables/useWorkOrder'
import type { WorkOrder, WorkOrderAction, WorkOrderProgress } from '@/types/domain'
import {
  canSubmitCompletion,
  isCorrective,
} from '@/utils/workOrderClassification'

type DetailTab = 'details' | 'checklist' | 'timeline'

const { t, locale } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const perms = usePermissions()
const loading = ref(true)
const loadError = ref<string | null>(null)
const wo = ref<WorkOrder | null>(null)
const tab = ref<DetailTab>('details')
const {
  executionElapsedMinutes,
  loadWorkOrder,
  runTransition,
  startExecutionTimer,
  stopExecutionTimer,
  actionInProgress,
  syncBanner,
  isSyncBlocked,
  canSyncNow,
  syncInProgress,
  syncNow,
  loadedFromOffline,
  lastLoadedAt,
  isDataStale,
  freshnessCaption,
} = useWorkOrder(wo)

function getErrorMessage(error: unknown) {
  if (typeof error === 'object' && error !== null) {
    const responseDetail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
    if (responseDetail) return responseDetail
  }

  if (error instanceof Error && error.message) {
    return error.message
  }

  return t('workOrder.loadError')
}

async function loadWO() {
  loading.value = true
  loadError.value = null

  try {
    wo.value = await loadWorkOrder(String(route.params.id))
    if (!wo.value) {
      loadError.value = t('workOrder.notAvailable')
      stopExecutionTimer()
      return
    }

    if (wo.value.status === 'IN_PROGRESS') startExecutionTimer(wo.value.started_at)
    else stopExecutionTimer()
  } catch (error) {
    wo.value = null
    loadError.value = getErrorMessage(error)
    stopExecutionTimer()
  } finally {
    loading.value = false
  }
}

onMounted(loadWO)

async function doAction(action: WorkOrderAction, payload?: string | Record<string, unknown>) {
  if (!wo.value) return

  try {
    await runTransition(wo.value.id, action, payload)
    await loadWO()
  } catch {
    // handled in composable
  }
}

const completionDialog = ref(false)
const completionSaving = ref(false)
const completionForm = ref<{
  failure_code: string | null
  cause_code: string | null
  remedy_code: string | null
}>({ failure_code: null, cause_code: null, remedy_code: null })
const failureCodes = ref<FailureCode[]>([])
const causeCodes = ref<CauseCode[]>([])
const remedyCodes = ref<RemedyCode[]>([])

const failureCodeOptions = computed(() =>
  failureCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)
const causeCodeOptions = computed(() =>
  causeCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)
const remedyCodeOptions = computed(() =>
  remedyCodes.value.map(c => ({ label: `${c.code} — ${c.description}`, value: c.id })),
)

const canSubmitCompletionDialog = computed(() =>
  canSubmitCompletion({
    maintenance_type: wo.value?.maintenance_type,
    failure_code: completionForm.value.failure_code,
    cause_code: completionForm.value.cause_code,
    remedy_code: completionForm.value.remedy_code,
  }),
)

async function onCompleteClicked() {
  if (!wo.value) return

  const currentCodes = {
    maintenance_type: wo.value.maintenance_type,
    failure_code: wo.value.failure_code_detail?.id || null,
    cause_code: wo.value.cause_code_detail?.id || null,
    remedy_code: wo.value.remedy_code_detail?.id || null,
  }

  if (!isCorrective(wo.value.maintenance_type) || canSubmitCompletion(currentCodes)) {
    void doAction('complete')
    return
  }

  completionForm.value = {
    failure_code: currentCodes.failure_code,
    cause_code: currentCodes.cause_code,
    remedy_code: currentCodes.remedy_code,
  }

  if (failureCodes.value.length === 0) {
    try {
      const [fc, cc, rc] = await Promise.all([
        maintenanceApi.failureCodes.listAll(),
        maintenanceApi.causeCodes.listAll(),
        maintenanceApi.remedyCodes.listAll(),
      ])
      failureCodes.value = fc
      causeCodes.value = cc
      remedyCodes.value = rc
    } catch {
      $q.notify({ type: 'negative', message: t('workOrder.completeDialog.loadError') })
      return
    }
  }

  completionDialog.value = true
}

async function submitCompletion() {
  if (!wo.value || !canSubmitCompletionDialog.value) return
  completionSaving.value = true
  try {
    await doAction('complete', {
      failure_code: completionForm.value.failure_code,
      cause_code: completionForm.value.cause_code,
      remedy_code: completionForm.value.remedy_code,
    })
    completionDialog.value = false
  } finally {
    completionSaving.value = false
  }
}

function promptPause() {
  $q.dialog({
    title: t('workOrder.pauseDialogTitle'),
    message: t('workOrder.pauseReason'),
    prompt: { model: '', type: 'text' },
    cancel: true,
  }).onOk((reason: string) => {
    void doAction('pause', reason)
  })
}

function goToSyncIssues() {
  void router.push({ name: 'settings' })
}

const checklistProgress = computed<WorkOrderProgress | null | undefined>(() => wo.value?.checklist_progress)
const stateSourceLabel = computed(() => loadedFromOffline.value ? t('workOrder.details.cachedState') : t('workOrder.details.liveState'))
const stateSourceColor = computed(() => (loadedFromOffline.value || isDataStale.value ? 'warning' : 'positive'))

function formatDateTime(value?: string | null) {
  if (!value) return '—'
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleString(localeCode, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function downloadPdf() {
  if (!wo.value) return
  try {
    const response = await apiClient.get(`/work-orders/${wo.value.id}/export/pdf/`, {
      responseType: 'blob',
    })
    const url = URL.createObjectURL(response.data as Blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${wo.value.number}.pdf`
    link.click()
    URL.revokeObjectURL(url)
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo generar el PDF.' })
  }
}
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" />
      <q-space />
      <q-btn
        v-if="wo"
        flat color="secondary" icon="picture_as_pdf" label="Imprimir informe" no-caps
        @click="downloadPdf"
      />
    </div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <q-banner v-else-if="loadError" rounded class="bg-red-1 text-negative q-mb-md">
      <div class="row items-center q-gutter-sm">
        <q-icon name="error" size="20px" />
        <div class="col">
          <div>{{ loadError }}</div>
          <div class="text-caption">{{ t('sync.retry') }}</div>
        </div>
        <q-btn flat dense no-caps icon="refresh" :label="t('sync.retry')" @click="loadWO" />
      </div>
    </q-banner>

    <template v-else-if="wo">
      <SyncStatusBanner
        v-if="syncBanner"
        :color-class="syncBanner.color"
        :icon="syncBanner.icon"
        :message="syncBanner.message"
        :caption="syncBanner.caption"
        :show-sync-action="canSyncNow"
        :sync-label="t('sync.syncNow')"
        :sync-loading="syncInProgress"
        :sync-disabled="syncInProgress"
        :show-issues-action="isSyncBlocked"
        :issues-label="t('settings.issueSummary')"
        :show-refresh-action="true"
        @sync="syncNow"
        @issues="goToSyncIssues"
        @refresh="loadWO"
      />

      <!-- Header -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-gutter-x-sm q-mb-sm">
            <span class="text-h6 text-weight-bold">{{ wo.number }}</span>
            <StatusBadge :status="wo.priority" type="priority" />
            <StatusBadge :status="wo.status" />
            <StatusBadge v-if="wo.window_status && wo.window_status !== 'DONE'" :status="wo.window_status" type="window" />
          </div>
          <div class="text-subtitle1 q-mb-xs">{{ wo.title }}</div>
          <div class="text-body2 text-grey-7">{{ wo.description }}</div>
          <div class="row items-center q-gutter-sm q-mt-sm">
            <q-badge :color="stateSourceColor" :text-color="stateSourceColor === 'warning' ? 'dark' : 'white'" icon="fact_check">
              {{ stateSourceLabel }}
            </q-badge>
            <q-badge v-if="lastLoadedAt" color="blue-grey-1" text-color="blue-grey-9" icon="schedule">
              {{ t('sync.lastSync') }}: {{ formatDateTime(lastLoadedAt) }}
            </q-badge>
            <q-badge v-if="wo.updated_at" color="blue-grey-1" text-color="blue-grey-9" icon="history">
              {{ t('workOrder.details.lastStatusUpdate') }}: {{ formatDateTime(wo.updated_at) }}
            </q-badge>
          </div>
          <div v-if="isDataStale && freshnessCaption" class="text-caption text-orange-10 q-mt-sm">
            {{ freshnessCaption }}
          </div>
        </q-card-section>

        <!-- Actions -->
        <q-card-section class="row q-gutter-sm" v-if="wo.status !== 'CLOSED' && wo.status !== 'CANCELLED'">
          <q-btn
            v-if="['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'].includes(wo.status) && perms.canExecuteWO && wo.procedure_snapshot_detail"
            color="primary" icon="engineering" :label="t('workOrder.execute')"
            :disable="isSyncBlocked"
            @click="router.push({ name: 'work-order-execute', params: { id: wo.id } })"
            style="min-height: 48px;"
          />
          <q-btn
            v-if="wo.status === 'SCHEDULED' && perms.canExecuteWO"
            color="primary" icon="play_arrow" :label="t('workOrder.start')"
            :loading="actionInProgress === 'start'" :disable="isSyncBlocked || actionInProgress !== null"
            @click="doAction('start')" style="min-height: 48px;" outline
          />
          <q-btn
            v-if="wo.status === 'IN_PROGRESS' && perms.canExecuteWO"
            color="warning" icon="pause" :label="t('workOrder.pause')"
            :loading="actionInProgress === 'pause'" :disable="isSyncBlocked || actionInProgress !== null"
            @click="promptPause" style="min-height: 48px;"
          />
          <q-btn
            v-if="wo.status === 'IN_PROGRESS' && perms.canExecuteWO"
            color="positive" icon="check_circle" :label="t('workOrder.complete')"
            :loading="actionInProgress === 'complete'" :disable="isSyncBlocked || actionInProgress !== null"
            @click="onCompleteClicked" style="min-height: 48px;"
          />
          <q-btn
            v-if="wo.status === 'COMPLETED' && perms.canCloseWO"
            color="grey-7" icon="lock" :label="t('workOrder.close')"
            :loading="actionInProgress === 'close'" :disable="isSyncBlocked || actionInProgress !== null"
            @click="doAction('close')" style="min-height: 48px;"
          />
          <q-btn
            v-if="wo.status === 'ON_HOLD' && perms.canExecuteWO"
            color="primary" icon="play_arrow" :label="t('workOrder.resume')"
            :loading="actionInProgress === 'start'" :disable="isSyncBlocked || actionInProgress !== null"
            @click="doAction('start')" style="min-height: 48px;"
          />
        </q-card-section>
      </q-card>

      <!-- Tabs -->
      <q-card>
        <q-tabs v-model="tab" class="text-grey-7" active-color="primary" indicator-color="primary" align="left">
          <q-tab name="details" :label="t('workOrder.tabs.details')" />
          <q-tab name="checklist" :label="`${t('workOrder.tabs.checklist')} ${checklistProgress ? `(${checklistProgress.completed}/${checklistProgress.total})` : ''}`" />
          <q-tab name="timeline" :label="t('workOrder.tabs.timeline')" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab" animated>
          <!-- Details -->
          <q-tab-panel name="details">
            <div class="row q-col-gutter-lg">
              <div class="col-12 col-md-6">
                <div class="text-subtitle2 text-weight-bold q-mb-sm">{{ t('workOrder.details.equipment') }}</div>
                <q-item
                  :clickable="Boolean(wo.equipment)"
                  @click="wo.equipment && router.push({ name: 'equipment-detail', params: { id: wo.equipment } })"
                  class="rounded-borders bg-grey-1"
                >
                  <q-item-section avatar><q-icon name="precision_manufacturing" color="primary" /></q-item-section>
                  <q-item-section>
                    <q-item-label>{{ wo.equipment_detail?.code }} - {{ wo.equipment_detail?.name }}</q-item-label>
                    <q-item-label caption>{{ wo.equipment_detail?.brand }} {{ wo.equipment_detail?.model }}</q-item-label>
                  </q-item-section>
                </q-item>

                <div class="text-subtitle2 text-weight-bold q-mt-lg q-mb-sm">{{ t('workOrder.details.assignment') }}</div>
                <div class="q-gutter-y-xs">
                  <div><strong>{{ t('workOrder.details.technician') }}:</strong> {{ wo.assigned_to_detail?.full_name || t('common.unassigned') }}</div>
                  <div><strong>{{ t('workOrder.details.requestedBy') }}:</strong> {{ wo.requested_by_name }}</div>
                  <div v-if="wo.closed_by_name"><strong>{{ t('workOrder.details.closedBy') }}:</strong> {{ wo.closed_by_name }}</div>
                </div>

                <div class="text-subtitle2 text-weight-bold q-mt-lg q-mb-sm">{{ t('workOrder.details.executionWindow') }}</div>
                <div class="q-gutter-y-xs">
                  <div><strong>{{ t('workOrder.details.startAt') }}:</strong> {{ formatDateTime(wo.window_start) }}</div>
                  <div><strong>{{ t('workOrder.details.idealAt') }}:</strong> {{ formatDateTime(wo.window_ideal) }}</div>
                  <div><strong>{{ t('workOrder.details.deadline') }}:</strong> {{ formatDateTime(wo.window_end) }}</div>
                </div>
              </div>

              <div class="col-12 col-md-6">
                <div class="text-subtitle2 text-weight-bold q-mb-sm">{{ t('workOrder.details.metrics') }}</div>
                <div class="q-gutter-y-xs">
                  <div v-if="wo.estimated_hours"><strong>{{ t('workOrder.details.estimated') }}:</strong> {{ wo.estimated_hours }}h</div>
                  <div v-if="wo.actual_hours"><strong>{{ t('workOrder.details.actual') }}:</strong> {{ wo.actual_hours }}h</div>
                  <div v-if="wo.downtime_hours"><strong>{{ t('workOrder.details.downtime') }}:</strong> {{ wo.downtime_hours }}h</div>
                  <div v-if="wo.started_at"><strong>{{ t('workOrder.details.realStart') }}:</strong> {{ formatDateTime(wo.started_at) }}</div>
                  <div v-if="wo.status === 'IN_PROGRESS'"><strong>{{ t('workOrder.executionTime') }}:</strong> {{ executionElapsedMinutes }} min</div>
                  <div v-if="wo.completed_at"><strong>{{ t('workOrder.details.completedAt') }}:</strong> {{ formatDateTime(wo.completed_at) }}</div>
                </div>

                <template v-if="wo.failure_code_detail">
                  <div class="text-subtitle2 text-weight-bold q-mt-lg q-mb-sm">{{ t('workOrder.details.failureAnalysis') }}</div>
                  <div class="q-gutter-y-xs">
                    <div><strong>{{ t('workOrder.details.failure') }}:</strong> {{ wo.failure_code_detail.description }}</div>
                    <div v-if="wo.cause_code_detail"><strong>{{ t('workOrder.details.cause') }}:</strong> {{ wo.cause_code_detail.description }}</div>
                    <div v-if="wo.remedy_code_detail"><strong>{{ t('workOrder.details.remedy') }}:</strong> {{ wo.remedy_code_detail.description }}</div>
                  </div>
                </template>

                <!-- External provider -->
                <template v-if="wo.external_provider_detail || wo.requires_oem">
                  <div class="text-subtitle2 text-weight-bold q-mt-lg q-mb-sm">{{ t('provider.title') }}</div>
                  <div class="q-gutter-y-xs">
                    <div v-if="wo.requires_oem">
                      <q-badge color="warning" icon="engineering">{{ t('provider.requiresOEM') }}</q-badge>
                    </div>
                    <template v-if="wo.external_provider_detail">
                      <div><strong>{{ t('provider.provider') }}:</strong> {{ wo.external_provider_detail.name }}</div>
                      <div><strong>{{ t('provider.specialty') }}:</strong> {{ wo.external_provider_detail.specialty }}</div>
                      <div v-if="wo.external_provider_detail.contact_name">
                        <strong>{{ t('provider.contact') }}:</strong> {{ wo.external_provider_detail.contact_name }}
                        <span v-if="wo.external_provider_detail.contact_phone"> — {{ wo.external_provider_detail.contact_phone }}</span>
                      </div>
                    </template>
                    <div v-if="wo.external_reference"><strong>{{ t('provider.reference') }}:</strong> {{ wo.external_reference }}</div>
                  </div>
                </template>

                <!-- Safety info from procedure snapshot -->
                <template v-if="wo.procedure_snapshot_detail">
                  <div class="text-subtitle2 text-weight-bold q-mt-lg q-mb-sm">{{ t('workOrder.details.safety') }}</div>
                  <div v-if="wo.procedure_snapshot_detail.required_ppe?.length" class="row q-gutter-xs q-mb-sm">
                    <q-chip
                      v-for="ppe in wo.procedure_snapshot_detail.required_ppe"
                      :key="ppe" dense color="amber-1" text-color="warning" icon="shield"
                    >{{ $t('ppe.' + ppe, ppe) }}</q-chip>
                  </div>
                  <div v-if="wo.procedure_snapshot_detail.safety_permits?.length" class="row q-gutter-xs">
                    <q-chip
                      v-for="permit in wo.procedure_snapshot_detail.safety_permits"
                      :key="permit" dense color="red-1" text-color="negative" icon="gavel"
                    >{{ $t('permits.' + permit, permit) }}</q-chip>
                  </div>
                </template>
              </div>
            </div>
          </q-tab-panel>

          <!-- Checklist -->
          <q-tab-panel name="checklist">
            <template v-if="wo.procedure_snapshot_detail?.steps?.length">
              <q-list separator>
                <q-item v-for="step in wo.procedure_snapshot_detail.steps" :key="step.id" style="min-height: 48px;">
                  <q-item-section avatar>
                    <q-icon
                      :name="wo.checklist_responses?.find(r => r.template?.id === step.id) ? 'check_circle' : 'radio_button_unchecked'"
                      :color="wo.checklist_responses?.find(r => r.template?.id === step.id) ? 'positive' : 'grey-4'"
                      size="24px"
                    />
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>
                      <span class="text-weight-medium">{{ step.order }}.</span> {{ step.description }}
                    </q-item-label>
                    <q-item-label caption>
                      {{ t('checklist.stepTypes.' + step.step_type) }}
                      <span v-if="step.unit"> | {{ step.min_value }}-{{ step.max_value }} {{ step.unit }}</span>
                      <span v-if="step.safety_note" class="text-negative"> | {{ step.safety_note }}</span>
                    </q-item-label>
                  </q-item-section>
                  <q-item-section side v-if="wo.checklist_responses?.find(r => r.template?.id === step.id)">
                    <span class="text-caption text-positive">
                      {{ wo.checklist_responses.find(r => r.template?.id === step.id)?.value_numeric
                         || wo.checklist_responses.find(r => r.template?.id === step.id)?.value_text
                         || (wo.checklist_responses.find(r => r.template?.id === step.id)?.value_check ? t('checklist.ok') : '')
                      }}
                    </span>
                  </q-item-section>
                </q-item>
              </q-list>
            </template>
            <div v-else class="text-grey-5 text-center q-pa-lg">
              {{ t('common.noChecklist') }}
            </div>
          </q-tab-panel>

          <!-- Timeline -->
          <q-tab-panel name="timeline">
            <q-timeline color="primary">
              <q-timeline-entry
                v-for="log in wo.status_logs"
                :key="log.id"
                :subtitle="formatDateTime(log.changed_at)"
              >
                <template #title>
                  <div class="row items-center q-gutter-x-sm">
                    <StatusBadge :status="log.from_status" size="sm" />
                    <q-icon name="arrow_forward" size="14px" />
                    <StatusBadge :status="log.to_status" size="sm" />
                  </div>
                </template>
                <div class="text-caption text-grey-7">
                  {{ log.changed_by_name }}
                  <span v-if="log.reason"> - {{ log.reason }}</span>
                </div>
              </q-timeline-entry>
              <q-timeline-entry v-if="!wo.status_logs?.length" :subtitle="t('common.noData')">
                <template #title>{{ t('common.noTransitions') }}</template>
              </q-timeline-entry>
            </q-timeline>
          </q-tab-panel>
        </q-tab-panels>
      </q-card>
    </template>

    <q-banner v-else rounded class="bg-grey-1 text-grey-8 q-mb-md">
      <div class="row items-center q-gutter-sm">
        <q-icon name="info" size="20px" />
        <div class="col">{{ t('workOrder.notAvailable') }}</div>
        <q-btn flat dense no-caps icon="refresh" :label="t('sync.retry')" @click="loadWO" />
      </div>
    </q-banner>

    <q-dialog v-model="completionDialog" persistent>
      <q-card style="min-width: 420px; max-width: 540px">
        <q-card-section>
          <div class="text-h6">{{ t('workOrder.completeDialog.title') }}</div>
          <div class="text-caption text-grey-7 q-mt-xs">
            {{ t('workOrder.completeDialog.hint') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-model="completionForm.failure_code"
            :options="failureCodeOptions"
            emit-value map-options
            use-input input-debounce="200"
            :label="t('workOrder.form.failureCode') + ' *'"
            outlined dense
            @filter="(val, update) => update(() => {})"
          />
          <q-select
            v-model="completionForm.cause_code"
            :options="causeCodeOptions"
            emit-value map-options
            use-input input-debounce="200"
            :label="t('workOrder.form.causeCode') + ' *'"
            outlined dense
            @filter="(val, update) => update(() => {})"
          />
          <q-select
            v-model="completionForm.remedy_code"
            :options="remedyCodeOptions"
            emit-value map-options
            use-input input-debounce="200"
            :label="t('workOrder.form.remedyCode') + ' *'"
            outlined dense
            @filter="(val, update) => update(() => {})"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup :disable="completionSaving" />
          <q-btn
            color="positive"
            :label="t('workOrder.completeDialog.submit')"
            :loading="completionSaving"
            :disable="!canSubmitCompletionDialog"
            @click="submitCompletion"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
