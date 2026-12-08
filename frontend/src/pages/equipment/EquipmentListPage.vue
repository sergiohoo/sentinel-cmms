<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import StatusBadge from '@/components/common/StatusBadge.vue'
import EquipmentCard from '@/components/equipment/EquipmentCard.vue'
import { useAuthStore } from '@/stores/auth'
import { useEquipmentStore } from '@/stores/equipment'
import type { Equipment } from '@/types/domain'

const { t } = useI18n()
const $q = useQuasar()
const store = useEquipmentStore()
const authStore = useAuthStore()
const canCreate = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR'].includes(authStore.userRole || ''),
)
const search = ref('')
const statusFilter = ref<string | null>(null)
const criticalityFilter = ref<string | null>(null)
const viewMode = ref<'cards' | 'table'>('cards')

const statusOptions = computed(() => [
  { label: t('common.all'), value: null },
  { label: t('equipment.OPERATIONAL'), value: 'OPERATIONAL' },
  { label: t('equipment.DEGRADED'), value: 'DEGRADED' },
  { label: t('equipment.OUT_OF_SERVICE'), value: 'OUT_OF_SERVICE' },
])

const criticalityOptions = computed(() => [
  { label: t('common.all'), value: null },
  { label: t('equipment.A_CRITICAL'), value: 'A_CRITICAL' },
  { label: t('equipment.B_IMPORTANT'), value: 'B_IMPORTANT' },
  { label: t('equipment.C_GENERAL'), value: 'C_GENERAL' },
])

const columns = computed<QTableColumn<Equipment>[]>(() => [
  { name: 'code', label: t('equipment.code'), field: 'code', sortable: true, align: 'left' },
  { name: 'name', label: t('equipment.name'), field: 'name', sortable: true, align: 'left' },
  {
    name: 'brand',
    label: t('equipment.brand'),
    field: (row: Equipment) => [row.brand, row.model].filter(Boolean).join(' ') || '—',
    align: 'left',
  },
  { name: 'area', label: t('equipment.area'), field: 'area_name', align: 'left' },
  { name: 'status', label: t('equipment.status'), field: 'status', align: 'center' },
  { name: 'criticality', label: t('equipment.criticality'), field: 'criticality', align: 'center' },
])

async function loadData() {
  const params: Record<string, string> = {}
  if (search.value) params.search = search.value
  if (statusFilter.value) params.status = statusFilter.value
  if (criticalityFilter.value) params.criticality = criticalityFilter.value

  try {
    await store.fetchList(params)
  } catch (error) {
    $q.notify({ type: 'negative', message: t('equipment.loadError') })
    console.error('Failed to load equipment list', error)
  }
}

onMounted(loadData)
</script>

<template>
  <div>
    <div class="row items-center q-mb-lg q-gutter-sm">
      <div class="text-h4 text-weight-bold">{{ t('equipment.title') }}</div>
      <q-space />
      <q-btn
        v-if="canCreate"
        color="primary"
        icon="add"
        label="Nuevo equipo"
        no-caps
        :to="{ name: 'equipment-new' }"
      />
      <q-btn-toggle
        v-model="viewMode"
        flat
        dense
        :options="[
          { value: 'cards', icon: 'grid_view' },
          { value: 'table', icon: 'view_list' },
        ]"
        toggle-color="primary"
      />
    </div>

    <!-- Filters -->
    <q-card class="q-mb-md">
      <q-card-section class="row q-col-gutter-md items-end">
        <div class="col-12 col-sm-4">
          <q-input
            v-model="search"
            :label="t('common.search')"
            dense outlined
            debounce="400"
            @update:model-value="loadData"
          >
            <template #prepend><q-icon name="search" /></template>
          </q-input>
        </div>
        <div class="col-6 col-sm-3">
          <q-select
            v-model="statusFilter"
            :options="statusOptions"
            :label="t('equipment.status')"
            dense outlined emit-value map-options
            @update:model-value="loadData"
          />
        </div>
        <div class="col-6 col-sm-3">
          <q-select
            v-model="criticalityFilter"
            :options="criticalityOptions"
            :label="t('equipment.criticality')"
            dense outlined emit-value map-options
            @update:model-value="loadData"
          />
        </div>
      </q-card-section>
    </q-card>

    <!-- Loading -->
    <div v-if="store.loading" class="flex flex-center q-pa-xl">
      <q-spinner-orbit color="primary" size="40px" />
    </div>

    <!-- Cards view -->
    <div v-else-if="viewMode === 'cards'" class="row q-col-gutter-md">
      <div v-for="eq in store.items" :key="eq.id" class="col-12 col-sm-6 col-md-4 col-lg-3">
        <EquipmentCard :equipment="eq" />
      </div>
      <div v-if="!store.items.length" class="col-12 text-center text-grey-5 q-pa-xl">
        {{ t('common.noData') }}
      </div>
    </div>

    <!-- Table view -->
    <q-table
      v-else
      :rows="store.items"
      :columns="columns"
      row-key="id"
      flat bordered
      :rows-per-page-options="[25, 50]"
      @row-click="(evt, row) => $router.push({ name: 'equipment-detail', params: { id: row.id } })"
      class="cursor-pointer"
    >
      <template #body-cell-status="props">
        <q-td :props="props">
          <StatusBadge :status="props.value" type="equipment" size="sm" />
        </q-td>
      </template>
      <template #body-cell-criticality="props">
        <q-td :props="props">
          <StatusBadge :status="props.value" type="equipment" size="sm" />
        </q-td>
      </template>
    </q-table>

    <div class="text-caption text-grey-6 q-mt-sm">
      {{ t('equipment.itemsCount', { count: store.total }) }}
    </div>
  </div>
</template>
