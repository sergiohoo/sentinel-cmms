<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import apiClient from '@/api/client'
import equipmentApi from '@/api/equipment'
import PhotoInput from '@/components/common/PhotoInput.vue'

type AreaOption = { id: string; code: string; name: string; division_name?: string; division?: string }

interface ComponentRow {
  id?: string
  code: string
  name: string
  part_number?: string | null
  description?: string | null
  is_replaceable: boolean
}

interface EquipmentForm {
  area: string | null
  system_category: string | null
  name: string
  code: string
  serial_number: string
  brand: string
  model: string
  manufacturer: string
  description: string
  year_manufactured: number | null
  year_installed: number | null
  criticality: 'A_CRITICAL' | 'B_IMPORTANT' | 'C_GENERAL'
  status: 'OPERATIONAL' | 'DEGRADED' | 'OUT_OF_SERVICE' | 'DECOMMISSIONED'
  rated_power: string
  rated_capacity: string
  operating_conditions: string
  qr_code: string
  components: ComponentRow[]
}

const $q = useQuasar()
const route = useRoute()
const router = useRouter()

const isEdit = computed(() => !!route.params.id)
const equipmentId = computed(() => route.params.id as string | undefined)

const areas = ref<AreaOption[]>([])
const loading = ref(false)
const saving = ref(false)
const formRef = ref<any>(null)
const photoBlob = ref<Blob | null>(null)
const existingPhotoUrl = ref<string | null>(null)

const form = ref<EquipmentForm>({
  area: null,
  system_category: null,
  name: '',
  code: '',
  serial_number: '',
  brand: '',
  model: '',
  manufacturer: '',
  description: '',
  year_manufactured: null,
  year_installed: null,
  criticality: 'C_GENERAL',
  status: 'OPERATIONAL',
  rated_power: '',
  rated_capacity: '',
  operating_conditions: '',
  qr_code: '',
  components: [],
})

const criticalityOptions = [
  { label: 'A - Crítico', value: 'A_CRITICAL' },
  { label: 'B - Importante', value: 'B_IMPORTANT' },
  { label: 'C - General', value: 'C_GENERAL' },
]

const statusOptions = [
  { label: 'Operacional', value: 'OPERATIONAL' },
  { label: 'Degradado', value: 'DEGRADED' },
  { label: 'Fuera de servicio', value: 'OUT_OF_SERVICE' },
  { label: 'Dado de baja', value: 'DECOMMISSIONED' },
]

const areaOptions = computed(() =>
  areas.value.map(a => ({
    label: `${a.code} — ${a.name}${a.division_name ? ' (' + a.division_name + ')' : ''}`,
    value: a.id,
  })),
)

async function loadAreas() {
  const { data } = await apiClient.get<{ results?: AreaOption[] } | AreaOption[]>('/areas/')
  areas.value = Array.isArray(data) ? data : (data.results || [])
}

async function loadEquipment(id: string) {
  loading.value = true
  try {
    const { data } = await equipmentApi.get(id)
    const d = data as any
    form.value = {
      area: d.area ?? null,
      system_category: d.system_category?.id ?? null,
      name: d.name ?? '',
      code: d.code ?? '',
      serial_number: d.serial_number ?? '',
      brand: d.brand ?? '',
      model: d.model ?? '',
      manufacturer: d.manufacturer ?? '',
      description: d.description ?? '',
      year_manufactured: d.year_manufactured ?? null,
      year_installed: d.year_installed ?? null,
      criticality: d.criticality ?? 'C_GENERAL',
      status: d.status ?? 'OPERATIONAL',
      rated_power: d.rated_power ?? '',
      rated_capacity: d.rated_capacity ?? '',
      operating_conditions: d.operating_conditions ?? '',
      qr_code: d.qr_code ?? '',
      components: (d.components || []).map((c: any) => ({
        id: c.id,
        code: c.code,
        name: c.name,
        part_number: c.part_number,
        description: c.description,
        is_replaceable: c.is_replaceable ?? true,
      })),
    }
    existingPhotoUrl.value = d.photo || null
  } finally {
    loading.value = false
  }
}

function addComponent() {
  form.value.components.push({
    code: '',
    name: '',
    part_number: '',
    description: '',
    is_replaceable: true,
  })
}

function removeComponent(index: number) {
  form.value.components.splice(index, 1)
}

function toPayload() {
  const payload: Record<string, unknown> = { ...form.value }
  // Drop empty strings for optional numeric fields
  if (payload.year_manufactured === '' || payload.year_manufactured === null) {
    delete payload.year_manufactured
  }
  if (payload.year_installed === '' || payload.year_installed === null) {
    delete payload.year_installed
  }
  if (!payload.system_category) delete payload.system_category
  if (!payload.qr_code) delete payload.qr_code
  return payload
}

