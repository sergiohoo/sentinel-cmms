<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

interface Props {
  compact?: boolean
  showHeader?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  compact: false,
  showHeader: true,
})

const { t } = useI18n()

const highlights = computed(() => [
  { key: 'offline', icon: 'cloud_sync', color: 'positive' },
  { key: 'workOrders', icon: 'assignment_turned_in', color: 'primary' },
  { key: 'predictive', icon: 'monitor_heart', color: 'warning' },
  { key: 'shutdowns', icon: 'event_busy', color: 'deep-orange' },
])
</script>

<template>
  <q-card flat bordered class="bg-white platform-showcase">
    <q-card-section v-if="showHeader" :class="compact ? 'q-pb-sm' : ''">
      <div class="text-overline text-primary text-weight-bold">{{ t('app.name') }}</div>
      <div :class="compact ? 'text-subtitle1 text-weight-bold' : 'text-h5 text-weight-bold'">
        {{ t('demo.title') }}
      </div>
      <div class="text-body2 text-grey-7 q-mt-xs">
        {{ t('demo.subtitle') }}
      </div>
    </q-card-section>

    <q-card-section :class="compact ? 'q-pt-none' : ''">
      <div class="row q-col-gutter-sm">
        <div
          v-for="item in highlights"
          :key="item.key"
          class="col-12"
          :class="compact ? 'col-sm-6 col-xl-3' : 'col-sm-6'"
        >
          <q-card flat bordered class="fit demo-highlight-card">
            <q-card-section class="row items-start q-gutter-sm">
              <q-icon :name="item.icon" :color="item.color" size="24px" />
              <div class="col">
                <div class="text-subtitle2 text-weight-medium">
                  {{ t(`demo.highlights.${item.key}.title`) }}
                </div>
                <div class="text-caption text-grey-7 q-mt-xs">
                  {{ t(`demo.highlights.${item.key}.caption`) }}
                </div>
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </q-card-section>
  </q-card>
</template>

<style scoped>
.platform-showcase {
  box-shadow: 0 8px 24px rgba(13, 71, 161, 0.08);
}

.demo-highlight-card {
  min-height: 108px;
}
</style>
