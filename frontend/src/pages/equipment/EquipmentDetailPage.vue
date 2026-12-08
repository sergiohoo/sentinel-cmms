<script setup lang="ts">
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import QRCode from 'qrcode'

import equipmentApi from '@/api/equipment'
import KPIGauge from '@/components/common/KPIGauge.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import WorkOrderCard from '@/components/workorders/WorkOrderCard.vue'
import EquipmentDocumentsTab from '@/pages/equipment/EquipmentDocumentsTab.vue'
import EquipmentPredictiveTab from '@/pages/equipment/EquipmentPredictiveTab.vue'
import EquipmentScadaTab from '@/pages/equipment/EquipmentScadaTab.vue'
import { useAuthStore } from '@/stores/auth'
import type { EquipmentDetail, EquipmentKpis, PaginatedResponse, WorkOrder } from '@/types/domain'

import { computed, watch } from 'vue'

const { t, locale } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const canEdit = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'].includes(authStore.userRole || ''),
)
const canEditThresholds = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER'].includes(authStore.userRole || ''),
)
const canManageDocuments = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER'].includes(authStore.userRole || ''),
)
const loading = ref(true)
const eq = ref<EquipmentDetail | null>(null)
const qrDataUrl = ref<string>('')

watch(eq, async value => {
  if (value?.qr_code) {
    try {
      qrDataUrl.value = await QRCode.toDataURL(value.qr_code, { width: 320, margin: 2 })
    } catch {
      qrDataUrl.value = ''
    }
  } else {
    qrDataUrl.value = ''
  }
}, { immediate: false })

function printQr() {
  if (!eq.value || !qrDataUrl.value) return
  const win = window.open('', '_blank', 'width=420,height=520')
  if (!win) return
  win.document.write(`
    <html><head><title>QR ${eq.value.code}</title>
    <style>
      body { font-family: sans-serif; text-align: center; padding: 24px; }
      img { width: 320px; height: 320px; }
      .code { font-size: 24px; font-weight: bold; margin-top: 12px; }
      .name { font-size: 14px; color: #555; }
    </style></head><body>
      <img src="${qrDataUrl.value}" />
      <div class="code">${eq.value.code}</div>
      <div class="name">${eq.value.name ?? ''}</div>
      <script>window.onload = () => { window.print(); }<\/script>
    </body></html>
  `)
  win.document.close()
}
const kpis = ref<EquipmentKpis | null>(null)
const history = ref<WorkOrder[]>([])
const tab = ref('info')

function formatShortDate(value?: string | null) {
  if (!value) return '—'
  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(value).toLocaleDateString(localeCode)
}

async function loadData() {
  loading.value = true
  try {
    const [eqResp, kpiResp, histResp] = await Promise.all([
      equipmentApi.get(String(route.params.id)),
      equipmentApi.kpis(String(route.params.id)),
      equipmentApi.history(String(route.params.id)),
    ])
    eq.value = eqResp.data
    kpis.value = kpiResp.data

    const historyPayload = histResp.data as WorkOrder[] | PaginatedResponse<WorkOrder>
    history.value = Array.isArray(historyPayload) ? historyPayload : historyPayload.results || []
  } catch (error) {
    $q.notify({ type: 'negative', message: t('equipment.loadError') })
    console.error('Failed to load equipment detail', error)
  } finally {
    loading.value = false
  }
}

