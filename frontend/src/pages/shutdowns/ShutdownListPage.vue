<script setup lang="ts">
import shutdownsApi from '@/api/shutdowns'
import StatusBadge from '@/components/common/StatusBadge.vue'
import { useAuthStore } from '@/stores/auth'
import type { ShutdownSummary } from '@/types/domain'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const authStore = useAuthStore()
const canEdit = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'].includes(authStore.userRole || ''),
)
const loading = ref(true)
const shutdowns = ref<ShutdownSummary[]>([])

function formatDate(iso?: string | null): string {
  if (!iso) return ''

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(iso).toLocaleDateString(localeCode, { day: '2-digit', month: 'short', year: 'numeric' })
}

async function loadShutdowns(): Promise<void> {
  loading.value = true

  try {
    const { data } = await shutdownsApi.list()
    shutdowns.value = Array.isArray(data) ? data : data.results ?? []
  } catch {
    shutdowns.value = []
    $q.notify({ type: 'negative', message: t('common.error') })
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadShutdowns()
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-lg">
      <div class="text-h4 text-weight-bold">{{ t('shutdown.title') }}</div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary" icon="add" label="Nueva parada" no-caps
        :to="{ name: 'shutdown-new' }"
      />
    </div>

    <div v-if="loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="60px" />
    </div>

    <div v-else class="column q-gutter-y-md">
      <q-card
        v-for="sd in shutdowns" :key="sd.id"
        clickable class="cursor-pointer"
        @click="router.push({ name: 'shutdown-detail', params: { id: sd.id } })"
      >
        <q-card-section>
          <div class="row items-center q-gutter-x-sm q-mb-sm">
            <span class="text-h6 text-weight-bold">{{ sd.code }}</span>
            <StatusBadge :status="sd.status" size="sm" />
            <q-badge color="blue-grey" :label="sd.shutdown_type" />
          </div>
          <div class="text-subtitle1">{{ sd.name }}</div>
          <div class="text-caption text-grey-7 q-mt-xs">
            {{ sd.division_name }} | {{ sd.coordinator_name }} |
            {{ formatDate(sd.planned_start) }} → {{ formatDate(sd.planned_end) }} |
            {{ sd.planned_duration_hours }}h | {{ sd.equipment_count }} {{ t('equipment.title').toLowerCase() }} |
            {{ sd.estimated_man_hours }} HH
          </div>
        </q-card-section>
      </q-card>
      <div v-if="!shutdowns.length" class="text-grey-5 text-center q-pa-xl">{{ t('common.noData') }}</div>
    </div>
  </div>
</template>
