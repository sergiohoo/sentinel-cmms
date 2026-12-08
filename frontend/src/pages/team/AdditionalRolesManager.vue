<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import teamApi, { type RoleMembership } from '@/api/team'
import type { UserRole } from '@/types/auth'

const props = defineProps<{
  /** UUID of the user whose role memberships we're editing. */
  userId: string
  /** Primary role of the user — excluded from the picker. */
  primaryRole: UserRole | null
}>()

const $q = useQuasar()
const { t } = useI18n()

// PLATFORM_ADMIN is intentionally excluded — it can only be a primary role.
const ALL_ROLES: UserRole[] = [
  'SUPERINTENDENT', 'PLANNER', 'SUPERVISOR', 'TECHNICIAN', 'VIEWER',
]

const memberships = ref<RoleMembership[]>([])
const loading = ref(false)
const adding = ref(false)
const addOpen = ref(false)
const newRole = ref<UserRole | null>(null)
const newValidFrom = ref<string | null>(null)
const newValidUntil = ref<string | null>(null)
const newNotes = ref('')
const newAlwaysValid = ref(false)

function todayIso(): string {
  const d = new Date()
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, '0'),
    String(d.getDate()).padStart(2, '0'),
  ].join('-')
}

function todayPlusYearIso(): string {
  const d = new Date()
  d.setFullYear(d.getFullYear() + 1)
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, '0'),
    String(d.getDate()).padStart(2, '0'),
  ].join('-')
}

const availableRoles = computed(() => {
  // Exclude the primary role and any role with an open (no valid_until) grant.
  const blocked = new Set<UserRole>()
  if (props.primaryRole) blocked.add(props.primaryRole)
  for (const m of memberships.value) {
    if (!m.valid_until) blocked.add(m.role)
  }
  return ALL_ROLES
    .filter(r => !blocked.has(r))
    .map(r => ({ label: r, value: r }))
})

function extractError(err: unknown): string {
  const data = (err as { response?: { data?: unknown } })?.response?.data
  if (!data) return t('team.additionalRoles.errors.unexpected')
  if (typeof data === 'string') return data
  if (typeof data === 'object') {
    const first = Object.entries(data as Record<string, unknown>)[0]
    if (first) {
      const [field, value] = first
      const msg = Array.isArray(value) ? value[0] : value
      return field === 'detail' ? String(msg) : `${field}: ${String(msg)}`
    }
  }
  return t('team.additionalRoles.errors.unexpected')
}

async function load() {
  if (!props.userId) {
    memberships.value = []
    return
  }
  loading.value = true
  try {
    const { data } = await teamApi.listRoleMemberships(props.userId)
    memberships.value = Array.isArray(data) ? data : []
  } catch (err) {
    $q.notify({ type: 'negative', message: extractError(err) })
  } finally {
    loading.value = false
  }
}

function resetAddForm() {
  newRole.value = null
  newValidFrom.value = todayIso()
  newValidUntil.value = todayPlusYearIso()
  newNotes.value = ''
  newAlwaysValid.value = false
}

function onAlwaysValidToggle(value: boolean) {
  if (value) {
    newValidFrom.value = null
    newValidUntil.value = null
  } else {
    newValidFrom.value = todayIso()
    newValidUntil.value = todayPlusYearIso()
  }
}

function openAdd() {
  resetAddForm()
  addOpen.value = true
}

async function add() {
  if (!newRole.value) return
  adding.value = true
  try {
    const payload: { role: UserRole; valid_from?: string; valid_until?: string; notes?: string } = {
      role: newRole.value,
    }
    if (newValidFrom.value) payload.valid_from = newValidFrom.value
    if (newValidUntil.value) payload.valid_until = newValidUntil.value
    if (newNotes.value.trim()) payload.notes = newNotes.value.trim()
    await teamApi.addRoleMembership(props.userId, payload)
    $q.notify({ type: 'positive', message: t('team.additionalRoles.notify.added') })
    addOpen.value = false
    resetAddForm()
    await load()
  } catch (err) {
    $q.notify({ type: 'negative', message: extractError(err) })
  } finally {
    adding.value = false
  }
}

