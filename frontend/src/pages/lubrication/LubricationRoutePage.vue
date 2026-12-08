<script setup lang="ts">
import lubricationApi from '@/api/lubrication'
import type { LubricationRouteDetail, LubricationRoutePoint } from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

interface RouteExecutionState {
  status: string | null
  quantity_applied: number | null
  observations: string
  skip_reason: string
}

const { t } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const routeData = ref<LubricationRouteDetail | null>(null)
const executions = ref<Record<string, RouteExecutionState>>({})
const submitting = ref(false)

const methodIcons: Record<string, string> = {
  PUMP_CENTRALIZED: 'water_drop',
  GREASE_GUN_MANUAL: 'colorize',
  GREASE_GUN_AUTO: 'precision_manufacturing',
  OIL_BATH: 'opacity',
  DRIP: 'water_drop',
  SPLASH: 'waves',
  BRUSH: 'brush',
  SPRAY: 'spray',
}

const completedCount = computed(() => Object.values(executions.value).filter((execution) => Boolean(execution.status)).length)
const totalCount = computed(() => routeData.value?.route_points?.length ?? 0)

function getErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response
    if (response?.data?.detail) {
      return response.data.detail
    }
  }

  return t('common.error')
}

function getExec(pointId: string): RouteExecutionState {
  if (!executions.value[pointId]) {
    executions.value[pointId] = {
      status: null,
      quantity_applied: null,
      observations: '',
      skip_reason: '',
    }
  }

  return executions.value[pointId]
}

function markCompleted(rp: LubricationRoutePoint): void {
  const execution = getExec(rp.point.id)
  const quantity = Number.parseFloat(String(rp.point.quantity ?? ''))

  execution.status = 'COMPLETED'
  execution.quantity_applied = Number.isFinite(quantity) ? quantity : null
}

function markSkipped(rp: LubricationRoutePoint, reason: string): void {
  const execution = getExec(rp.point.id)
  const reasonLabels: Record<string, string> = {
    SKIPPED: t('lubrication.noLubricant'),
    INACCESSIBLE: t('lubrication.inaccessible'),
    EQUIPMENT_RUNNING: t('lubrication.equipmentRunning'),
  }

  execution.status = reason
  execution.skip_reason = reasonLabels[reason] ?? reason
}

async function loadRoute(): Promise<void> {
  loading.value = true

  try {
    const routeId = String(route.params.id ?? '')
    if (!routeId) {
      routeData.value = null
      return
    }

    const { data } = await lubricationApi.getRoute(routeId)
    routeData.value = data
  } catch (error) {
    routeData.value = null
    $q.notify({ type: 'negative', message: getErrorMessage(error) })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadRoute()
})

