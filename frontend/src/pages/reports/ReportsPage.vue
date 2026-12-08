<script setup lang="ts">
import apiClient from '@/api/client'
import dashboardApi from '@/api/dashboard'
import type {
  ComplianceReportData,
  ComplianceReportPlan,
  CostReportData,
  CostReportLaborRow,
} from '@/types/domain'
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

type ReportTab = 'compliance' | 'costs'

const { t, locale } = useI18n()
const $q = useQuasar()
const loading = ref(true)
const complianceData = ref<ComplianceReportData>({ plans: [] })
const costData = ref<CostReportData>({ labor_by_type: [], by_equipment: [] })
const tab = ref<ReportTab>('compliance')
const periodDays = ref(90)

function getLocaleCode(): string {
  return locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
}

function formatPercent(value: number | string | null | undefined): string {
  return value != null ? `${value}%` : '—'
}

async function downloadComplianceXlsx() {
  try {
    const response = await apiClient.get('/reports/compliance/export/', {
      params: { days: periodDays.value },
      responseType: 'blob',
    })
    const url = URL.createObjectURL(response.data as Blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `compliance_${new Date().toISOString().slice(0, 10)}.xlsx`
    link.click()
    URL.revokeObjectURL(url)
  } catch {
    $q.notify({ type: 'negative', message: 'No se pudo generar el reporte.' })
  }
}

function formatCurrency(value: number | string | null | undefined): string {
  return new Intl.NumberFormat(getLocaleCode(), {
    style: 'currency',
    currency: locale.value === 'es' ? 'CLP' : locale.value === 'pt' ? 'BRL' : 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value ?? 0))
}

async function loadData(): Promise<void> {
  loading.value = true

  try {
    const [compResp, costResp] = await Promise.all([
      dashboardApi.complianceReport(periodDays.value),
      dashboardApi.costReport(365),
    ])

    complianceData.value = compResp.data
    costData.value = costResp.data
  } catch {
    complianceData.value = { plans: [] }
    costData.value = { labor_by_type: [], by_equipment: [] }
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadData()
})

const complianceColumns = computed<QTableColumn<ComplianceReportPlan>[]>(() => [
  { name: 'plan_code', label: t('reports.plan'), field: 'plan_code', align: 'left' },
  { name: 'plan_name', label: t('common.name'), field: 'plan_name', align: 'left' },
  { name: 'total', label: `${t('common.total')} ${t('workOrder.title')}`, field: 'total', align: 'center' },
  { name: 'on_time', label: t('reports.onTime'), field: 'on_time', align: 'center' },
  { name: 'late', label: t('reports.late'), field: 'late', align: 'center' },
  { name: 'pending', label: t('common.pending'), field: 'pending', align: 'center' },
  {
    name: 'compliance',
    label: t('common.compliance'),
    field: 'compliance_pct',
    align: 'center',
    format: (value) => formatPercent(value),
  },
])

const laborColumns = computed<QTableColumn<CostReportLaborRow>[]>(() => [
  { name: 'type', label: t('reports.maintenanceType'), field: 'maintenance_type', align: 'left' },
  { name: 'count', label: t('workOrder.title'), field: 'count', align: 'center' },
  {
    name: 'hours',
    label: t('reports.totalHours'),
    field: 'total_hours',
    align: 'right',
    format: (value) => Number(value || 0).toFixed(1),
  },
])
</script>

<template>
  <div>
    <div class="row items-center q-mb-lg">
      <div class="text-h4 text-weight-bold">{{ t('nav.reports') }}</div>
      <q-space />
      <q-btn
        v-if="tab === 'compliance'"
        color="secondary" icon="download" label="Exportar Excel" no-caps
        @click="downloadComplianceXlsx"
      />
    </div>

    <q-tabs v-model="tab" class="text-grey-7 q-mb-md" active-color="primary" indicator-color="primary" align="left">
      <q-tab name="compliance" icon="verified" :label="t('kpi.compliance')" />
      <q-tab name="costs" icon="payments" :label="t('reports.costs')" />
    </q-tabs>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="40px" />
    </div>

    <!-- Compliance Report -->
    <template v-else-if="tab === 'compliance'">
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-mb-md">
            <div class="text-subtitle1 text-weight-bold">{{ t('kpi.compliance') }}</div>
            <q-space />
            <q-select
              v-model="periodDays"
              :options="[
                { label: t('dashboard.periods.30'), value: 30 },
                { label: t('dashboard.periods.90'), value: 90 },
                { label: t('dashboard.periods.180'), value: 180 },
                { label: t('dashboard.periods.365'), value: 365 }
              ]"
              dense outlined emit-value map-options
              style="min-width: 120px;"
              @update:model-value="loadData"
            />
          </div>
          <q-table
            :rows="complianceData.plans" :columns="complianceColumns" row-key="plan_code"
            flat bordered hide-bottom :rows-per-page-options="[0]"
          >
            <template #body-cell-compliance="props">
              <q-td :props="props">
                <q-badge
                  v-if="props.value != null"
                  :color="props.value >= 80 ? 'positive' : props.value >= 60 ? 'warning' : 'negative'"
                  :label="`${props.value}%`"
                />
                <span v-else class="text-grey-5">—</span>
              </q-td>
            </template>
            <template #body-cell-late="props">
              <q-td :props="props">
                <span :class="props.value > 0 ? 'text-negative text-weight-bold' : ''">{{ props.value }}</span>
              </q-td>
            </template>
          </q-table>
        </q-card-section>
      </q-card>
    </template>

    <!-- Cost Report -->
    <template v-else-if="tab === 'costs'">
      <div class="row q-col-gutter-md">
        <div class="col-12 col-md-6">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('reports.laborByType') }}</div>
              <q-table
                :rows="costData.labor_by_type" :columns="laborColumns" row-key="maintenance_type"
                flat bordered hide-bottom :rows-per-page-options="[0]"
              >
                <template #body-cell-type="props">
                  <q-td :props="props">
                    {{ t('maintenance.' + props.value) }}
                  </q-td>
                </template>
              </q-table>
            </q-card-section>
          </q-card>
        </div>
        <div class="col-12 col-md-6">
          <q-card>
            <q-card-section>
              <div class="text-subtitle1 text-weight-bold q-mb-md">{{ t('reports.costByEquipmentTop10') }}</div>
              <q-list separator dense>
                <q-item v-for="eq in costData.by_equipment" :key="eq.equipment_id">
                  <q-item-section>
                    <q-item-label>{{ eq.equipment_code }}</q-item-label>
                    <q-item-label caption>{{ eq.equipment_name }}</q-item-label>
                  </q-item-section>
                  <q-item-section side>
                    <span class="text-weight-bold">{{ formatCurrency(eq.total_cost) }}</span>
                  </q-item-section>
                </q-item>
                <q-item v-if="!costData.by_equipment.length">
                  <q-item-section class="text-grey-5 text-center">{{ t('common.noCostData') }}</q-item-section>
                </q-item>
              </q-list>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </template>
  </div>
</template>
