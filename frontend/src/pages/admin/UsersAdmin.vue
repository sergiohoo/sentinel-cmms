<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import adminApi, { type AdminCompany, type AdminDivision, type AdminUser } from '@/api/admin'
import apiClient, { setStoredTokens } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  companyFilter?: string | null
}>()

const $q = useQuasar()
const router = useRouter()
const authStore = useAuthStore()
const rows = ref<AdminUser[]>([])
const companies = ref<AdminCompany[]>([])
const divisions = ref<AdminDivision[]>([])
const loading = ref(false)
const dialog = ref(false)
const editing = ref<AdminUser | null>(null)
const form = ref<Partial<AdminUser> & { password?: string }>({})
const saving = ref(false)
const resetDialog = ref(false)
const resetPassword = ref('')
const resetTarget = ref<AdminUser | null>(null)

const roleOptions = [
  'PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER', 'TECHNICIAN', 'VIEWER',
]

const columns = computed(() => {
  const base: any[] = [
    { name: 'username', label: 'Usuario', field: 'username', align: 'left' },
    { name: 'full_name', label: 'Nombre', field: 'full_name', align: 'left' },
    { name: 'email', label: 'Email', field: 'email', align: 'left' },
    { name: 'role', label: 'Rol', field: 'role', align: 'left' },
  ]
  if (!props.companyFilter) {
    base.push({
      name: 'company', label: 'Empresa', field: 'company', align: 'left',
      format: (v: string) => companies.value.find(c => c.id === v)?.code || '—',
    })
  }
  base.push(
    { name: 'is_active', label: 'Activo', field: 'is_active', align: 'center',
      format: (v: boolean) => v ? 'Sí' : 'No' },
    { name: 'actions', label: 'Acciones', field: 'id', align: 'right' },
  )
  return base
})

async function load() {
  loading.value = true
  try {
    const userParams = props.companyFilter ? { company: props.companyFilter } : undefined
    const [users, comps, divs] = await Promise.all([
      adminApi.users.list(userParams),
      adminApi.companies.list(),
      adminApi.divisions.list(),
    ])
    const uData = users.data as any
    rows.value = Array.isArray(uData) ? uData : (uData.results || [])
    const cData = comps.data as any
    companies.value = Array.isArray(cData) ? cData : (cData.results || [])
    const dData = divs.data as any
    divisions.value = Array.isArray(dData) ? dData : (dData.results || [])
  } finally {
    loading.value = false
  }
}

const divisionsForForm = computed(() => {
  if (!form.value.company) return []
  return divisions.value.filter(d => d.company === form.value.company)
})

function openCreate() {
  editing.value = null
  form.value = {
    username: '', email: '', first_name: '', last_name: '',
    role: 'TECHNICIAN', is_active: true, is_field_worker: false,
    preferred_language: 'es', password: '',
    company: props.companyFilter || undefined,
  }
  dialog.value = true
}

watch(() => form.value.company, (val, old) => {
  // When company changes in the form, clear division (it may no longer match)
  if (!editing.value && val !== old) {
    form.value.division = null
  }
})

watch(() => props.companyFilter, () => void load())

async function openEdit(row: AdminUser) {
  // The list endpoint omits first_name/last_name/email/phone/preferred_language;
  // since the admin API uses PUT (not PATCH), saving without fetching detail
  // would wipe those fields to their default. Always hydrate from /<id>/.
  let full: AdminUser
  try {
    const { data } = await adminApi.users.get(row.id)
    full = data
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string' ? detail : 'No se pudo cargar el usuario.'
    $q.notify({ type: 'negative', message: msg })
    return
  }
  editing.value = full
  form.value = { ...full, password: '' }
  dialog.value = true
}

async function save() {
  saving.value = true
  try {
    const payload = { ...form.value }
    if (!payload.password) delete payload.password
    if (editing.value) {
      await adminApi.users.update(editing.value.id, payload)
      $q.notify({ type: 'positive', message: 'Usuario actualizado' })
    } else {
      await adminApi.users.create(payload)
      $q.notify({ type: 'positive', message: 'Usuario creado' })
    }
    dialog.value = false
    await load()
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string' ? detail : JSON.stringify(detail || 'Error')
    $q.notify({ type: 'negative', message: msg })
  } finally {
    saving.value = false
  }
}

async function remove(row: AdminUser) {
  $q.dialog({ title: 'Eliminar usuario', message: `¿Eliminar "${row.username}"?`, cancel: true, persistent: true }).onOk(async () => {
    await adminApi.users.remove(row.id)
    await load()
  })
}

function openReset(row: AdminUser) {
  resetTarget.value = row
  resetPassword.value = ''
  resetDialog.value = true
}

async function doReset() {
  if (!resetTarget.value || !resetPassword.value) return
  try {
    await adminApi.users.resetPassword(resetTarget.value.id, resetPassword.value)
    $q.notify({ type: 'positive', message: 'Contraseña restablecida' })
    resetDialog.value = false
  } catch (err: any) {
    $q.notify({ type: 'negative', message: err?.response?.data?.password?.[0] || 'Error' })
  }
}