async function remove(m: RoleMembership) {
  $q.dialog({
    title: t('team.additionalRoles.removeDialog.title'),
    message: t('team.additionalRoles.removeDialog.message', { role: m.role }),
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      await teamApi.removeRoleMembership(props.userId, m.id)
      $q.notify({ type: 'positive', message: t('team.additionalRoles.notify.removed') })
      await load()
    } catch (err) {
      $q.notify({ type: 'negative', message: extractError(err) })
    }
  })
}

watch(() => props.userId, () => load(), { immediate: false })

onMounted(load)
</script>

<template>
  <div>
    <div class="row items-center q-mb-sm">
      <div class="text-subtitle2">
        <q-icon name="badge" class="q-mr-xs" size="xs" />
        {{ $t('team.additionalRoles.title') }}
      </div>
      <q-space />
      <q-btn
        flat dense no-caps icon="add"
        :label="$t('team.additionalRoles.addButton')"
        color="primary"
        :disable="availableRoles.length === 0"
        @click="openAdd"
      />
    </div>

    <div v-if="loading" class="text-caption text-grey-7 q-py-sm">
      <q-spinner size="xs" /> {{ $t('team.additionalRoles.loading') }}
    </div>

    <div v-else-if="memberships.length === 0" class="text-caption text-grey-7 q-py-sm">
      {{ $t('team.additionalRoles.empty') }}
    </div>

    <q-list v-else dense bordered class="rounded-borders">
      <q-item v-for="m in memberships" :key="m.id">
        <q-item-section>
          <q-item-label>{{ m.role }}</q-item-label>
          <q-item-label caption>
            <span v-if="m.valid_from || m.valid_until">
              <q-icon name="event" size="xs" class="q-mr-xs" />
              <template v-if="m.valid_from && m.valid_until">
                {{ $t('team.additionalRoles.range', { from: m.valid_from, to: m.valid_until }) }}
              </template>
              <template v-else-if="m.valid_from">
                {{ $t('team.additionalRoles.fromOnly', { from: m.valid_from }) }}
              </template>
              <template v-else-if="m.valid_until">
                {{ $t('team.additionalRoles.untilOnly', { to: m.valid_until }) }}
              </template>
            </span>
            <span v-else>{{ $t('team.additionalRoles.permanent') }}</span>
            <span v-if="m.notes" class="q-ml-sm">· {{ m.notes }}</span>
          </q-item-label>
          <q-item-label caption v-if="m.granted_by_username">
            {{ $t('team.additionalRoles.grantedBy', { username: m.granted_by_username }) }}
          </q-item-label>
        </q-item-section>
        <q-item-section side>
          <q-btn flat dense round icon="close" color="negative" @click="remove(m)">
            <q-tooltip>{{ $t('team.additionalRoles.removeTooltip') }}</q-tooltip>
          </q-btn>
        </q-item-section>
      </q-item>
    </q-list>

    <q-dialog v-model="addOpen" persistent>
      <q-card style="min-width: 380px">
        <q-card-section>
          <div class="text-h6">{{ $t('team.additionalRoles.addDialog.title') }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-model="newRole"
            :options="availableRoles"
            emit-value map-options
            :label="$t('team.additionalRoles.addDialog.role')"
            outlined dense
          />
          <q-toggle
            v-model="newAlwaysValid"
            :label="$t('team.additionalRoles.addDialog.alwaysValid')"
            @update:model-value="onAlwaysValidToggle"
          />
          <div class="row q-col-gutter-sm">
            <q-input
              class="col" outlined dense type="date"
              v-model="newValidFrom"
              :label="$t('team.additionalRoles.addDialog.validFrom')"
              :disable="newAlwaysValid"
            />
            <q-input
              class="col" outlined dense type="date"
              v-model="newValidUntil"
              :label="$t('team.additionalRoles.addDialog.validUntil')"
              :disable="newAlwaysValid"
            />
          </div>
          <q-input
            v-model="newNotes" outlined dense type="textarea" rows="2"
            :label="$t('team.additionalRoles.addDialog.notes')"
          />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat :label="$t('common.cancel')" v-close-popup />
          <q-btn
            color="primary"
            :label="$t('common.save')"
            :loading="adding"
            :disable="!newRole"
            @click="add"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
