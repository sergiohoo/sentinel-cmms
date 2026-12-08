<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import StatusBadge from '@/components/common/StatusBadge.vue'
import SyncStatusBanner from '@/components/common/SyncStatusBanner.vue'
import ChecklistExecutor from '@/components/workorders/ChecklistExecutor.vue'
import { useWorkOrder } from '@/composables/useWorkOrder'
import type { ChecklistResponse, ChecklistTemplate, WorkOrder } from '@/types/domain'

type ExecuteTab = 'checklist' | 'info'

const { t, locale } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const loadError = ref<string | null>(null)
const wo = ref<WorkOrder | null>(null)
const tab = ref<ExecuteTab>('checklist')
const {
  executionElapsedMinutes,
  loadWorkOrder,
  runTransition,
  submitChecklistItems,
  startExecutionTimer,
  stopExecutionTimer,
  isOnline,
  actionInProgress,
  syncBanner,
  isSyncBlocked,
  canSyncNow,
  syncInProgress,
  syncNow,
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

const checklistSteps = computed<ChecklistTemplate[]>(() =>
  wo.value?.procedure_snapshot_detail?.steps || [],
)

const existingResponses = computed<ChecklistResponse[]>(() =>
  wo.value?.checklist_responses || [],
)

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

async function handleStepComplete(stepData: ChecklistResponse) {
  if (!wo.value) return

  try {
    await submitChecklistItems(wo.value.id, [stepData], { notifySuccess: false })
  } catch {
    // handled in composable
  }
}

async function handleSubmitAll(items: ChecklistResponse[]) {
  if (!wo.value) return

  try {
    $q.loading.show({ message: t('checklist.submitting') })
    await submitChecklistItems(wo.value.id, items, { successMessage: t('checklist.submitted') })
    if (isOnline.value) {
      await loadWO()
    }
  } finally {
    $q.loading.hide()
  }
}

async function startWork() {
  if (!wo.value) return

  try {
    await runTransition(wo.value.id, 'start')
    await loadWO()
  } catch {
    // handled in composable
  }
}

async function completeWork() {
  if (!wo.value) return

  try {
    await runTransition(wo.value.id, 'complete')
    await router.push({ name: 'dashboard' })
  } catch {
    // handled in composable
  }
}

async function pauseWork() {
  if (!wo.value) return

  $q.dialog({
    title: t('workOrder.pauseDialogTitle'),
    message: t('workOrder.pauseReason'),
    prompt: { model: '', type: 'text' },
    cancel: true,
  }).onOk(async (reason: string) => {
    try {
      await runTransition(wo.value!.id, 'pause', reason)
      await loadWO()
    } catch {
      // handled in composable
    }
  })
}

function goToSyncIssues() {
  void router.push({ name: 'settings' })
}
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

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

      <!-- Header with equipment and safety info -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-gutter-x-sm q-mb-sm">
            <span class="text-h6 text-weight-bold">{{ wo.number }}</span>
            <StatusBadge :status="wo.priority" type="priority" />
            <StatusBadge :status="wo.status" />
          </div>
          <div class="text-subtitle1">{{ wo.equipment_detail?.code }} — {{ wo.equipment_detail?.name }}</div>
          <div class="text-body2 text-grey-7">{{ wo.title }}</div>
          <div v-if="wo.status === 'IN_PROGRESS'" class="text-caption text-primary q-mt-xs">
            {{ t('workOrder.executionTime') }}: {{ executionElapsedMinutes }} min
          </div>
        </q-card-section>

        <!-- Safety alerts -->
        <q-card-section v-if="wo.procedure_snapshot_detail?.required_ppe?.length || wo.procedure_snapshot_detail?.safety_permits?.length" class="q-pt-none">
          <div v-if="wo.procedure_snapshot_detail.required_ppe?.length" class="row q-gutter-xs q-mb-sm">
            <q-icon name="shield" color="warning" size="20px" class="q-mr-xs" />
            <q-chip
              v-for="ppe in wo.procedure_snapshot_detail.required_ppe"
              :key="ppe" dense color="amber-1" text-color="warning" size="sm"
            >{{ $t('ppe.' + ppe, ppe) }}</q-chip>
          </div>
          <div v-if="wo.procedure_snapshot_detail.safety_permits?.length" class="row q-gutter-xs">
            <q-icon name="gavel" color="negative" size="20px" class="q-mr-xs" />
            <q-chip
              v-for="permit in wo.procedure_snapshot_detail.safety_permits"
              :key="permit" dense color="red-1" text-color="negative" size="sm"
            >{{ $t('permits.' + permit, permit) }}</q-chip>
          </div>
        </q-card-section>

        <!-- Action buttons -->
        <q-card-actions class="q-pa-md">
          <q-btn
            v-if="wo.status === 'SCHEDULED'"
            color="primary" icon="play_arrow" :label="t('workOrder.start')"
            size="lg" class="full-width" style="min-height: 56px;"
            :loading="actionInProgress === 'start'"
            :disable="isSyncBlocked || actionInProgress !== null"
            @click="startWork"
          />
          <template v-if="wo.status === 'IN_PROGRESS'">
            <q-btn
              color="warning" icon="pause" :label="t('workOrder.pause')"
              size="lg" style="min-height: 56px;"
              :loading="actionInProgress === 'pause'"
              :disable="isSyncBlocked || actionInProgress !== null"
              @click="pauseWork"
              class="col"
            />
            <q-btn
              color="positive" icon="check_circle" :label="t('workOrder.complete')"
              size="lg" style="min-height: 56px;"
              :loading="actionInProgress === 'complete'"
              :disable="isSyncBlocked || actionInProgress !== null"
              @click="completeWork"
              class="col"
            />
          </template>
          <q-btn
            v-if="wo.status === 'ON_HOLD'"
            color="primary" icon="play_arrow" :label="t('workOrder.resume')"
            size="lg" class="full-width" style="min-height: 56px;"
            :loading="actionInProgress === 'start'"
            :disable="isSyncBlocked || actionInProgress !== null"
            @click="startWork"
          />
        </q-card-actions>
      </q-card>

      <!-- Tabs: Checklist / Info -->
      <q-card>
        <q-tabs v-model="tab" class="text-grey-7" active-color="primary" indicator-color="primary" align="left">
          <q-tab name="checklist" icon="checklist" :label="t('workOrder.tabs.checklist')" />
          <q-tab name="info" icon="info" :label="t('workOrder.tabs.info')" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab" animated>
          <q-tab-panel name="checklist">
            <ChecklistExecutor
              v-if="checklistSteps.length"
              :steps="checklistSteps"
              :responses="existingResponses"
              :readonly="isSyncBlocked"
              @step-complete="handleStepComplete"
              @submit="handleSubmitAll"
            />
            <div v-else class="text-grey-5 text-center q-pa-xl">
              {{ t('common.noChecklist') }}
            </div>
          </q-tab-panel>

          <q-tab-panel name="info">
            <div class="q-gutter-y-md">
              <div>
                <div class="text-caption text-grey-6">{{ t('workOrder.details.description') }}</div>
                <div>{{ wo.description }}</div>
              </div>
              <div class="row q-col-gutter-md">
                <div class="col-6">
                  <div class="text-caption text-grey-6">{{ t('workOrder.details.executionWindow') }}</div>
                  <div>{{ formatDateTime(wo.window_start) }} → {{ formatDateTime(wo.window_end) }}</div>
                </div>
                <div class="col-6">
                  <div class="text-caption text-grey-6">{{ t('workOrder.details.estimatedTime') }}</div>
                  <div>{{ wo.estimated_hours || '—' }} h</div>
                </div>
              </div>
              <div v-if="wo.notes">
                <div class="text-caption text-grey-6">{{ t('workOrder.details.notes') }}</div>
                <div>{{ wo.notes }}</div>
              </div>
            </div>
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
  </div>
</template>
