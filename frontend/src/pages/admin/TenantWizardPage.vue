<script setup lang="ts">
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'

interface AreaSpec { code: string; name: string }

const $q = useQuasar()
const router = useRouter()

const step = ref<'company' | 'division' | 'areas' | 'admin' | 'review'>('company')
const saving = ref(false)

const form = ref({
  company_code: '',
  company_name: '',
  industry: 'MINING',
  industry_profile: 'MINING_CRUSHING',
  timezone: 'America/Santiago',
  language: 'es',
  division_code: '',
  division_name: '',
  area_codes: [] as AreaSpec[],
  admin_username: '',
  admin_email: '',
  admin_first_name: '',
  admin_last_name: '',
  admin_password: '',
})

const profileOptions = [
  { label: 'Minería — Chancado', value: 'MINING_CRUSHING' },
  { label: 'Minería — Molienda', value: 'MINING_GRINDING' },
  { label: 'Minería — General', value: 'MINING_GENERAL' },
  { label: 'Sanitaria — Agua Potable + Alcantarillado', value: 'WATER_UTILITY' },
  { label: 'Otro', value: 'OTHER' },
]

const industryOptions = [
  { label: 'Minería', value: 'MINING' },
  { label: 'Energía', value: 'ENERGY' },
  { label: 'Manufactura', value: 'MANUFACTURING' },
  { label: 'Construcción', value: 'CONSTRUCTION' },
  { label: 'Agua y Saneamiento', value: 'WATER_SANITATION' },
  { label: 'Otro', value: 'OTHER' },
]

const CRUSHING_TEMPLATE: AreaSpec[] = [
  { code: 'CHP', name: 'Chancado Primario' },
  { code: 'CHS', name: 'Chancado Secundario' },
  { code: 'CHT', name: 'Chancado Terciario' },
  { code: 'CIN', name: 'Transporte (Cintas)' },
]

function applyTemplate() {
  form.value.area_codes = [...CRUSHING_TEMPLATE]
}

function addArea() {
  form.value.area_codes.push({ code: '', name: '' })
}

function removeArea(idx: number) {
  form.value.area_codes.splice(idx, 1)
}

function validateCompany() {
  if (!form.value.company_code.trim() || !form.value.company_name.trim()) {
    $q.notify({ type: 'negative', message: 'Código y nombre de empresa son obligatorios.' })
    return false
  }
  return true
}
function validateDivision() {
  if (!form.value.division_code.trim() || !form.value.division_name.trim()) {
    $q.notify({ type: 'negative', message: 'Código y nombre de división son obligatorios.' })
    return false
  }
  return true
}
function validateAdmin() {
  if (!form.value.admin_username.trim() || !form.value.admin_email.trim()) {
    $q.notify({ type: 'negative', message: 'Usuario y email son obligatorios.' })
    return false
  }
  if (form.value.admin_password.length < 8) {
    $q.notify({ type: 'negative', message: 'La contraseña debe tener al menos 8 caracteres.' })
    return false
  }
  return true
}

function next(target: typeof step.value) {
  if (step.value === 'company' && !validateCompany()) return
  if (step.value === 'division' && !validateDivision()) return
  if (step.value === 'admin' && !validateAdmin()) return
  step.value = target
}

