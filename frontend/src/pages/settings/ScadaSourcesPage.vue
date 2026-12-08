<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ScadaSourcePayload, ScadaSourceSystem } from '@/api/scadaSources'
import type { ScadaProtocol } from '@/types/domain'
import { useScadaSourceStore } from '@/stores/scadaSources'

const props = defineProps<{
  // Optional company override. When present, the page is embedded inside
  // the PLATFORM_ADMIN tenant view and requests target that tenant via
  // ?company=<id>. When absent, the page runs for the logged-in
  // SUPERINTENDENT/PLANNER and the backend infers the company.
  companyFilter?: string
}>()

const { t } = useI18n()
const $q = useQuasar()
const store = useScadaSourceStore()
const embedded = computed(() => !!props.companyFilter)

const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<ScadaSourceSystem | null>(null)
const form = ref<ScadaSourcePayload & { id?: string }>({})

const PROTOCOLS: ScadaProtocol[] = [
  'OPC_UA', 'OPC_DA', 'MODBUS_TCP', 'MODBUS_RTU', 'ETHERNET_IP',
  'PROFINET', 'REST', 'MQTT', 'OSI_PI', 'OTHER',
]

const columns = computed<QTableColumn<ScadaSourceSystem>[]>(() => [
  { name: 'code', label: t('settings.scadaSource.code'), field: 'code', align: 'left', sortable: true },
  { name: 'name', label: t('settings.scadaSource.name'), field: 'name', align: 'left' },
  { name: 'vendor', label: t('settings.scadaSource.vendor'), field: 'vendor', align: 'left' },
  { name: 'protocol', label: t('settings.scadaSource.protocol'), field: 'protocol', align: 'left' },
  { name: 'host', label: t('settings.scadaSource.host'), field: 'host', align: 'left' },
  {
    name: 'ports', label: t('settings.scadaSource.ports'), field: 'input_port', align: 'left',
    format: (_v, row) => {
      const ports = [row.input_port, row.output_port].filter((p) => p != null)
      return ports.length ? ports.join(' / ') : '—'
    },
  },
  { name: 'tag_count', label: t('settings.scadaSource.tagCount'), field: 'tag_count', align: 'right' },
  {
    name: 'is_active', label: t('common.active'), field: 'is_active', align: 'center',
    format: (v: boolean) => (v ? t('common.yes') : t('common.no')),
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
])

async function load() {
  const params: Record<string, unknown> = {}
  if (includeInactive.value) params.include_inactive = 'true'
  if (props.companyFilter) params.company = props.companyFilter
  await store.fetchList(params)
}

function openCreate() {
  editing.value = null
  form.value = {
    code: '', name: '', vendor: '', protocol: 'OPC_UA' as ScadaProtocol,
    host: '', input_port: null, output_port: null,
    description: '', is_active: true,
  }
  dialog.value = true
}

function openEdit(row: ScadaSourceSystem) {
  editing.value = row
  form.value = {
    id: row.id, code: row.code, name: row.name, vendor: row.vendor || '',
    protocol: row.protocol, host: row.host || '',
    input_port: row.input_port ?? null, output_port: row.output_port ?? null,
    description: row.description || '', is_active: row.is_active,
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return t('common.saveError')
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return t('common.saveError')
}

async function save() {
  const payload: ScadaSourcePayload = { ...form.value }
  if (props.companyFilter) payload.company = props.companyFilter
  try {
    if (editing.value) {
      await store.updateItem(editing.value.id, payload)
      $q.notify({ type: 'positive', message: t('common.saved') })
    } else {
      await store.createItem(payload)
      $q.notify({ type: 'positive', message: t('common.created') })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: ScadaSourceSystem) {
  $q.dialog({
    title: t('settings.scadaSource.deactivateTitle'),
    message: t('settings.scadaSource.deactivateConfirm', { name: row.name }),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await store.removeItem(row.id)
      $q.notify({ type: 'positive', message: t('common.deleted') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: ScadaSourceSystem) {
  try {
    await store.updateItem(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: t('common.saved') })
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

const showingCount = computed(() => store.items.length)

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <template v-if="!embedded">
        <q-btn flat dense round icon="arrow_back" :to="{ name: 'settings' }" class="q-mr-sm" />
        <div class="text-h5 text-weight-bold">
          <q-icon name="hub" class="q-mr-sm" />
          {{ t('settings.scadaSource.title') }}
        </div>
      </template>
      <q-space />
      <q-toggle v-model="includeInactive" :label="t('common.showInactive')" @update:model-value="load" />
      <q-btn
        class="q-ml-md" color="primary" icon="add"
        :label="t('settings.scadaSource.new')" no-caps @click="openCreate"
      />
    </div>

    <q-banner rounded dense class="bg-blue-1 text-primary q-mb-md">
      <template #avatar><q-icon name="info" /></template>
      {{ t('settings.scadaSource.helpBanner') }}
    </q-banner>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ showingCount }} {{ t('settings.scadaSource.countLabel') }}
      </q-card-section>
      <q-separator />
      <q-table
        :rows="store.items"
        :columns="columns"
        row-key="id"
        :loading="store.loading"
        flat dense
        :pagination="{ rowsPerPage: 25 }"
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(scope.row)">
              <q-tooltip>{{ t('common.edit') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-if="scope.row.is_active"
              flat dense round icon="block" color="negative"
              @click="deactivate(scope.row)"
            >
              <q-tooltip>{{ t('common.deactivate') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-else
              flat dense round icon="check_circle" color="positive"
              @click="reactivate(scope.row)"
            >
              <q-tooltip>{{ t('common.reactivate') }}</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 640px; max-width: 720px">
        <q-card-section>
          <div class="text-h6">
            {{ editing ? t('settings.scadaSource.edit') : t('settings.scadaSource.new') }}
          </div>
          <div class="text-caption text-grey-6">
            {{ t('settings.scadaSource.dialogSubtitle') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <div class="row q-col-gutter-sm">
            <q-input
              class="col-4" v-model="form.code" :label="t('settings.scadaSource.code') + ' *'"
              outlined dense :disable="!!editing" hint="ej: METSO_IC50"
            />
            <q-input class="col-8" v-model="form.name" :label="t('settings.scadaSource.name') + ' *'" outlined dense />
          </div>
          <div class="row q-col-gutter-sm">
            <q-input class="col-6" v-model="form.vendor" :label="t('settings.scadaSource.vendor')" outlined dense />
            <q-select
              class="col-6" v-model="form.protocol"
              :options="PROTOCOLS"
              :label="t('settings.scadaSource.protocol') + ' *'"
              outlined dense
            />
          </div>
          <div class="row q-col-gutter-sm">
            <q-input class="col-6" v-model="form.host" :label="t('settings.scadaSource.host')" outlined dense hint="ej: 10.20.0.10" />
            <q-input
              class="col-3" v-model.number="form.input_port"
              :label="t('settings.scadaSource.inputPort')" type="number" outlined dense
            />
            <q-input
              class="col-3" v-model.number="form.output_port"
              :label="t('settings.scadaSource.outputPort')" type="number" outlined dense
            />
          </div>
          <q-input
            v-model="form.description" :label="t('common.description')"
            outlined dense type="textarea" autogrow
          />
          <q-toggle v-model="form.is_active" :label="t('common.active')" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="t('common.cancel')" v-close-popup />
          <q-btn
            color="primary" :label="t('common.save')"
            :loading="store.saving" @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
