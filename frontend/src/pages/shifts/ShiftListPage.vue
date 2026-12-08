<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import apiClient from '@/api/client'
import type { Shift, ShiftPayload } from '@/api/shifts'
import { useShiftStore } from '@/stores/shifts'

interface DivisionOption { id: string; code: string; name: string }

const $q = useQuasar()
const { t } = useI18n()
const shiftStore = useShiftStore()

const divisions = ref<DivisionOption[]>([])
const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<Shift | null>(null)
const form = ref<ShiftPayload & { id?: string }>({})

const columns = computed<QTableColumn<Shift>[]>(() => [
  { name: 'name', label: t('shifts.columns.name'), field: 'name', align: 'left', sortable: true },
  { name: 'division_name', label: t('shifts.columns.division'), field: 'division_name', align: 'left' },
  { name: 'start_time', label: t('shifts.columns.start'), field: 'start_time', align: 'center' },
  { name: 'end_time', label: t('shifts.columns.end'), field: 'end_time', align: 'center' },
  {
    name: 'pattern', label: t('shifts.columns.pattern'), align: 'center',
    field: (row: Shift) => `${row.days_on}×${row.days_off}`,
  },
  {
    name: 'is_active', label: t('shifts.columns.active'), field: 'is_active', align: 'center',
    format: (v: boolean) => v ? t('shifts.yes') : t('shifts.no'),
  },
  { name: 'actions', label: '', field: 'id', align: 'right' },
])

async function loadDivisions() {
  try {
    const { data } = await apiClient.get<any>('/divisions/', { params: { page_size: 100 } })
    divisions.value = Array.isArray(data) ? data : (data.results || [])
  } catch {
    divisions.value = []
  }
}

async function load() {
  const params: Record<string, unknown> = {}
  if (includeInactive.value) params.include_inactive = 'true'
  await shiftStore.fetchList(params)
}

function openCreate() {
  editing.value = null
  form.value = {
    name: '',
    division: divisions.value[0]?.id,
    start_time: '07:00',
    end_time: '19:00',
    days_on: 7,
    days_off: 7,
    is_active: true,
  }
  dialog.value = true
}

function openEdit(row: Shift) {
  editing.value = row
  form.value = {
    id: row.id,
    name: row.name,
    division: row.division,
    start_time: row.start_time,
    end_time: row.end_time,
    days_on: row.days_on,
    days_off: row.days_off,
    is_active: row.is_active,
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return t('shifts.errors.unexpected')
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const entries = Object.entries(detail as Record<string, unknown>)
    if (entries.length) {
      const [field, value] = entries[0]
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return t('shifts.errors.unexpected')
}

async function save() {
  try {
    if (editing.value) {
      await shiftStore.updateShift(editing.value.id, form.value)
      $q.notify({ type: 'positive', message: t('shifts.notify.updated') })
    } else {
      await shiftStore.createShift(form.value)
      $q.notify({ type: 'positive', message: t('shifts.notify.created') })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function deactivate(row: Shift) {
  $q.dialog({
    title: t('shifts.deactivateDialog.title'),
    message: t('shifts.deactivateDialog.message', { name: row.name }),
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await shiftStore.removeShift(row.id)
      $q.notify({ type: 'positive', message: t('shifts.notify.deactivated') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: Shift) {
  try {
    await shiftStore.updateShift(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: t('shifts.notify.reactivated') })
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

const showingCount = computed(() => shiftStore.items.length)

onMounted(async () => {
  await Promise.all([loadDivisions(), load()])
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <div class="text-h5 text-weight-bold">
        <q-icon name="schedule" class="q-mr-sm" />
        {{ $t('shifts.title') }}
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" :label="$t('shifts.includeInactive')" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="add"
        :label="$t('shifts.newButton')"
        no-caps
        :disable="!divisions.length"
        @click="openCreate"
      />
    </div>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ $t('shifts.countLabel', { count: showingCount }) }}
      </q-card-section>
      <q-separator />
      <q-table
        :rows="shiftStore.items"
        :columns="columns"
        row-key="id"
        :loading="shiftStore.loading"
        flat dense
        :pagination="{ rowsPerPage: 25 }"
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="edit" @click="openEdit(scope.row)">
              <q-tooltip>{{ $t('shifts.tooltips.edit') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-if="scope.row.is_active"
              flat dense round icon="block" color="negative"
              @click="deactivate(scope.row)"
            >
              <q-tooltip>{{ $t('shifts.tooltips.deactivate') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-else
              flat dense round icon="check_circle" color="positive"
              @click="reactivate(scope.row)"
            >
              <q-tooltip>{{ $t('shifts.tooltips.reactivate') }}</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 480px">
        <q-card-section>
          <div class="text-h6">{{ editing ? $t('shifts.dialog.editTitle') : $t('shifts.dialog.createTitle') }}</div>
          <div class="text-caption text-grey-6">
            {{ $t('shifts.dialog.hint') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="form.name" :label="$t('shifts.form.nameRequired')" outlined dense />
          <q-select
            v-model="form.division"
            :options="divisions.map(d => ({ label: `${d.code} - ${d.name}`, value: d.id }))"
            emit-value map-options
            :label="$t('shifts.form.divisionRequired')" outlined dense
            :disable="!!editing"
          />
          <div class="row q-col-gutter-sm">
            <q-input
              class="col"
              v-model="form.start_time"
              :label="$t('shifts.form.startTimeRequired')"
              outlined dense mask="time"
              data-testid="shift-start-time"
            >
              <template #append>
                <q-icon name="access_time" class="cursor-pointer">
                  <q-popup-proxy cover transition-show="scale" transition-hide="scale">
                    <q-time v-model="form.start_time" format24h />
                  </q-popup-proxy>
                </q-icon>
              </template>
            </q-input>
            <q-input
              class="col"
              v-model="form.end_time"
              :label="$t('shifts.form.endTimeRequired')"
              outlined dense mask="time"
              data-testid="shift-end-time"
            >
              <template #append>
                <q-icon name="access_time" class="cursor-pointer">
                  <q-popup-proxy cover transition-show="scale" transition-hide="scale">
                    <q-time v-model="form.end_time" format24h />
                  </q-popup-proxy>
                </q-icon>
              </template>
            </q-input>
          </div>
          <div class="row q-col-gutter-sm">
            <q-input
              class="col"
              v-model.number="form.days_on"
              :label="$t('shifts.form.daysOnRequired')"
              type="number"
              min="0"
              outlined dense
            />
            <q-input
              class="col"
              v-model.number="form.days_off"
              :label="$t('shifts.form.daysOffRequired')"
              type="number"
              min="0"
              outlined dense
            />
          </div>
          <q-toggle v-model="form.is_active" :label="$t('shifts.form.isActive')" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="$t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="$t('common.save')"
            :loading="shiftStore.saving"
            @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
