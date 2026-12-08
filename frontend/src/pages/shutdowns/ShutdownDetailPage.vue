<script setup lang="ts">
import shutdownsApi from '@/api/shutdowns'
import type { ShutdownDetail, ShutdownGanttPhase, ShutdownReadiness } from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

type ShutdownTab = 'gantt' | 'readiness' | 'resources' | 'equipment'

const { t, locale } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const sd = ref<ShutdownDetail | null>(null)
const ganttData = ref<ShutdownGanttPhase[]>([])
const readiness = ref<ShutdownReadiness | null>(null)
const tab = ref<ShutdownTab>('gantt')

const shutdownId = computed(() => String(route.params.id ?? ''))

const statusColors: Record<string, string> = {
  DRAFT: 'blue-grey',
  PLANNING: 'blue',
  APPROVED: 'indigo',
  IN_PREPARATION: 'warning',
  IN_EXECUTION: 'primary',
  COMPLETED: 'positive',
  CANCELLED: 'negative',
  PENDING: 'blue-grey',
  IN_PROGRESS: 'primary',
  DELAYED: 'negative',
  REQUESTED: 'blue-grey',
  PLANNED: 'blue',
  SCHEDULED: 'indigo',
  ON_HOLD: 'warning',
  CLOSED: 'grey',
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return '—'

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(iso).toLocaleString(localeCode, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatCurrency(value?: number | string | null): string {
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return `$${Number(value || 0).toLocaleString(localeCode)}`
}

function toTimestamp(value?: string | null, fallback = 0): number {
  const parsed = value ? new Date(value).getTime() : Number.NaN
  return Number.isFinite(parsed) ? parsed : fallback
}

function getErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response
    if (response?.data?.detail) {
      return response.data.detail
    }
  }

  return t('common.error')
}

async function loadData(): Promise<void> {
  if (!shutdownId.value) {
    loading.value = false
    sd.value = null
    ganttData.value = []
    readiness.value = null
    return
  }

  loading.value = true

  try {
    const [sdResp, ganttResp, readResp] = await Promise.all([
      shutdownsApi.get(shutdownId.value),
      shutdownsApi.gantt(shutdownId.value),
      shutdownsApi.readiness(shutdownId.value),
    ])

    sd.value = sdResp.data
    ganttData.value = ganttResp.data
    readiness.value = readResp.data
  } catch (error) {
    sd.value = null
    ganttData.value = []
    readiness.value = null
    $q.notify({ type: 'negative', message: getErrorMessage(error) })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadData()
})

const ganttStart = computed(() => toTimestamp(sd.value?.planned_start, 0))
const ganttEnd = computed(() => toTimestamp(sd.value?.planned_end, 1))
const ganttRange = computed(() => Math.max(1, ganttEnd.value - ganttStart.value))

function ganttBarStyle(start?: string | null, end?: string | null): { left: string; width: string } {
  const s = toTimestamp(start, ganttStart.value)
  const e = toTimestamp(end, s)
  const left = Math.max(0, ((s - ganttStart.value) / ganttRange.value) * 100)
  const width = Math.max(1, ((e - s) / ganttRange.value) * 100)
  return { left: `${left}%`, width: `${width}%` }
}