async function impersonate(row: AdminUser) {
  if (row.role === 'PLATFORM_ADMIN') return
  $q.dialog({
    title: 'Ver como ' + row.username,
    message: `Se te registrará como ${row.username} temporalmente. Todo lo que hagas quedará en el audit log con tu nombre como "impersonated_by". ¿Continuar?`,
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      const { data } = await apiClient.post<any>(`/admin/users/${row.id}/impersonate/`)
      // Save the admin's own tokens in sessionStorage so we can restore later
      sessionStorage.setItem('impersonation_admin_access', localStorage.getItem('access_token') || '')
      sessionStorage.setItem('impersonation_admin_refresh', localStorage.getItem('refresh_token') || '')
      sessionStorage.setItem('impersonation_target', JSON.stringify(data.target_user))

      // Swap tokens
      setStoredTokens(data.access, data.refresh)
      // Reload the user in the auth store
      await authStore.fetchUser()
      $q.notify({ type: 'positive', message: `Ahora ves la plataforma como ${row.username}` })
      // Navigate to the target user's landing (tenant dashboard)
      router.push({ name: 'dashboard' })
    } catch (err: any) {
      $q.notify({ type: 'negative', message: err?.response?.data?.detail || 'Error al impersonar' })
    }
  })
}

onMounted(load)
</script>

<template>
  <q-card flat bordered>
    <q-card-section class="row items-center q-gutter-sm">
      <div class="text-subtitle1 text-weight-bold">Usuarios</div>
      <q-space />
      <q-btn color="primary" icon="person_add" label="Nuevo usuario" no-caps @click="openCreate" />
    </q-card-section>
    <q-separator />
    <q-table :rows="rows" :columns="columns" row-key="id" :loading="loading" flat dense :pagination="{ rowsPerPage: 25 }">
      <template #body-cell-actions="props">
        <q-td :props="props" align="right">
          <q-btn
            v-if="props.row.role !== 'PLATFORM_ADMIN'"
            flat dense round icon="visibility" color="deep-orange"
            @click="impersonate(props.row)"
          >
            <q-tooltip>Ver como este usuario</q-tooltip>
          </q-btn>
          <q-btn flat dense round icon="lock_reset" @click="openReset(props.row)">
            <q-tooltip>Restablecer contraseña</q-tooltip>
          </q-btn>
          <q-btn flat dense round icon="edit" @click="openEdit(props.row)" />
          <q-btn flat dense round icon="delete" color="negative" @click="remove(props.row)" />
        </q-td>
      </template>
    </q-table>

    <q-dialog v-model="dialog" persistent>
      <q-card style="min-width: 500px">
        <q-card-section>
          <div class="text-h6">{{ editing ? 'Editar usuario' : 'Nuevo usuario' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="form.username" label="Usuario *" outlined dense :disable="!!editing" />
          <q-input v-model="form.email" label="Email *" outlined dense type="email" />
          <div class="row q-col-gutter-sm">
            <q-input class="col" v-model="form.first_name" label="Nombre" outlined dense />
            <q-input class="col" v-model="form.last_name" label="Apellido" outlined dense />
          </div>
          <q-input
            v-model="form.password"
            :label="editing ? 'Nueva contraseña (opcional)' : 'Contraseña *'"
            outlined dense type="password"
          />
          <q-select v-model="form.role" :options="roleOptions" label="Rol *" outlined dense />
          <q-select
            v-if="!companyFilter"
            v-model="form.company"
            :options="companies.map(c => ({ label: `${c.code} - ${c.name}`, value: c.id }))"
            emit-value map-options clearable
            label="Empresa" outlined dense
          />
          <q-select
            v-model="form.division"
            :options="divisionsForForm.map(d => ({ label: `${d.code} - ${d.name}`, value: d.id }))"
            emit-value map-options clearable
            label="División" outlined dense
            :disable="!form.company"
            :hint="form.company ? '' : 'Selecciona una empresa primero'"
          />
          <q-input v-model="form.employee_code" label="Código empleado" outlined dense />
          <q-input v-model="form.phone" label="Teléfono" outlined dense />
          <q-toggle v-model="form.is_active" label="Activo" />
          <q-toggle v-model="form.is_field_worker" label="Trabajador de terreno" />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" :loading="saving" @click="save" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="resetDialog" persistent>
      <q-card style="min-width: 360px">
        <q-card-section>
          <div class="text-h6">Restablecer contraseña</div>
          <div class="text-caption text-grey-7">{{ resetTarget?.username }}</div>
        </q-card-section>
        <q-card-section>
          <q-input v-model="resetPassword" type="password" label="Nueva contraseña" outlined dense />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Restablecer" @click="doReset" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-card>
</template>