onMounted(loadData)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" />
      <q-space />
      <q-btn
        v-if="eq && qrDataUrl"
        flat color="secondary" icon="qr_code_2" label="Imprimir QR" no-caps class="q-mr-sm"
        @click="printQr"
      />
      <q-btn
        v-if="canEdit && eq"
        color="primary"
        icon="edit"
        label="Editar"
        no-caps
        :to="{ name: 'equipment-edit', params: { id: eq.id } }"
      />
    </div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="eq">
      <!-- Header -->
      <div class="row items-start q-mb-lg q-col-gutter-md">
        <div class="col-12 col-md-8">
          <q-card>
            <q-card-section>
              <div class="row items-center q-gutter-x-md q-mb-sm">
                <span class="text-h5 text-weight-bold">{{ eq.code }}</span>
                <StatusBadge :status="eq.status" type="equipment" />
                <StatusBadge :status="eq.criticality" type="equipment" />
              </div>
              <div class="text-h6 q-mb-xs">{{ eq.name }}</div>
              <div class="text-body1 text-grey-7">
                {{ eq.brand }} {{ eq.model }}
                <span v-if="eq.serial_number"> | {{ t('equipment.serialNumber') }}: {{ eq.serial_number }}</span>
              </div>
              <div class="text-caption text-grey-6 q-mt-xs">
                {{ eq.area_name }} - {{ eq.division_name }}
                <span v-if="eq.year_manufactured"> | {{ t('equipment.year') }}: {{ eq.year_manufactured }}</span>
                <span v-if="eq.rated_power"> | {{ eq.rated_power }}</span>
                <span v-if="eq.rated_capacity"> | {{ eq.rated_capacity }}</span>
              </div>
            </q-card-section>
          </q-card>
        </div>

        <!-- KPIs -->
        <div class="col-12 col-md-4" v-if="kpis">
          <q-card>
            <q-card-section class="row justify-around">
              <KPIGauge :value="kpis.availability_pct" :label="t('kpi.availability')" unit="%" size="sm" />
              <KPIGauge :value="kpis.pm_compliance_pct" :label="t('kpi.compliance')" unit="%" size="sm" />
            </q-card-section>
            <q-separator />
            <q-card-section class="row q-gutter-x-lg text-center">
              <div class="col">
                <div class="text-subtitle1 text-weight-bold">{{ kpis.mtbf_hours }}</div>
                <div class="text-caption text-grey-6">{{ t('kpi.mtbf') }} (hrs)</div>
              </div>
              <div class="col">
                <div class="text-subtitle1 text-weight-bold">{{ kpis.mttr_hours }}</div>
                <div class="text-caption text-grey-6">{{ t('kpi.mttr') }} (hrs)</div>
              </div>
              <div class="col">
                <div class="text-subtitle1 text-weight-bold">{{ kpis.failure_count }}</div>
                <div class="text-caption text-grey-6">{{ t('equipment.failures') }}</div>
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>

      <!-- Tabs -->
      <q-card>
        <q-tabs v-model="tab" class="text-grey-7" active-color="primary" indicator-color="primary" align="left">
          <q-tab name="info" :label="t('equipment.tabs.info')" />
          <q-tab name="components" :label="`${t('equipment.tabs.components')} (${eq.components?.length || 0})`" />
          <q-tab name="meters" :label="`${t('equipment.tabs.meters')} (${eq.meters?.length || 0})`" />
          <q-tab name="predictive" :label="t('equipment.tabs.predictive')" />
          <q-tab name="scada" :label="t('equipment.tabs.scada')" />
          <q-tab name="documents" :label="t('equipment.tabs.documents')" />
          <q-tab name="history" :label="`${t('equipment.tabs.history')} (${history.length})`" />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab" animated>
          <!-- Info -->
          <q-tab-panel name="info">
            <div class="row q-col-gutter-md">
              <div class="col-6 col-md-3" v-if="eq.description">
                <div class="text-caption text-grey-6">{{ t('workOrder.description') }}</div>
                <div>{{ eq.description }}</div>
              </div>
              <div class="col-6 col-md-3" v-if="eq.operating_conditions">
                <div class="text-caption text-grey-6">{{ t('equipment.operatingConditions') }}</div>
                <div>{{ eq.operating_conditions }}</div>
              </div>
              <div class="col-6 col-md-3" v-if="eq.system_category">
                <div class="text-caption text-grey-6">{{ t('equipment.system') }}</div>
                <div>{{ eq.system_category.name }}</div>
              </div>
              <div class="col-6 col-md-3" v-if="eq.qr_code">
                <div class="text-caption text-grey-6">{{ t('equipment.qrCode') }}</div>
                <div class="row items-center q-gutter-sm">
                  <img v-if="qrDataUrl" :src="qrDataUrl" alt="QR" style="width: 72px; height: 72px;" />
                  <div>{{ eq.qr_code }}</div>
                </div>
              </div>
            </div>
          </q-tab-panel>

          <!-- Components -->
          <q-tab-panel name="components">
            <q-list separator>
              <q-item v-for="comp in eq.components || []" :key="comp.id">
                <q-item-section>
                  <q-item-label>{{ comp.code }} - {{ comp.name }}</q-item-label>
                  <q-item-label caption v-if="comp.part_number">{{ t('inventory.partNumber') }}: {{ comp.part_number }}</q-item-label>
                </q-item-section>
              </q-item>
              <q-item v-if="!eq.components?.length">
                <q-item-section class="text-grey-5">{{ t('common.noComponents') }}</q-item-section>
              </q-item>
            </q-list>
          </q-tab-panel>

          <!-- Meters -->
          <q-tab-panel name="meters">
            <q-list separator>
              <q-item v-for="meter in eq.meters || []" :key="meter.id">
                <q-item-section avatar>
                  <q-icon name="speed" color="primary" />
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ meter.name }}</q-item-label>
                  <q-item-label caption v-if="meter.last_reading_date">
                    {{ t('equipment.lastReading') }}: {{ formatShortDate(meter.last_reading_date) }}
                  </q-item-label>
                </q-item-section>
                <q-item-section side>
                  <span class="text-h6 text-weight-bold text-primary">
                    {{ meter.current_reading }} {{ meter.unit }}
                  </span>
                </q-item-section>
              </q-item>
              <q-item v-if="!eq.meters?.length">
                <q-item-section class="text-grey-5">{{ t('common.noMeters') }}</q-item-section>
              </q-item>
            </q-list>
          </q-tab-panel>

          <!-- Predictive -->
          <q-tab-panel name="predictive">
            <EquipmentPredictiveTab :equipment-id="eq.id" :can-edit="canEditThresholds" />
          </q-tab-panel>

          <!-- SCADA -->
          <q-tab-panel name="scada">
            <EquipmentScadaTab :equipment-id="eq.id" :can-edit="canEditThresholds" />
          </q-tab-panel>

          <!-- Documents -->
          <q-tab-panel name="documents">
            <EquipmentDocumentsTab :equipment-id="eq.id" :can-edit="canManageDocuments" />
          </q-tab-panel>

          <!-- History -->
          <q-tab-panel name="history">
            <div class="column q-gutter-y-sm">
              <WorkOrderCard v-for="wo in history" :key="wo.id" :work-order="wo" compact />
              <div v-if="!history.length" class="text-grey-5 text-center q-pa-lg">
                {{ t('common.noHistory') }}
              </div>
            </div>
          </q-tab-panel>
        </q-tab-panels>
      </q-card>
    </template>
  </div>
</template>
