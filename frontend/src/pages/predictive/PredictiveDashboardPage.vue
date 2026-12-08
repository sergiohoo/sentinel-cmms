<script setup lang="ts">
import predictiveApi from '@/api/predictive'
import type {
    PredictiveAlert,
    PredictiveDashboardData,
    PredictiveRouteSummary,
} from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { useHistoryStore } from '@/stores/history'

type PredictiveDashboardTab = 'health' | 'alerts' | 'routes' | 'executions'

const { t, locale, te } = useI18n()
const $q = useQuasar()
const router = useRouter()
const historyStore = useHistoryStore()
const loading = ref(true)
const healthData = ref<PredictiveDashboardData>({ techniques: [], equipment: [] })
const alerts = ref<PredictiveAlert[]>([])
const routes = ref<PredictiveRouteSummary[]>([])
const tab = ref<PredictiveDashboardTab>('health')

const conditionColors: Record<string, string> = {
  NORMAL: '#2E7D32',
  WARNING: '#F57F17',
  ALERT: '#E65100',
  CRITICAL: '#C62828',
}

function getConditionColor(value?: string | null): string {
  return conditionColors[value ?? ''] || '#E0E0E0'
}

async function loadDashboard(): Promise<void> {
  loading.value = true

  try {
    const [healthResp, alertsResp, routesResp] = await Promise.all([
      predictiveApi.dashboard(),
      predictiveApi.alerts(),
      predictiveApi.listRoutes(),
      historyStore.fetchRouteExecutions({ page: 1 }),
    ])

    healthData.value = healthResp.data
    alerts.value = alertsResp.data
    routes.value = Array.isArray(routesResp.data) ? routesResp.data : routesResp.data.results ?? []
  } catch {
    healthData.value = { techniques: [], equipment: [] }
    alerts.value = []
    routes.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

function formatDateTime(value?: string | null): string {
  if (!value) return '—'
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleString(localeCode)
}

const executionStatusColors: Record<string, string> = {
  COMPLETED: 'positive',
  IN_PROGRESS: 'primary',
  PARTIAL: 'warning',
}

onMounted(() => {
  void loadDashboard()
})

const alertCount = computed(() => alerts.value.length)
const criticalCount = computed(() => alerts.value.filter((alert) => alert.condition === 'CRITICAL').length)

function formatDate(value?: string | null): string {
  if (!value) return ''

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleDateString(localeCode)
}

function conditionLabel(value?: string | null): string {
  if (!value) return t('common.noData')

  const key = `predictive.conditions.${value}`
  return te(key) ? t(key) : value
}
</script>

<template>
  <div>
    <div class="text-h4 text-weight-bold q-mb-lg">{{ t('predictive.title') }}</div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else>
      <!-- Alert summary -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h3 text-weight-bold" :class="criticalCount > 0 ? 'text-negative' : 'text-positive'">{{ criticalCount }}</div>
              <div class="text-body2 text-grey-7">{{ t('predictive.criticalAlerts') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h3 text-weight-bold text-warning">{{ alertCount }}</div>
              <div class="text-body2 text-grey-7">{{ t('predictive.totalAlerts') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h3 text-weight-bold text-primary">{{ healthData.equipment.length }}</div>
              <div class="text-body2 text-grey-7">{{ t('predictive.monitoredEquipment') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 120px;">
              <div class="text-h3 text-weight-bold text-primary">{{ routes.length }}</div>
              <div class="text-body2 text-grey-7">{{ t('predictive.routes') }}</div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <q-tabs v-model="tab" class="text-grey-7 q-mb-md" active-color="primary" indicator-color="primary" align="left">
        <q-tab name="health" icon="monitor_heart" :label="t('predictive.healthMatrix')" />
        <q-tab name="alerts" icon="warning">
          <template #default>
            {{ t('predictive.alerts') }}
            <q-badge v-if="alertCount" color="negative" floating>{{ alertCount }}</q-badge>
          </template>
        </q-tab>
        <q-tab name="routes" icon="route" :label="t('predictive.routes')" />
        <q-tab name="executions" icon="history" :label="t('predictive.executions.title')" />
      </q-tabs>

      <!-- Health Matrix / Heatmap -->
      <template v-if="tab === 'health'">
        <q-card>
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('predictive.healthMatrix') }}</div>
            <div style="overflow-x: auto;">
              <table class="health-table">
                <thead>
                  <tr>
                    <th style="text-align: left; min-width: 200px;">{{ t('equipment.title') }}</th>
                    <th v-for="tech in healthData.techniques" :key="tech.code" style="text-align: center; min-width: 80px;">
                      {{ tech.code }}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="eq in healthData.equipment" :key="eq.equipment_id"
                    class="cursor-pointer"
                    @click="router.push({ name: 'predictive-trends', params: { equipmentId: eq.equipment_id } })"
                  >
                    <td>
                      <span class="text-weight-medium">{{ eq.equipment_code }}</span>
                      <span class="text-caption text-grey-7 q-ml-sm">{{ eq.equipment_name }}</span>
                    </td>
                    <td v-for="tech in healthData.techniques" :key="tech.code" style="text-align: center;">
                      <div
                        v-if="eq.techniques[tech.code]"
                        class="health-cell"
                        :style="{ backgroundColor: getConditionColor(eq.techniques[tech.code]) }"
                        :title="eq.techniques[tech.code]"
                      />
                      <div v-else class="health-cell" :style="{ backgroundColor: getConditionColor(null) }" :title="t('common.noData')" />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="row q-gutter-md q-mt-md">
              <div v-for="(color, label) in { NORMAL: '#2E7D32', WARNING: '#F57F17', ALERT: '#E65100', CRITICAL: '#C62828' }" :key="label" class="row items-center">
                <div class="health-cell-legend" :style="{ backgroundColor: color }" />
                <span class="text-caption q-ml-xs">{{ conditionLabel(label) }}</span>
              </div>
            </div>
          </q-card-section>
        </q-card>
      </template>

      <!-- Alerts Tab -->
      <template v-if="tab === 'alerts'">
        <q-card>
          <q-list separator>
            <q-item v-for="alert in alerts" :key="alert.id" style="min-height: 48px;">
              <q-item-section avatar>
                <q-icon
                  :name="alert.condition === 'CRITICAL' ? 'error' : 'warning'"
                  :color="alert.condition === 'CRITICAL' ? 'negative' : 'warning'"
                />
              </q-item-section>
              <q-item-section>
                <q-item-label>
                  {{ alert.point_code }} — {{ alert.point_name }}
                </q-item-label>
                <q-item-label caption>
                  {{ alert.equipment_code }} | {{ alert.value }} {{ alert.unit }} |
                  {{ formatDate(alert.reading_date) }}
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <div class="column items-end q-gutter-y-xs">
                  <q-badge :color="alert.condition === 'CRITICAL' ? 'negative' : alert.condition === 'WARNING' ? 'warning' : 'deep-orange'" :label="conditionLabel(alert.condition)" />
                  <span v-if="alert.wo_number" class="text-caption text-primary">{{ alert.wo_number }}</span>
                </div>
              </q-item-section>
            </q-item>
            <q-item v-if="!alerts.length">
              <q-item-section class="text-grey-5 text-center q-pa-lg">{{ t('common.noData') }}</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </template>

      <!-- Routes Tab -->
      <template v-if="tab === 'routes'">
        <div class="row q-col-gutter-md">
          <div v-for="r in routes" :key="r.id" class="col-12 col-sm-6 col-md-4">
            <q-card>
              <q-card-section>
                <div class="text-subtitle1 text-weight-bold">{{ r.code }}</div>
                <div class="text-body2">{{ r.name }}</div>
                <div class="text-caption text-grey-7 q-mt-xs">
                  {{ r.technique_name }} | {{ r.division_name }} | {{ r.point_count }} {{ t('predictive.points') }} | {{ t('predictive.every') }} {{ r.frequency_days }}d
                </div>
                <div v-if="r.assigned_to_name" class="text-caption text-grey-6 q-mt-xs">
                  {{ t('workOrder.assignedTo') }}: {{ r.assigned_to_name }}
                </div>
              </q-card-section>
              <q-card-actions>
                <q-btn flat color="primary" :label="t('common.details')" @click="router.push({ name: 'predictive-route', params: { id: r.id } })" />
              </q-card-actions>
            </q-card>
          </div>
        </div>
      </template>

      <!-- Route executions (Stage 8) -->
      <template v-if="tab === 'executions'">
        <q-card>
          <q-card-section class="row items-center">
            <div class="text-subtitle1 text-weight-bold">{{ t('predictive.executions.title') }}</div>
            <q-space />
            <div class="text-caption text-grey-7">
              {{ historyStore.totalRouteExecutions }} {{ t('predictive.executions.totalSuffix') }}
            </div>
          </q-card-section>
          <q-separator />
          <q-list separator>
            <q-item
              v-for="exe in historyStore.routeExecutions.slice(0, 10)"
              :key="exe.id"
              clickable
              @click="router.push({ name: 'predictive-route', params: { id: exe.route } })"
            >
              <q-item-section avatar>
                <q-icon name="route" color="primary" />
              </q-item-section>
              <q-item-section>
                <q-item-label class="text-weight-medium">{{ exe.route_code }} – {{ exe.route_name }}</q-item-label>
                <q-item-label caption>
                  {{ formatDateTime(exe.started_at) }}
                  <span v-if="exe.executed_by_name"> · {{ exe.executed_by_name }}</span>
                  <span v-if="exe.division_name"> · {{ exe.division_name }}</span>
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <div class="column items-end q-gutter-xs">
                  <q-badge :color="executionStatusColors[exe.status] || 'grey-7'">
                    {{ exe.status }}
                  </q-badge>
                  <div class="text-caption text-grey-7">
                    {{ exe.points_measured }}/{{ exe.points_total }} {{ t('predictive.points') }}
                  </div>
                </div>
              </q-item-section>
            </q-item>
            <q-item v-if="!historyStore.routeExecutions.length">
              <q-item-section class="text-grey-6">{{ t('predictive.executions.empty') }}</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </template>
    </template>
  </div>
</template>

<style scoped>
.health-table {
  width: 100%;
  border-collapse: collapse;
}
.health-table th, .health-table td {
  padding: 8px 12px;
  border-bottom: 1px solid #E0E0E0;
}
.health-table tr:hover {
  background-color: #F5F5F5;
}
.health-cell {
  width: 28px;
  height: 28px;
  border-radius: 4px;
  display: inline-block;
}
.health-cell-legend {
  width: 16px;
  height: 16px;
  border-radius: 3px;
}
</style>
