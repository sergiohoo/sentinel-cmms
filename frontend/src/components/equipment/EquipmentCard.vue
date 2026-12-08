<script setup lang="ts">
import StatusBadge from '@/components/common/StatusBadge.vue';
import type { Equipment } from '@/types/domain';

defineProps<{
  equipment: Equipment
}>()

const criticalityIcon: Record<string, string> = {
  A_CRITICAL: 'error',
  B_IMPORTANT: 'warning',
  C_GENERAL: 'info',
}

const criticalityColor: Record<string, string> = {
  A_CRITICAL: 'negative',
  B_IMPORTANT: 'warning',
  C_GENERAL: 'grey',
}
</script>

<template>
  <q-card
    class="equipment-card cursor-pointer"
    @click="$router.push({ name: 'equipment-detail', params: { id: equipment.id } })"
  >
    <q-card-section class="row items-start no-wrap q-pb-sm">
      <q-avatar size="48px" color="blue-1" text-color="primary" class="q-mr-md">
        <q-img v-if="equipment.photo" :src="equipment.photo" />
        <q-icon v-else name="precision_manufacturing" />
      </q-avatar>
      <div class="col">
        <div class="row items-center q-gutter-x-sm">
          <span class="text-subtitle1 text-weight-bold">{{ equipment.code }}</span>
          <q-icon
            :name="criticalityIcon[equipment.criticality] || 'info'"
            :color="criticalityColor[equipment.criticality] || 'grey'"
            size="18px"
          />
        </div>
        <div class="text-body2 text-grey-8 ellipsis">{{ equipment.name }}</div>
        <div class="text-caption text-grey-6">
          {{ equipment.brand }} {{ equipment.model }}
        </div>
      </div>
    </q-card-section>

    <q-separator />

    <q-card-section class="row items-center justify-between q-py-sm">
      <StatusBadge :status="equipment.status" type="equipment" size="sm" />
      <span class="text-caption text-grey-6">
        {{ equipment.area_name || equipment.division_name }}
      </span>
    </q-card-section>
  </q-card>
</template>

<style scoped>
.equipment-card {
  transition: box-shadow 0.2s;
  min-height: 130px;
}
.equipment-card:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.12);
}
</style>
