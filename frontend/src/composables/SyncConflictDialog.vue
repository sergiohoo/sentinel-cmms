<template>
  <q-dialog ref="dialogRef" @hide="onDialogHide">
    <q-card class="q-dialog-plugin" style="width: 700px; max-width: 90vw;">
      <q-card-section class="row items-center q-pb-none">
        <div class="text-h6">{{ t('sync.conflicts') }}</div>
        <q-space />
        <q-btn icon="close" flat round dense v-close-popup />
      </q-card-section>

      <q-card-section class="scroll" style="max-height: 70vh">
        <q-list bordered separator v-if="issues.length > 0">
          <q-item v-for="issue in issues" :key="issue.localId" class="q-py-md">
            <q-item-section>
              <q-item-label class="text-weight-bold text-uppercase">
                {{ issue.entity_type }} <span class="text-primary">#{{ issue.entity_id }}</span>
              </q-item-label>
              <q-item-label caption>
                {{ t('common.date') }}: {{ new Date(issue.created_at).toLocaleString() }}
              </q-item-label>
              
              <q-banner dense class="bg-red-1 text-red-9 q-mt-sm rounded-borders">
                <template v-slot:avatar>
                  <q-icon name="error_outline" color="negative" />
                </template>
                {{ issue.conflict_resolution?.error || issue.last_error }}
              </q-banner>

              <div class="row q-col-gutter-sm q-mt-sm">
                <div class="col-12 col-md-6">
                  <div class="text-caption text-grey-7">{{ t('sync.offline') }}</div>
                  <div class="bg-grey-2 q-pa-xs rounded-borders overflow-auto" style="max-height: 100px">
                    <pre class="text-caption q-ma-none">{{ formatJson(issue.payload) }}</pre>
                  </div>
                </div>
                <div v-if="issue.conflict_resolution?.server_payload" class="col-12 col-md-6">
                  <div class="text-caption text-grey-7">Server (Current)</div>
                  <div class="bg-grey-2 q-pa-xs rounded-borders overflow-auto" style="max-height: 100px">
                    <pre class="text-caption q-ma-none">{{ formatJson(issue.conflict_resolution.server_payload) }}</pre>
                  </div>
                </div>
              </div>
            </q-item-section>

            <q-item-section side top>
              <div class="column q-gutter-xs">
                <q-btn
                  v-if="issue.sync_status === 'CONFLICT'"
                  color="primary"
                  icon="publish"
                  :label="t('sync.acceptLocal')"
                  size="sm"
                  @click="onResolve(issue.localId, 'accept_local')"
                />
                <q-btn
                  v-if="issue.sync_status === 'CONFLICT'"
                  color="secondary"
                  icon="cloud_download"
                  :label="t('sync.acceptServer')"
                  size="sm"
                  @click="onResolve(issue.localId, 'accept_server')"
                />
                <q-btn color="primary" icon="refresh" :label="t('sync.retry')" size="sm" @click="onRetry(issue.localId)" />
                <q-btn color="negative" flat icon="delete" :label="t('sync.discard')" size="sm" @click="onDiscard(issue.localId)" />
              </div>
            </q-item-section>
          </q-item>
        </q-list>

        <div v-else class="text-center q-pa-xl">
          <q-icon name="cloud_done" size="64px" color="grey-4" />
          <div class="text-grey-7 q-mt-md">{{ t('sync.issuesEmpty') }}</div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-actions align="right">
        <q-btn flat :label="t('common.confirm')" color="primary" v-close-popup />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { useDialogPluginComponent, useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useOfflineStore } from '@/stores/offline'
import type { SyncQueueRecord, SyncResolutionStrategy } from '@/types/offline'

const { t } = useI18n()
const $q = useQuasar()
const offlineStore = useOfflineStore()
const { dialogRef, onDialogHide } = useDialogPluginComponent()

const issues = ref<SyncQueueRecord[]>([])

function formatJson(value: unknown) {
  return JSON.stringify(value, null, 2)
}

async function loadIssues() {
  issues.value = await offlineStore.getSyncIssues(['CONFLICT', 'FAILED'])
}

async function onRetry(id: number) {
  await offlineStore.retrySyncItem(id)
  $q.notify({ type: 'info', message: t('settings.retrySuccess') })
  await loadIssues()
}

async function onResolve(id: number, resolution: SyncResolutionStrategy) {
  await offlineStore.resolveSyncConflict(id, resolution)
  $q.notify({
    type: resolution === 'accept_server' ? 'warning' : 'positive',
    message: resolution === 'accept_server' ? t('sync.acceptServer') : t('sync.acceptLocal'),
  })
  await loadIssues()
}

async function onDiscard(id: number) {
  $q.dialog({
    title: t('common.confirm'),
    message: t('settings.discardConfirm'),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    await offlineStore.discardSyncItem(id)
    $q.notify({ message: t('settings.discarded') })
    await loadIssues()
  })
}

onMounted(loadIssues)
defineEmits([...useDialogPluginComponent.emits])
</script>