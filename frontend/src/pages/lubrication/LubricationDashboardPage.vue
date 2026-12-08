<script setup lang="ts">
import lubricationApi from '@/api/lubrication'
import KPIGauge from '@/components/common/KPIGauge.vue'
import { useAuthStore } from '@/stores/auth'
import type {
    LubricationComplianceData,
    LubricationOverduePoint,
    LubricationRouteSummary,
    OilSample,
} from '@/types/domain'
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

type LubricationDashboardTab = 'overview' | 'overdue' | 'oil'

const { t, locale, te } = useI18n()
const $q = useQuasar()
const router = useRouter()
const authStore = useAuthStore()
const canEdit = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'].includes(authStore.userRole || ''),
)
const loading = ref(true)
const compliance = ref<LubricationComplianceData | null>(null)
const overdue = ref<LubricationOverduePoint[]>([])
const routes = ref<LubricationRouteSummary[]>([])
const oilAlerts = ref<OilSample[]>([])
const oilSamples = ref<OilSample[]>([])
const tab = ref<LubricationDashboardTab>('overview')

const conditionColors: Record<string, string> = {
  NORMAL: 'positive',
  WATCH: 'info',
  ALERT: 'warning',
  CRITICAL: 'negative',
}

function formatDate(value?: string | null): string {
  if (!value) return ''

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleDateString(localeCode)
}

function frequencyLabel(value?: string | null): string {
  if (!value) return t('common.noData')

  const key = `lubrication.frequency.${value}`
  return te(key) ? t(key) : value
}

function conditionLabel(value?: string | null): string {
  if (!value) return t('common.noData')

  const key = `predictive.conditions.${value}`
  return te(key) ? t(key) : value
}

async function loadDashboard(): Promise<void> {
  loading.value = true

  try {
    const [compResp, overdueResp, routesResp, alertsResp, samplesResp] = await Promise.all([
      lubricationApi.compliance(),
      lubricationApi.overdue(),
      lubricationApi.listRoutes(),
      lubricationApi.oilAlerts(),
      lubricationApi.listOilAnalysis(),
    ])

    compliance.value = compResp.data
    overdue.value = overdueResp.data
    routes.value = Array.isArray(routesResp.data) ? routesResp.data : routesResp.data.results ?? []
    oilAlerts.value = alertsResp.data

    const sampleList = Array.isArray(samplesResp.data) ? samplesResp.data : samplesResp.data.results ?? []
    oilSamples.value = sampleList.slice(0, 20)
  } catch {
    compliance.value = null
    overdue.value = []
    routes.value = []
    oilAlerts.value = []
    oilSamples.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadDashboard()
})

const oilSampleColumns = computed<QTableColumn<OilSample>[]>(() => [
  { name: 'number', label: t('lubrication.sampleNumber'), field: 'sample_number', align: 'left' },
  { name: 'equipment', label: t('equipment.title'), field: 'equipment_code', align: 'left' },
  { name: 'point', label: t('lubrication.point'), field: 'point_name', align: 'left' },
  {
    name: 'date',
    label: t('common.date'),
    field: 'sampled_at',
    align: 'center',
    format: (value) => formatDate(typeof value === 'string' ? value : null),
  },
  { name: 'condition', label: t('common.status'), field: 'overall_condition', align: 'center' },
])

const compliancePct = computed(() => Number(compliance.value?.compliance_pct ?? 0))
</script>