async function uploadPhoto(id: string) {
  if (!photoBlob.value) return
  const fd = new FormData()
  fd.append('photo', photoBlob.value, 'equipment.jpg')
  await apiClient.patch(`/equipment/${id}/`, fd, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

async function save() {
  const valid = await formRef.value?.validate()
  if (!valid) return
  if (!form.value.area) {
    $q.notify({ type: 'negative', message: 'Selecciona un área.' })
    return
  }
  saving.value = true
  try {
    const payload = toPayload()
    let savedId: string
    if (isEdit.value && equipmentId.value) {
      const { data } = await equipmentApi.update(equipmentId.value, payload)
      savedId = (data as any).id
      $q.notify({ type: 'positive', message: 'Equipo actualizado' })
    } else {
      const { data } = await equipmentApi.create(payload)
      savedId = (data as any).id
      $q.notify({ type: 'positive', message: 'Equipo creado' })
    }

    if (photoBlob.value) {
      try {
        await uploadPhoto(savedId)
      } catch {
        $q.notify({ type: 'warning', message: 'Equipo guardado, pero la foto no se pudo subir.' })
      }
    }

    router.push({ name: 'equipment-detail', params: { id: savedId } })
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

function cancel() {
  if (isEdit.value && equipmentId.value) {
    router.push({ name: 'equipment-detail', params: { id: equipmentId.value } })
  } else {
    router.push({ name: 'equipment' })
  }
}

onMounted(async () => {
  await loadAreas()
  if (isEdit.value && equipmentId.value) {
    await loadEquipment(equipmentId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="cancel" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        {{ isEdit ? 'Editar equipo' : 'Nuevo equipo' }}
      </div>
    </div>

    <q-form ref="formRef" @submit.prevent="save">
      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Información básica</div>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input
                v-model="form.code"
                label="Código *"
                outlined dense
                :disable="isEdit"
                :rules="[(v: string) => !!v || 'Requerido']"
              />
            </div>
            <div class="col-12 col-md-8">
              <q-input
                v-model="form.name"
                label="Nombre *"
                outlined dense
                :rules="[(v: string) => !!v || 'Requerido']"
              />
            </div>
            <div class="col-12 col-md-6">
              <q-select
                v-model="form.area"
                :options="areaOptions"
                emit-value map-options
                label="Área *"
                outlined dense
                :rules="[(v: string) => !!v || 'Requerido']"
              />
            </div>
            <div class="col-12 col-md-3">
              <q-select
                v-model="form.criticality"
                :options="criticalityOptions"
                emit-value map-options
                label="Criticidad"
                outlined dense
              />
            </div>
            <div class="col-12 col-md-3">
              <q-select
                v-model="form.status"
                :options="statusOptions"
                emit-value map-options
                label="Estado"
                outlined dense
              />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.brand" label="Marca" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.model" label="Modelo" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.serial_number" label="N° de serie" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.manufacturer" label="Fabricante" outlined dense />
            </div>
            <div class="col-6 col-md-2">
              <q-input v-model.number="form.year_manufactured" label="Año fabricación" type="number" outlined dense />
            </div>
            <div class="col-6 col-md-2">
              <q-input v-model.number="form.year_installed" label="Año instalación" type="number" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.qr_code" label="QR (auto si vacío)" outlined dense />
            </div>
            <div class="col-12">
              <q-input v-model="form.description" label="Descripción" type="textarea" autogrow outlined dense />
            </div>
            <div class="col-12 col-md-6">
              <PhotoInput
                v-model="photoBlob"
                label="Foto del equipo"
                :existing-url="existingPhotoUrl"
              />
            </div>
          </div>
        </q-card-section>
      </q-card>

      <q-card class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle1 text-weight-bold q-mb-md">Especificaciones técnicas</div>
          <div class="row q-col-gutter-md">
            <div class="col-12 col-md-4">
              <q-input v-model="form.rated_power" label="Potencia nominal" outlined dense />
            </div>
            <div class="col-12 col-md-4">
              <q-input v-model="form.rated_capacity" label="Capacidad nominal" outlined dense />
            </div>
            <div class="col-12">
              <q-input v-model="form.operating_conditions" label="Condiciones operacionales" type="textarea" autogrow outlined dense />
            </div>
          </div>
        </q-card-section>
      </q-card>

      <q-card class="q-mb-md">
        <q-card-section>
          <div class="row items-center q-mb-md">
            <div class="text-subtitle1 text-weight-bold">Componentes</div>
            <q-space />
            <q-btn
              color="primary"
              icon="add"
              label="Agregar componente"
              no-caps
              dense
              @click="addComponent"
            />
          </div>
          <div v-if="!form.components.length" class="text-grey-6 q-pa-md text-center">
            Sin componentes. Agrega uno con el botón de arriba.
          </div>
          <div
            v-for="(comp, idx) in form.components"
            :key="idx"
            class="row q-col-gutter-sm q-mb-sm items-start"
          >
            <div class="col-12 col-md-2">
              <q-input v-model="comp.code" label="Código *" outlined dense />
            </div>
            <div class="col-12 col-md-3">
              <q-input v-model="comp.name" label="Nombre *" outlined dense />
            </div>
            <div class="col-12 col-md-2">
              <q-input v-model="comp.part_number" label="Part number" outlined dense />
            </div>
            <div class="col-12 col-md-3">
              <q-input v-model="comp.description" label="Descripción" outlined dense />
            </div>
            <div class="col-6 col-md-1">
              <q-toggle v-model="comp.is_replaceable" label="Reemp." />
            </div>
            <div class="col-6 col-md-1 text-right">
              <q-btn flat round icon="delete" color="negative" @click="removeComponent(idx)" />
            </div>
          </div>
        </q-card-section>
      </q-card>

      <div class="row q-gutter-sm">
        <q-btn flat label="Cancelar" @click="cancel" />
        <q-space />
        <q-btn color="primary" label="Guardar" type="submit" :loading="saving" no-caps />
      </div>
    </q-form>

    <q-inner-loading :showing="loading" />
  </div>
</template>