async function submit() {
  if (!validateCompany() || !validateDivision() || !validateAdmin()) return
  saving.value = true
  try {
    const { data } = await apiClient.post<any>('/admin/tenants/bootstrap/', form.value)
    $q.notify({ type: 'positive', message: `Empresa ${data.company.code} creada con éxito` })
    router.push({ name: 'admin-tenant', params: { id: data.company.id } })
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al crear el tenant' })
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'admin' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="add_business" class="q-mr-sm" />
        Nuevo cliente (wizard)
      </div>
    </div>

    <q-stepper v-model="step" color="primary" animated header-nav>
      <q-step name="company" title="Empresa" icon="business" :done="step !== 'company'">
        <div class="q-gutter-md">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.company_code" label="Código *" outlined />
            </div>
            <div class="col-12 col-md-8">
              <q-input v-model="form.company_name" label="Nombre *" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-select v-model="form.industry" :options="industryOptions" emit-value map-options label="Industria" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-select v-model="form.industry_profile" :options="profileOptions" emit-value map-options label="Perfil" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.timezone" label="Zona horaria" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.language" label="Idioma" outlined />
            </div>
          </div>
        </div>
        <q-stepper-navigation>
          <q-btn color="primary" label="Siguiente" no-caps @click="next('division')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="division" title="División" icon="account_tree" :done="['areas', 'admin', 'review'].includes(step)">
        <div class="q-gutter-md">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.division_code" label="Código *" outlined />
            </div>
            <div class="col-12 col-md-8">
              <q-input v-model="form.division_name" label="Nombre *" outlined />
            </div>
          </div>
          <div class="text-caption text-grey-7">
            Puedes agregar más divisiones después desde Administración → Divisiones.
          </div>
        </div>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'company'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('areas')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="areas" title="Áreas" icon="map" :done="['admin', 'review'].includes(step)">
        <div class="row items-center q-mb-sm">
          <div class="text-subtitle2">Áreas iniciales ({{ form.area_codes.length }})</div>
          <q-space />
          <q-btn flat dense no-caps icon="view_list" label="Plantilla Chancado" @click="applyTemplate" />
          <q-btn color="primary" icon="add" dense no-caps label="Agregar" class="q-ml-sm" @click="addArea" />
        </div>
        <q-list separator>
          <q-item v-for="(area, idx) in form.area_codes" :key="idx">
            <q-item-section>
              <div class="row q-col-gutter-sm">
                <q-input v-model="area.code" class="col-4" label="Código" outlined dense />
                <q-input v-model="area.name" class="col-8" label="Nombre" outlined dense />
              </div>
            </q-item-section>
            <q-item-section side>
              <q-btn flat dense round icon="delete" color="negative" @click="removeArea(idx)" />
            </q-item-section>
          </q-item>
          <q-item v-if="!form.area_codes.length">
            <q-item-section class="text-grey-6 text-center">Sin áreas. Puedes saltarte este paso y agregarlas después.</q-item-section>
          </q-item>
        </q-list>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'division'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="step = 'admin'" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="admin" title="Administrador" icon="person_add" :done="step === 'review'">
        <div class="q-gutter-md">
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-6">
              <q-input v-model="form.admin_username" label="Usuario *" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.admin_email" label="Email *" type="email" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.admin_first_name" label="Nombre" outlined />
            </div>
            <div class="col-12 col-md-6">
              <q-input v-model="form.admin_last_name" label="Apellido" outlined />
            </div>
            <div class="col-12">
              <q-input v-model="form.admin_password" label="Contraseña temporal *" type="password" outlined hint="Mínimo 8 caracteres. El cliente deberá cambiarla en el primer login." />
            </div>
          </div>
          <q-banner class="bg-blue-1 text-blue-10" rounded>
            <template #avatar><q-icon name="info" /></template>
            Se creará con rol SUPERINTENDENT asociado a la empresa y división del wizard.
          </q-banner>
        </div>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'areas'" />
          <q-btn color="primary" label="Siguiente" class="q-ml-sm" no-caps @click="next('review')" />
        </q-stepper-navigation>
      </q-step>

      <q-step name="review" title="Revisión" icon="check_circle">
        <q-list bordered separator>
          <q-item>
            <q-item-section>
              <q-item-label caption>Empresa</q-item-label>
              <q-item-label>{{ form.company_code }} — {{ form.company_name }} ({{ form.industry_profile }})</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>División</q-item-label>
              <q-item-label>{{ form.division_code }} — {{ form.division_name }}</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Áreas</q-item-label>
              <q-item-label>{{ form.area_codes.length }} áreas</q-item-label>
            </q-item-section>
          </q-item>
          <q-item>
            <q-item-section>
              <q-item-label caption>Administrador</q-item-label>
              <q-item-label>{{ form.admin_username }} · {{ form.admin_email }}</q-item-label>
            </q-item-section>
          </q-item>
        </q-list>
        <q-stepper-navigation>
          <q-btn flat label="Atrás" no-caps @click="step = 'admin'" />
          <q-btn color="primary" label="Crear empresa" class="q-ml-sm" :loading="saving" no-caps @click="submit" />
        </q-stepper-navigation>
      </q-step>
    </q-stepper>
  </div>
</template>
