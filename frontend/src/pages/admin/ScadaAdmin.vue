<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import ScadaSourcesPage from '@/pages/settings/ScadaSourcesPage.vue'
import ScadaTagsPage from '@/pages/settings/ScadaTagsPage.vue'

defineProps<{
  companyFilter: string
  equipmentList?: Array<{ id: string; code: string; name: string }>
}>()

const { t } = useI18n()
const subTab = ref<'sources' | 'tags'>('sources')
</script>

<template>
  <div>
    <q-banner rounded dense class="bg-blue-1 text-primary q-mb-md">
      <template #avatar><q-icon name="info" /></template>
      {{ t('admin.scada.banner') }}
    </q-banner>

    <q-tabs
      v-model="subTab"
      active-color="primary" indicator-color="primary"
      align="left" no-caps dense
      class="q-mb-md bg-white"
    >
      <q-tab name="sources" :label="t('admin.scada.sourcesTab')" icon="hub" />
      <q-tab name="tags" :label="t('admin.scada.tagsTab')" icon="label" />
    </q-tabs>

    <q-tab-panels v-model="subTab" animated keep-alive class="bg-transparent">
      <q-tab-panel name="sources" class="q-pa-none">
        <ScadaSourcesPage :company-filter="companyFilter" />
      </q-tab-panel>

      <q-tab-panel name="tags" class="q-pa-none">
        <ScadaTagsPage
          :company-filter="companyFilter"
          :equipment-list="equipmentList"
        />
      </q-tab-panel>
    </q-tab-panels>
  </div>
</template>