async function doApprove(): Promise<void> {
  if (!sd.value) {
    return
  }

  try {
    $q.loading.show()
    await shutdownsApi.approve(sd.value.id)
    await loadData()
    $q.notify({ type: 'positive', message: t('shutdown.approved') })
  } catch (error) {
    $q.notify({ type: 'negative', message: getErrorMessage(error) })
  } finally {
    $q.loading.hide()
  }
}
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="sd">
      <!-- Header -->
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-gutter-x-sm q-mb-sm">
            <span class="text-h5 text-weight-bold">{{ sd.code }}</span>
            <q-badge :color="statusColors[sd.status]" :label="sd.status" size="md" />
            <q-badge color="blue-grey" :label="sd.shutdown_type" />
          </div>
          <div class="text-h6">{{ sd.name }}</div>
          <div class="text-body2 text-grey-7 q-mt-xs">
            {{ sd.division_name }} | {{ t('shutdown.coordinator') }}: {{ sd.coordinator_name }} |
            {{ formatDateTime(sd.planned_start) }} → {{ formatDateTime(sd.planned_end) }} |
            {{ sd.planned_duration_hours }}h | {{ sd.estimated_man_hours }} HH {{ t('common.estimatedShort') }}
          </div>
          <div v-if="sd.actual_man_hours" class="text-caption text-grey-6 q-mt-xs">
            {{ t('shutdown.actual') }}: {{ sd.actual_man_hours }} HH | {{ formatCurrency(sd.actual_cost) }}
          </div>
        </q-card-section>
        <q-card-actions v-if="sd.status === 'PLANNING' || sd.status === 'DRAFT'">
          <q-btn color="positive" icon="check" :label="t('shutdown.approve')" @click="doApprove" style="min-height: 48px;" />
        </q-card-actions>
      </q-card>

      <!-- Tabs -->
      <q-card>
        <q-tabs v-model="tab" class="text-grey-7" active-color="primary" indicator-color="primary" align="left">
          <q-tab name="gantt" icon="view_timeline" :label="t('shutdown.gantt')" />
          <q-tab name="readiness" icon="checklist" :label="t('shutdown.readiness')" />
          <q-tab name="resources" icon="groups" :label="`${t('shutdown.resources')} (${sd.resources?.length || 0})`" />
          <q-tab name="equipment" icon="precision_manufacturing" :label="`${t('equipment.title')} (${sd.equipment_list?.length || 0})`" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab" animated>
          <!-- Gantt -->
          <q-tab-panel name="gantt">
            <div class="text-subtitle2 text-weight-bold q-mb-md">{{ t('shutdown.gantt') }}</div>
            <div v-for="phase in ganttData" :key="phase.id" class="q-mb-md">
              <!-- Phase bar -->
              <div class="row items-center q-mb-xs">
                <div style="width: 200px;" class="text-caption text-weight-bold ellipsis">
                  {{ phase.name }}
                </div>
                <div class="col relative-position" style="height: 24px; background: #F5F5F5; border-radius: 4px;">
                  <div
                    class="absolute"
                    :class="`bg-${statusColors[phase.status] || 'primary'}`"
                    :style="{ ...ganttBarStyle(phase.planned_start, phase.planned_end), height: '100%', borderRadius: '4px', opacity: 0.7 }"
                  />
                </div>
                <q-badge :color="statusColors[phase.status]" :label="phase.status" class="q-ml-sm" />
              </div>

              <!-- Task bars -->
              <div v-for="task in phase.children" :key="task.id" class="row items-center q-mb-xs q-pl-md">
                <div style="width: 184px;" class="text-caption ellipsis">
                  <q-icon v-if="task.is_critical_path" name="star" color="negative" size="12px" class="q-mr-xs" />
                  {{ task.wo_number }}
                </div>
                <div class="col relative-position" style="height: 18px; background: #FAFAFA; border-radius: 3px;">
                  <div
                    class="absolute"
                    :class="task.is_critical_path ? 'bg-negative' : `bg-${statusColors[task.status] || 'blue'}`"
                    :style="{ ...ganttBarStyle(task.planned_start, task.planned_end), height: '100%', borderRadius: '3px', opacity: 0.6 }"
                  />
                </div>
                <span class="text-caption text-grey-6 q-ml-sm" style="white-space: nowrap;">{{ task.estimated_hours }}h</span>
              </div>
            </div>
            <div class="row q-gutter-md q-mt-md">
              <div class="row items-center"><div style="width:14px;height:14px;border-radius:3px;background:#C62828;" class="q-mr-xs" /><span class="text-caption">{{ t('shutdown.criticalPath') }}</span></div>
              <div class="row items-center"><div style="width:14px;height:14px;border-radius:3px;background:#1565C0;" class="q-mr-xs" /><span class="text-caption">{{ t('shutdown.normalTask') }}</span></div>
            </div>
          </q-tab-panel>

          <!-- Readiness -->
          <q-tab-panel name="readiness">
            <div class="text-subtitle2 text-weight-bold q-mb-md">{{ t('shutdown.readiness') }}</div>
            <div v-if="readiness" class="q-gutter-y-sm">
              <q-banner
                :class="readiness.overall_ready ? 'bg-green-1' : 'bg-red-1'"
                class="q-mb-md" rounded
              >
                <template #avatar>
                  <q-icon :name="readiness.overall_ready ? 'check_circle' : 'warning'" :color="readiness.overall_ready ? 'positive' : 'negative'" />
                </template>
                {{ readiness.overall_ready ? t('shutdown.readyToStart') : t('shutdown.notReady') }}
              </q-banner>

              <q-list separator>
                <q-item v-for="cat in readiness.categories" :key="cat.name" style="min-height: 48px;">
                  <q-item-section avatar>
                    <q-icon
                      :name="cat.ready ? 'check_circle' : 'cancel'"
                      :color="cat.ready ? 'positive' : 'negative'"
                    />
                  </q-item-section>
                  <q-item-section>
                    <q-item-label>{{ cat.label }}</q-item-label>
                    <q-item-label caption>{{ cat.detail }}</q-item-label>
                  </q-item-section>
                </q-item>
              </q-list>
            </div>
          </q-tab-panel>

          <!-- Resources -->
          <q-tab-panel name="resources">
            <q-list separator>
              <q-item v-for="res in sd.resources ?? []" :key="res.id" style="min-height: 48px;">
                <q-item-section avatar>
                  <q-icon
                    :name="res.confirmed ? 'check_circle' : 'schedule'"
                    :color="res.confirmed ? 'positive' : 'warning'"
                  />
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ res.description }}</q-item-label>
                  <q-item-label caption>
                    {{ res.resource_type }}
                    <span v-if="res.provider_name"> | {{ res.provider_name }}</span>
                    | {{ formatDateTime(res.required_from) }} → {{ formatDateTime(res.required_until) }}
                  </q-item-label>
                </q-item-section>
                <q-item-section side>
                  <span v-if="res.cost_estimate" class="text-weight-bold">{{ formatCurrency(res.cost_estimate) }}</span>
                </q-item-section>
              </q-item>
            </q-list>
          </q-tab-panel>

          <!-- Equipment -->
          <q-tab-panel name="equipment">
            <q-list separator>
              <q-item
                v-for="eq in sd.equipment_list ?? []" :key="eq.id"
                clickable @click="router.push({ name: 'equipment-detail', params: { id: eq.id } })"
              >
                <q-item-section>
                  <q-item-label>{{ eq.code }} — {{ eq.name }}</q-item-label>
                </q-item-section>
              </q-item>
            </q-list>
          </q-tab-panel>
        </q-tab-panels>
      </q-card>
    </template>
  </div>
</template>
