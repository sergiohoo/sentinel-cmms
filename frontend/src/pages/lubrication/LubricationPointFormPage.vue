<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import equipmentApi from '@/api/equipment'
import lubricationApi from '@/api/lubrication'

interface EquipmentOption { id: string; code: string; name: string }
interface LubricantOption { id: string; name: string; brand: string; specification: string }

const $q = useQuasar()
const route = useRoute()
const router = useRouter()

const isEdit = computed(() => !!route.params.id)
const pointId = computed(() => route.params.id as string | undefined)

const equipmentList = ref<EquipmentOption[]>([])
const lubricants = ref<LubricantOption[]>([])
const loading = ref(false)
const saving = ref(false)

const form = ref({
  equipment: '' as string,
  component: null as string | null,
  name: '',
  code: '',
  lubricant: '' as string,
  method: 'GREASE_GUN_MANUAL',
  quantity: '0',
  quantity_unit: 'g',
  total_capacity: '' as string,
  frequency_type: 'WEEKLY',
  frequency_days: 7 as number | null,
  access_instructions: '',
  requires_equipment_stopped: false,
  safety_notes: '',
  is_active: true,
})

const methodOptions = [
  { label: 'Sistema centralizado', value: 'PUMP_CENTRALIZED' },
  { label: 'Pistola manual', value: 'GREASE_GUN_MANUAL' },
  { label: 'Pistola automática', value: 'GREASE_GUN_AUTO' },
  { label: 'Baño de aceite', value: 'OIL_BATH' },
  { label: 'Goteo', value: 'DRIP' },
  { label: 'Salpique', value: 'SPLASH' },
  { label: 'Brocha', value: 'BRUSH' },
  { label: 'Spray', value: 'SPRAY' },
]

const frequencyOptions = [
  { label: 'Por turno', value: 'SHIFT' },
  { label: 'Diario', value: 'DAILY' },
  { label: 'Semanal', value: 'WEEKLY' },
  { label: 'Mensual', value: 'MONTHLY' },
  { label: 'Trimestral', value: 'QUARTERLY' },
  { label: 'Semestral', value: 'SEMIANNUAL' },
  { label: 'Anual', value: 'ANNUAL' },
  { label: 'Por condición', value: 'ON_CONDITION' },
]

const equipmentOptions = computed(() =>
  equipmentList.value.map(e => ({ label: `${e.code} — ${e.name}`, value: e.id })),
)

const lubricantOptions = computed(() =>
  lubricants.value.map(l => ({
    label: `${l.brand} ${l.name} (${l.specification})`,
    value: l.id,
  })),
)

async function loadRefs() {
  const [eqResp, lubResp] = await Promise.all([
    equipmentApi.list({ page_size: 500 }),
    lubricationApi.lubricants({ page_size: 200 }),
  ])
  equipmentList.value = (eqResp.data.results || []) as any
  const lData = lubResp.data as any
  lubricants.value = Array.isArray(lData) ? lData : (lData.results || [])
}

async function loadPoint(id: string) {
  loading.value = true
  try {
    const { data } = await lubricationApi.getPoint(id)
    const d = data as any
    form.value = {
      equipment: d.equipment ?? '',
      component: d.component ?? null,
      name: d.name ?? '',
      code: d.code ?? '',
      lubricant: d.lubricant?.id || d.lubricant || '',
      method: d.method ?? 'GREASE_GUN_MANUAL',
      quantity: d.quantity ? String(d.quantity) : '0',
      quantity_unit: d.quantity_unit ?? 'g',
      total_capacity: d.total_capacity ? String(d.total_capacity) : '',
      frequency_type: d.frequency_type ?? 'WEEKLY',
      frequency_days: d.frequency_days ?? 7,
      access_instructions: d.access_instructions ?? '',
      requires_equipment_stopped: d.requires_equipment_stopped ?? false,
      safety_notes: d.safety_notes ?? '',
      is_active: d.is_active ?? true,
    }
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!form.value.equipment || !form.value.lubricant || !form.value.code.trim() || !form.value.name.trim()) {
    $q.notify({ type: 'negative', message: 'Equipo, lubricante, código y nombre son obligatorios.' })
    return
  }
  saving.value = true
  try {
    const payload: any = { ...form.value }
    if (!payload.total_capacity) delete payload.total_capacity
    if (!payload.component) delete payload.component
    if (isEdit.value && pointId.value) {
      await lubricationApi.updatePoint(pointId.value, payload)
      $q.notify({ type: 'positive', message: 'Punto actualizado' })
    } else {
      await lubricationApi.createPoint(payload)
      $q.notify({ type: 'positive', message: 'Punto creado' })
    }
    router.push({ name: 'lubrication' })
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

onMounted(async () => {
  await loadRefs()
  if (isEdit.value && pointId.value) {
    await loadPoint(pointId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'lubrication' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="water_drop" class="q-mr-sm" />
        {{ isEdit ? 'Editar punto de lubricación' : 'Nuevo punto de lubricación' }}
      </div>
    </div>

    <q-card>
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Identificación</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-4">
            <q-input v-model="form.code" label="Código *" outlined dense :disable="isEdit" />
          </div>
          <div class="col-12 col-md-8">
            <q-input v-model="form.name" label="Nombre *" outlined dense />
          </div>
          <div class="col-12 col-md-6">
            <q-select
              v-model="form.equipment"
              :options="equipmentOptions"
              emit-value map-options use-input input-debounce="200"
              label="Equipo *"
              outlined dense
            />
          </div>
          <div class="col-12 col-md-6">
            <q-select
              v-model="form.lubricant"
              :options="lubricantOptions"
              emit-value map-options use-input input-debounce="200"
              label="Lubricante *"
              outlined dense
            />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Aplicación</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-4">
            <q-select
              v-model="form.method"
              :options="methodOptions"
              emit-value map-options
              label="Método"
              outlined dense
            />
          </div>
          <div class="col-6 col-md-3">
            <q-input v-model="form.quantity" label="Cantidad *" type="number" step="0.01" outlined dense />
          </div>
          <div class="col-6 col-md-2">
            <q-input v-model="form.quantity_unit" label="Unidad" outlined dense placeholder="g, ml, L" />
          </div>
          <div class="col-12 col-md-3">
            <q-input v-model="form.total_capacity" label="Capacidad total" type="number" step="0.01" outlined dense />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Frecuencia</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-6">
            <q-select
              v-model="form.frequency_type"
              :options="frequencyOptions"
              emit-value map-options
              label="Tipo de frecuencia"
              outlined dense
            />
          </div>
          <div class="col-12 col-md-6">
            <q-input v-model.number="form.frequency_days" label="Días entre aplicaciones" type="number" outlined dense />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Acceso y seguridad</div>
        <q-input v-model="form.access_instructions" label="Instrucciones de acceso" type="textarea" autogrow outlined dense class="q-mb-sm" />
        <q-input v-model="form.safety_notes" label="Notas de seguridad" type="textarea" autogrow outlined dense class="q-mb-sm" />
        <div class="row q-gutter-md items-center">
          <q-toggle v-model="form.requires_equipment_stopped" label="Requiere equipo detenido" />
          <q-toggle v-model="form.is_active" label="Activo" />
        </div>
      </q-card-section>

      <q-separator />
      <q-card-actions align="right">
        <q-btn flat label="Cancelar" no-caps @click="router.push({ name: 'lubrication' })" />
        <q-btn color="primary" label="Guardar" no-caps :loading="saving" @click="save" />
      </q-card-actions>
    </q-card>

    <q-inner-loading :showing="loading" />
  </div>
</template>
