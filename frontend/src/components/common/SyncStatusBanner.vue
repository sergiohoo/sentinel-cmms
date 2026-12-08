<script setup lang="ts">
interface Props {
  colorClass: string
  icon: string
  message: string
  caption?: string | null
  syncLabel?: string
  syncLoading?: boolean
  syncDisabled?: boolean
  showSyncAction?: boolean
  issuesLabel?: string
  showIssuesAction?: boolean
  showRefreshAction?: boolean
}

withDefaults(defineProps<Props>(), {
  caption: null,
  syncLabel: 'Sync now',
  syncLoading: false,
  syncDisabled: false,
  showSyncAction: false,
  issuesLabel: 'Review issues',
  showIssuesAction: false,
  showRefreshAction: false,
})

const emit = defineEmits<{
  (event: 'sync'): void
  (event: 'issues'): void
  (event: 'refresh'): void
}>()
</script>

<template>
  <q-banner rounded :class="`${colorClass} q-mb-md`">
    <div class="row items-center q-gutter-sm">
      <q-icon :name="icon" size="20px" />
      <div class="col">
        <div>{{ message }}</div>
        <div v-if="caption" class="text-caption">{{ caption }}</div>
      </div>
      <q-btn
        v-if="showSyncAction"
        flat
        dense
        no-caps
        icon="sync"
        :label="syncLabel"
        :loading="syncLoading"
        :disable="syncDisabled"
        @click="emit('sync')"
      />
      <q-btn
        v-if="showIssuesAction"
        flat
        dense
        no-caps
        icon="rule"
        :label="issuesLabel"
        @click="emit('issues')"
      />
      <q-btn
        v-if="showRefreshAction"
        flat
        dense
        icon="refresh"
        @click="emit('refresh')"
      />
    </div>
  </q-banner>
</template>
