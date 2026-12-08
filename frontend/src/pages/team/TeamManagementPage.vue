<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import teamApi, { type TeamMember, type TeamMemberPayload } from '@/api/team'
import apiClient from '@/api/client'
import { useTeamStore } from '@/stores/team'
import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types/auth'

import AdditionalDivisionsManager from './AdditionalDivisionsManager.vue'
import AdditionalRolesManager from './AdditionalRolesManager.vue'

interface DivisionOption { id: string; code: string; name: string }

const $q = useQuasar()
const { t } = useI18n()
const teamStore = useTeamStore()
const authStore = useAuthStore()

const divisions = ref<DivisionOption[]>([])
const includeInactive = ref(false)
const dialog = ref(false)
const editing = ref<TeamMember | null>(null)
const form = ref<TeamMemberPayload & { id?: string }>({})

// Superintendent cannot grant PLATFORM_ADMIN; show the rest.
const ROLE_OPTIONS: UserRole[] = [
  'SUPERINTENDENT',
  'PLANNER',
  'SUPERVISOR',
  'TECHNICIAN',
  'VIEWER',
]

const columns = computed<QTableColumn<TeamMember>[]>(() => [
  { name: 'username', label: t('team.columns.username'), field: 'username', align: 'left', sortable: true },
  {
    name: 'full_name', label: t('team.columns.fullName'), align: 'left',
    field: (row: TeamMember) => row.full_name
      || `${row.first_name ?? ''} ${row.last_name ?? ''}`.trim()
      || row.username,
  },
  { name: 'email', label: t('team.columns.email'), field: 'email', align: 'left' },
  { name: 'role', label: t('team.columns.role'), field: 'role', align: 'left', sortable: true },
  { name: 'division_name', label: t('team.columns.division'), field: 'division_name', align: 'left' },
  {
    name: 'additional_divisions_count',
    label: t('team.columns.additionalDivisions'),
    field: 'additional_divisions_count',
    align: 'center',
    format: (v: number | undefined) => (v && v > 0) ? `+${v}` : '—',
  },
  {
    name: 'is_active', label: t('team.columns.isActive'), field: 'is_active', align: 'center',
    format: (v: boolean) => v ? t('team.yes') : t('team.no'),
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
  await teamStore.fetchList(params)
}

function openCreate() {
  editing.value = null
  form.value = {
    username: '',
    password: '',
    email: '',
    first_name: '',
    last_name: '',
    role: 'TECHNICIAN',
    is_active: true,
    is_field_worker: false,
    preferred_language: 'es',
  }
  dialog.value = true
}

async function openEdit(row: TeamMember) {
  // The list endpoint omits first_name/last_name/email/phone/preferred_language,
  // so we MUST fetch the detail before populating the form. Otherwise the
  // form initializes those fields to '' and a Save would wipe them out.
  let full: TeamMember
  try {
    const { data } = await teamApi.get(row.id)
    full = data
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    return
  }
  editing.value = full
  form.value = {
    id: full.id,
    username: full.username,
    email: full.email || '',
    first_name: full.first_name || '',
    last_name: full.last_name || '',
    role: full.role,
    employee_code: full.employee_code || '',
    phone: full.phone || '',
    division: full.division || null,
    is_active: full.is_active,
    is_field_worker: full.is_field_worker || false,
    preferred_language: full.preferred_language || 'es',
    password: '',
  }
  dialog.value = true
}

function extractErrorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: unknown } })?.response?.data
  if (!detail) return t('team.errors.unexpected')
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object') {
    const first = Object.entries(detail as Record<string, unknown>)[0]
    if (first) {
      const [field, value] = first
      const msg = Array.isArray(value) ? value[0] : value
      return `${field}: ${String(msg)}`
    }
  }
  return t('team.errors.unexpected')
}

