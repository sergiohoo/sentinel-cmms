<script setup lang="ts">
import StatusBadge from '@/components/common/StatusBadge.vue'
import type { WorkOrder } from '@/types/domain'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

interface Props {
  workOrder: WorkOrder
  compact?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  compact: false,
})

const { locale } = useI18n()

const windowColorMap: Record<string, string> = {
  OVERDUE: 'negative',
  AMBER: 'warning',
  GREEN: 'positive',
  FUTURE: 'blue-grey',
  DONE: 'grey',
}

const windowColor = computed(() => windowColorMap[props.workOrder.window_status ?? ''] || 'grey')

const timeDisplay = computed(() => {
  const idealWindow = props.workOrder.window_ideal
  if (!idealWindow) return ''

  const localeCode = locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL'
  return new Date(idealWindow).toLocaleDateString(localeCode, { day: '2-digit', month: 'short' })
})
</script>

<template>
  <q-card
    class="wo-card cursor-pointer"
    :class="{ 'border-left-overdue': workOrder.window_status === 'OVERDUE' }"
    @click="$router.push({ name: 'work-order-detail', params: { id: workOrder.id } })"
  >
    <q-card-section :class="compact ? 'q-pa-sm' : ''">
      <div class="row items-center q-gutter-x-sm q-mb-xs">
        <span class="text-caption text-weight-medium text-grey-7">{{ workOrder.number }}</span>
        <q-space />
        <StatusBadge :status="workOrder.priority" type="priority" size="sm" />
        <StatusBadge :status="workOrder.status" size="sm" />
      </div>

      <div class="text-subtitle2 text-weight-medium ellipsis-2-lines q-mb-xs">
        {{ workOrder.title }}
      </div>

      <div class="row items-center q-gutter-x-md text-caption text-grey-7">
        <div class="row items-center no-wrap">
          <q-icon name="precision_manufacturing" size="14px" class="q-mr-xs" />
          {{ workOrder.equipment_code }}
        </div>
        <div v-if="workOrder.assigned_to_name" class="row items-center no-wrap">
          <q-icon name="person" size="14px" class="q-mr-xs" />
          {{ workOrder.assigned_to_name }}
        </div>
        <q-space />
        <div class="row items-center no-wrap">
          <q-icon name="event" size="14px" class="q-mr-xs" :color="windowColor" />
          <span :class="`text-${windowColor}`">{{ timeDisplay }}</span>
        </div>
      </div>
    </q-card-section>

    <!-- Window status indicator bar -->
    <div
      :class="`bg-${windowColor}`"
      style="height: 3px; border-radius: 0 0 4px 4px;"
    />
  </q-card>
</template>

<style scoped>
.wo-card {
  transition: box-shadow 0.2s;
}
.wo-card:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}
.border-left-overdue {
  border-left: 4px solid #C62828;
}
.ellipsis-2-lines {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