async function submitRoute(): Promise<void> {
  if (!routeData.value) {
    return
  }

  submitting.value = true

  try {
    const items: Array<Record<string, unknown>> = []

    for (const rp of routeData.value.route_points ?? []) {
      const execution = executions.value[rp.point.id]
      if (!execution?.status) continue

      items.push({
        route: routeData.value.id,
        point: rp.point.id,
        executed_at: new Date().toISOString(),
        quantity_applied: execution.status === 'COMPLETED' ? execution.quantity_applied : null,
        lubricant_used: rp.point.lubricant ?? rp.point.lubricant_name ?? null,
        status: execution.status,
        skip_reason: execution.skip_reason || null,
        observations: execution.observations || null,
      })
    }

    await lubricationApi.batchExecutions({ items })
    $q.notify({ type: 'positive', message: t('lubrication.routeCompleted') })
    await router.back()
  } catch (error) {
    $q.notify({ type: 'negative', message: getErrorMessage(error) })
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="routeData">
      <!-- Header -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-h6 text-weight-bold">{{ routeData.code }} — {{ routeData.name }}</div>
          <div class="text-caption text-grey-7">
            {{ routeData.division_name }} | ~{{ routeData.estimated_duration_minutes }} {{ t('common.minutesShort') }} |
            {{ routeData.route_points?.length }} {{ t('lubrication.points') }}
          </div>
        </q-card-section>
        <q-linear-progress
          :value="totalCount > 0 ? completedCount / totalCount : 0"
          color="positive" track-color="grey-3" size="6px"
        />
      </q-card>

      <!-- Points list -->
      <div class="column q-gutter-y-sm q-mb-lg">
        <q-card
          v-for="rp in routeData.route_points ?? []"
          :key="rp.id"
          :class="{ 'bg-green-1': getExec(rp.point.id).status === 'COMPLETED', 'bg-orange-1': getExec(rp.point.id).status && getExec(rp.point.id).status !== 'COMPLETED' }"
        >
          <q-card-section>
            <!-- Point header -->
            <div class="row items-center q-mb-sm">
              <q-avatar size="32px" color="primary" text-color="white" class="q-mr-sm">
                {{ rp.order }}
              </q-avatar>
              <div class="col">
                <div class="text-subtitle2 text-weight-medium">{{ rp.point.equipment_code }} — {{ rp.point.name }}</div>
                <div class="text-caption text-grey-7">
                  <q-icon :name="methodIcons[rp.point.method] || 'water_drop'" size="14px" class="q-mr-xs" />
                  {{ rp.point.lubricant_brand }} {{ rp.point.lubricant_name }} |
                  {{ rp.point.quantity }} {{ rp.point.quantity_unit }}
                </div>
              </div>
              <q-icon
                v-if="getExec(rp.point.id).status === 'COMPLETED'"
                name="check_circle" color="positive" size="28px"
              />
              <q-icon
                v-else-if="getExec(rp.point.id).status"
                name="warning" color="warning" size="28px"
              />
            </div>

            <!-- Safety note -->
            <q-banner v-if="rp.point.requires_equipment_stopped" class="bg-red-1 text-negative q-mb-sm" rounded dense>
              <template #avatar><q-icon name="warning" /></template>
              {{ t('lubrication.requiresStopped') }}
            </q-banner>

            <!-- Special instructions -->
            <div v-if="rp.special_instructions" class="text-caption text-info q-mb-sm">
              {{ rp.special_instructions }}
            </div>

            <!-- Action buttons (only if not yet recorded) -->
            <div v-if="!getExec(rp.point.id).status" class="row q-gutter-sm q-mt-sm">
              <q-btn
                color="positive" icon="check" :label="t('lubrication.lubricated')"
                @click="markCompleted(rp)"
                style="min-height: 48px;" class="col"
              />
              <q-btn-dropdown
                color="warning" icon="block" :label="t('lubrication.skip')"
                style="min-height: 48px;" class="col"
              >
                <q-list>
                  <q-item clickable v-close-popup @click="markSkipped(rp, 'EQUIPMENT_RUNNING')">
                    <q-item-section>{{ t('lubrication.equipmentRunning') }}</q-item-section>
                  </q-item>
                  <q-item clickable v-close-popup @click="markSkipped(rp, 'INACCESSIBLE')">
                    <q-item-section>{{ t('lubrication.inaccessible') }}</q-item-section>
                  </q-item>
                  <q-item clickable v-close-popup @click="markSkipped(rp, 'SKIPPED')">
                    <q-item-section>{{ t('lubrication.noLubricant') }}</q-item-section>
                  </q-item>
                </q-list>
              </q-btn-dropdown>
            </div>

            <!-- Observations (after marking) -->
            <q-input
              v-if="getExec(rp.point.id).status"
              v-model="getExec(rp.point.id).observations"
              :label="t('lubrication.observations')"
              dense outlined class="q-mt-sm"
            />
          </q-card-section>
        </q-card>
      </div>

      <!-- Submit button -->
      <div class="row justify-center q-mb-lg">
        <q-btn
          color="primary" icon="send" :label="t('lubrication.submitRoute')"
          size="lg" :loading="submitting"
          :disable="completedCount === 0"
          @click="submitRoute"
          style="min-height: 56px; min-width: 280px;"
        />
      </div>
    </template>
  </div>
</template>
