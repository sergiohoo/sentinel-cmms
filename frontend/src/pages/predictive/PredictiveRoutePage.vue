<script setup lang="ts">
import predictiveApi from '@/api/predictive'
import type { PredictiveRouteDetail } from '@/types/domain'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

const { t } = useI18n()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const routeData = ref<PredictiveRouteDetail | null>(null)

const conditionColors: Record<string, string> = {
  NORMAL: 'positive',
  WARNING: 'warning',
  ALERT: 'deep-orange',
  CRITICAL: 'negative',
}

async function loadRoute(): Promise<void> {
  loading.value = true

  try {
    const routeId = String(route.params.id ?? '')
    if (!routeId) {
      routeData.value = null
      return
    }

    const { data } = await predictiveApi.getRoute(routeId)
    routeData.value = data
  } catch {
    routeData.value = null
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadRoute()
})
</script>

<template>
  <div>
    <q-btn flat icon="arrow_back" :label="t('common.back')" @click="router.back()" class="q-mb-md" />

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <template v-else-if="routeData">
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-h6 text-weight-bold">{{ routeData.code }} — {{ routeData.name }}</div>
          <div class="text-body2 text-grey-7">
            {{ routeData.technique?.name }} | {{ routeData.division_name }} |
            {{ routeData.route_points?.length }} {{ t('predictive.points') }} |
            ~{{ routeData.estimated_duration_minutes }} {{ t('common.minutesShort') }} | {{ t('predictive.every') }} {{ routeData.frequency_days }}d
          </div>
          <div v-if="routeData.assigned_to_name" class="text-caption text-grey-6 q-mt-xs">
            {{ t('workOrder.assignedTo') }}: {{ routeData.assigned_to_name }}
          </div>
        </q-card-section>
      </q-card>

      <!-- Points -->
      <div class="column q-gutter-y-sm">
        <q-card v-for="rp in routeData.route_points ?? []" :key="rp.id">
          <q-card-section class="row items-center">
            <q-avatar size="32px" color="primary" text-color="white" class="q-mr-md">
              {{ rp.order }}
            </q-avatar>
            <div class="col">
              <div class="text-subtitle2 text-weight-medium">{{ rp.point.code }} — {{ rp.point.name }}</div>
              <div class="text-caption text-grey-7">
                {{ rp.point.equipment_code }} | {{ rp.point.parameter }} ({{ rp.point.unit }})
                <span v-if="rp.point.direction"> | {{ rp.point.direction }}</span>
              </div>
              <div v-if="rp.point.alarm_type === 'RANGE'" class="text-caption text-grey-6">
                {{ t('predictive.conditions.CRITICAL') }}: ≤{{ rp.point.critical_low ?? '—' }} / ≥{{ rp.point.critical_high ?? '—' }} |
                {{ t('predictive.conditions.WARNING') }}: ≤{{ rp.point.warning_low ?? '—' }} / ≥{{ rp.point.warning_high ?? '—' }} |
                {{ t('predictive.conditions.NORMAL') }}: {{ rp.point.normal_min ?? '—' }}–{{ rp.point.normal_max ?? '—' }}
              </div>
              <div v-else class="text-caption text-grey-6">
                {{ t('predictive.conditions.NORMAL') }}: {{ rp.point.normal_min }}–{{ rp.point.normal_max }} |
                {{ t('predictive.conditions.WARNING') }}: {{ rp.point.warning_value }} |
                {{ t('predictive.conditions.CRITICAL') }}: {{ rp.point.critical_value }}
              </div>
            </div>
            <div v-if="rp.point.latest_reading" class="column items-end">
              <span class="text-weight-bold" :class="`text-${conditionColors[rp.point.latest_reading.condition] || 'grey'}`">
                {{ rp.point.latest_reading.value }} {{ rp.point.unit }}
              </span>
              <q-badge :color="conditionColors[rp.point.latest_reading.condition] || 'grey'" :label="rp.point.latest_reading.condition" />
            </div>
          </q-card-section>
        </q-card>
      </div>
    </template>
  </div>
</template>