<template>
  <div>
    <div class="row items-center q-mb-lg q-gutter-sm">
      <div class="text-h4 text-weight-bold">{{ t('lubrication.title') }}</div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary" icon="add" label="Nuevo punto" no-caps
        :to="{ name: 'lubrication-point-new' }"
      />
      <q-btn
        v-if="canEdit"
        color="secondary" icon="route" label="Constructor de rutas" no-caps
        :to="{ name: 'lubrication-route-builder' }"
      />
      <q-btn
        v-if="canEdit"
        color="purple" icon="water_drop" label="Catálogo lubricantes" no-caps
        :to="{ name: 'lubricant-catalog' }"
      />
    </div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else>
      <!-- KPIs -->
      <div class="row q-col-gutter-md q-mb-lg">
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="flex flex-center">
              <KPIGauge
                :value="compliancePct"
                :label="t('lubrication.compliance')"
                unit="%"
              />
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 140px;">
              <div class="text-h3 text-weight-bold" :class="overdue.length > 0 ? 'text-negative' : 'text-positive'">
                {{ overdue.length }}
              </div>
              <div class="text-body2 text-grey-7">{{ t('lubrication.overduePoints') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 140px;">
              <div class="text-h3 text-weight-bold text-primary">{{ compliance?.total_points || 0 }}</div>
              <div class="text-body2 text-grey-7">{{ t('lubrication.totalPoints') }}</div>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-6 col-sm-3">
          <q-card class="fit">
            <q-card-section class="column items-center justify-center" style="min-height: 140px;">
              <div class="text-h3 text-weight-bold" :class="oilAlerts.length > 0 ? 'text-warning' : 'text-positive'">
                {{ oilAlerts.length }}
              </div>
              <div class="text-body2 text-grey-7">{{ t('lubrication.oilAlerts') }}</div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <q-tabs v-model="tab" class="text-grey-7 q-mb-md" active-color="primary" indicator-color="primary" align="left">
        <q-tab name="overview" icon="route" :label="t('lubrication.routes')" />
        <q-tab name="overdue" icon="warning" :label="`${t('lubrication.overduePoints')} (${overdue.length})`" />
        <q-tab name="oil" icon="science" :label="t('lubrication.oilAnalysis')" />
      </q-tabs>

      <!-- Routes Tab -->
      <template v-if="tab === 'overview'">
        <div class="row q-col-gutter-md">
          <div v-for="r in routes" :key="r.id" class="col-12 col-sm-6 col-md-4">
            <q-card clickable @click="router.push({ name: 'lubrication-route', params: { id: r.id } })" class="cursor-pointer">
              <q-card-section>
                <div class="text-subtitle1 text-weight-bold">{{ r.code }}</div>
                <div class="text-body2">{{ r.name }}</div>
                <div class="text-caption text-grey-7 q-mt-xs">
                  {{ r.division_name }} | {{ r.point_count }} {{ t('lubrication.points') }} | ~{{ r.estimated_duration_minutes }} min
                </div>
              </q-card-section>
              <q-card-section class="q-pt-none">
                <q-badge :color="r.frequency_type === 'DAILY' ? 'positive' : r.frequency_type === 'WEEKLY' ? 'primary' : 'warning'">
                  {{ frequencyLabel(r.frequency_type) }}
                </q-badge>
              </q-card-section>
            </q-card>
          </div>
        </div>
      </template>

      <!-- Overdue Tab -->
      <template v-if="tab === 'overdue'">
        <q-card>
          <q-list separator>
            <q-item v-for="pt in overdue" :key="pt.point_id" style="min-height: 48px;">
              <q-item-section avatar>
                <q-icon name="warning" color="negative" />
              </q-item-section>
              <q-item-section>
                <q-item-label>{{ pt.point_code }} — {{ pt.point_name }}</q-item-label>
                <q-item-label caption>
                  {{ pt.equipment_code }} — {{ pt.equipment_name }} | {{ pt.lubricant_name }}
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <div class="column items-end">
                  <span class="text-negative text-weight-bold">{{ pt.days_overdue }}d {{ t('lubrication.overdue') }}</span>
                  <span class="text-caption text-grey-6" v-if="pt.last_execution">
                    {{ formatDate(pt.last_execution) }}
                  </span>
                  <span class="text-caption text-grey-6" v-else>{{ t('lubrication.neverExecuted') }}</span>
                </div>
              </q-item-section>
            </q-item>
            <q-item v-if="!overdue.length">
              <q-item-section class="text-grey-5 text-center">{{ t('common.noData') }}</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </template>

      <!-- Oil Analysis Tab -->
      <template v-if="tab === 'oil'">
        <!-- Alerts first -->
        <q-card v-if="oilAlerts.length" class="q-mb-md">
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('lubrication.oilAlerts') }}</div>
            <q-list separator dense>
              <q-item v-for="s in oilAlerts" :key="s.id" clickable @click="router.push({ name: 'oil-analysis-detail', params: { id: s.id } })">
                <q-item-section avatar>
                  <q-icon name="science" :color="conditionColors[s.overall_condition]" />
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ s.sample_number }} — {{ s.equipment_code }}</q-item-label>
                  <q-item-label caption>{{ s.point_name }}</q-item-label>
                </q-item-section>
                <q-item-section side>
                  <q-badge :color="conditionColors[s.overall_condition]" :label="conditionLabel(s.overall_condition)" />
                </q-item-section>
              </q-item>
            </q-list>
          </q-card-section>
        </q-card>

        <!-- Recent samples -->
        <q-card>
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold q-mb-sm">{{ t('lubrication.recentSamples') }}</div>
            <q-table
              :rows="oilSamples"
              :columns="oilSampleColumns"
              row-key="id" flat bordered dense hide-bottom :rows-per-page-options="[0]"
            >
              <template #body-cell-condition="props">
                <q-td :props="props">
                  <q-badge v-if="props.value" :color="conditionColors[props.value]" :label="conditionLabel(props.value)" />
                  <span v-else class="text-grey-5">—</span>
                </q-td>
              </template>
            </q-table>
          </q-card-section>
        </q-card>
      </template>
    </template>
  </div>
</template>