async function save() {
  const payload: TeamMemberPayload = { ...form.value }
  if (!payload.password) delete payload.password
  try {
    if (editing.value) {
      await teamStore.updateMember(editing.value.id, payload)
      $q.notify({ type: 'positive', message: t('team.notify.updated') })
    } else {
      await teamStore.createMember(payload)
      $q.notify({ type: 'positive', message: t('team.notify.created') })
    }
    dialog.value = false
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

async function changeRole(row: TeamMember) {
  $q.dialog({
    title: t('team.roleDialog.title'),
    message: t('team.roleDialog.currentRole', { username: row.username, role: row.role }),
    options: {
      type: 'radio',
      model: row.role,
      items: ROLE_OPTIONS.map(r => ({ label: r, value: r })),
    },
    cancel: true, persistent: true,
  }).onOk(async (role: UserRole) => {
    if (role === row.role) return
    try {
      await teamStore.setRole(row.id, role)
      $q.notify({ type: 'positive', message: t('team.notify.roleUpdated', { role }) })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function deactivate(row: TeamMember) {
  if (row.id === authStore.user?.id) {
    $q.notify({ type: 'warning', message: t('team.notify.selfDeactivateBlocked') })
    return
  }
  $q.dialog({
    title: t('team.deactivateDialog.title'),
    message: t('team.deactivateDialog.message', { username: row.username }),
    cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await teamStore.removeMember(row.id)
      $q.notify({ type: 'positive', message: t('team.notify.deactivated') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractErrorMessage(err) })
    }
  })
}

async function reactivate(row: TeamMember) {
  try {
    await teamStore.updateMember(row.id, { is_active: true })
    $q.notify({ type: 'positive', message: t('team.notify.reactivated') })
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractErrorMessage(err) })
  }
}

const showingCount = computed(() => teamStore.items.length)

onMounted(async () => {
  await Promise.all([loadDivisions(), load()])
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <div class="text-h5 text-weight-bold">
        <q-icon name="people" class="q-mr-sm" />
        {{ $t('team.title') }}
      </div>
      <q-space />
      <q-toggle v-model="includeInactive" :label="$t('team.includeInactive')" @update:model-value="load" />
      <q-btn
        class="q-ml-md"
        color="primary"
        icon="person_add"
        :label="$t('team.inviteButton')"
        no-caps
        @click="openCreate"
      />
    </div>

    <q-card flat bordered>
      <q-card-section class="text-caption text-grey-7">
        {{ $t('team.countLabel', { count: showingCount }) }}
      </q-card-section>
      <q-separator />
      <q-table
        :rows="teamStore.items"
        :columns="columns"
        row-key="id"
        :loading="teamStore.loading"
        flat dense
        :pagination="{ rowsPerPage: 25 }"
      >
        <template #body-cell-actions="scope">
          <q-td :props="scope" align="right">
            <q-btn flat dense round icon="badge" @click="changeRole(scope.row)">
              <q-tooltip>{{ $t('team.tooltips.changeRole') }}</q-tooltip>
            </q-btn>
            <q-btn flat dense round icon="edit" @click="openEdit(scope.row)">
              <q-tooltip>{{ $t('team.tooltips.edit') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-if="scope.row.is_active"
              flat dense round icon="person_off" color="negative"
              @click="deactivate(scope.row)"
            >
              <q-tooltip>{{ $t('team.tooltips.deactivate') }}</q-tooltip>
            </q-btn>
            <q-btn
              v-else
              flat dense round icon="person_add_alt" color="positive"
              @click="reactivate(scope.row)"
            >
              <q-tooltip>{{ $t('team.tooltips.reactivate') }}</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </q-card>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 520px">
        <q-card-section>
          <div class="text-h6">{{ editing ? $t('team.dialog.editTitle') : $t('team.dialog.createTitle') }}</div>
          <div class="text-caption text-grey-6">
            {{ $t('team.dialog.scopeHint') }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input
            v-model="form.username"
            :label="$t('team.form.usernameRequired')"
            outlined dense
            :disable="!!editing"
          />
          <q-input v-model="form.email" :label="$t('team.form.email')" outlined dense type="email" />
          <div class="row q-col-gutter-sm">
            <q-input class="col" v-model="form.first_name" :label="$t('team.form.firstName')" outlined dense />
            <q-input class="col" v-model="form.last_name" :label="$t('team.form.lastName')" outlined dense />
          </div>
          <q-input
            v-model="form.password"
            :label="editing ? $t('team.form.passwordOptional') : $t('team.form.passwordRequired')"
            outlined dense type="password"
            autocomplete="new-password"
          />
          <q-select
            v-model="form.role"
            :options="ROLE_OPTIONS"
            :label="$t('team.form.roleRequired')" outlined dense
          />
          <q-select
            v-model="form.division"
            :options="divisions.map(d => ({ label: `${d.code} - ${d.name}`, value: d.id }))"
            emit-value map-options clearable
            :label="$t('team.form.division')" outlined dense
          />
          <q-input v-model="form.employee_code" :label="$t('team.form.employeeCode')" outlined dense />
          <q-input v-model="form.phone" :label="$t('team.form.phone')" outlined dense />
          <q-toggle v-model="form.is_field_worker" :label="$t('team.form.isFieldWorker')" />
          <q-toggle v-model="form.is_active" :label="$t('team.form.isActive')" />

          <q-separator class="q-my-md" v-if="editing && editing.id" />
          <AdditionalDivisionsManager
            v-if="editing && editing.id"
            :user-id="editing.id"
            :primary-division-id="form.division ?? null"
            :divisions="divisions"
          />
          <q-separator class="q-my-md" v-if="editing && editing.id" />
          <AdditionalRolesManager
            v-if="editing && editing.id"
            :user-id="editing.id"
            :primary-role="(form.role ?? null) as UserRole | null"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="$t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="$t('common.save')"
            :loading="teamStore.saving"
            @click="save"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
