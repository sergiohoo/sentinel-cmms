<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import equipmentApi from '@/api/equipment'
import inventoryApi from '@/api/inventory'

interface EquipmentOption {
  id: string
  code: string
  name: string
}

interface SparePartForm {
  sku: string
  external_id: string
  sku_erp: string
  part_number: string
  name: string
  description: string
  category: string
  unit_of_measure: 'UNIT' | 'LITER' | 'METER' | 'KG' | 'SET'
  criticality: 'A' | 'B' | 'C'
  unit_cost: string
  lead_time_days: number
  compatible_equipment: string[]
}

const $q = useQuasar()
const route = useRoute()
const router = useRouter()

const isEdit = computed(() => !!route.params.id)
const partId = computed(() => route.params.id as string | undefined)

const loading = ref(false)
const saving = ref(false)
const equipmentList = ref<EquipmentOption[]>([])

const form = ref<SparePartForm>({
  sku: '',
  external_id: '',
  sku_erp: '',
  part_number: '',
  name: '',
  description: '',
  category: '',
  unit_of_measure: 'UNIT',
  criticality: 'C',
  unit_cost: '0',
  lead_time_days: 30,
  compatible_equipment: [],
})

const uomOptions = [
  { label: 'Unidad', value: 'UNIT' },
  { label: 'Litro', value: 'LITER' },
  { label: 'Metro', value: 'METER' },
  { label: 'Kilogramo', value: 'KG' },
  { label: 'Juego', value: 'SET' },
]

const critOptions = [
  { label: 'A — Crítico', value: 'A' },
  { label: 'B — Importante', value: 'B' },
  { label: 'C — General', value: 'C' },
]

const equipmentOptions = computed(() =>
  equipmentList.value.map(e => ({ label: `${e.code} — ${e.name}`, value: e.id })),
)

async function loadEquipment() {
  const { data } = await equipmentApi.list({ page_size: 500 })
  equipmentList.value = (data.results || []) as any
}

async function loadPart(id: string) {
  loading.value = true
  try {
    const { data } = await inventoryApi.getSparePart(id)
    const d = data as any
    form.value = {
      sku: d.sku ?? '',
      external_id: d.external_id ?? '',
      sku_erp: d.sku_erp ?? '',
      part_number: d.part_number ?? '',
      name: d.name ?? '',
      description: d.description ?? '',
      category: d.category ?? '',
      unit_of_measure: d.unit_of_measure ?? 'UNIT',
      criticality: d.criticality ?? 'C',
      unit_cost: d.unit_cost ? String(d.unit_cost) : '0',
      lead_time_days: d.lead_time_days ?? 30,
      compatible_equipment: (d.compatible_equipment_list || []).map((e: any) => e.id),
    }
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!form.value.sku.trim() || !form.value.name.trim() || !form.value.category.trim()) {
    $q.notify({ type: 'negative', message: 'SKU, nombre y categoría son obligatorios.' })
    return
  }
  saving.value = true
  try {
    const payload = { ...form.value }
    if (isEdit.value && partId.value) {
      await inventoryApi.updateSparePart(partId.value, payload)
      $q.notify({ type: 'positive', message: 'Repuesto actualizado' })
    } else {
      await inventoryApi.createSparePart(payload)
      $q.notify({ type: 'positive', message: 'Repuesto creado' })
    }
    router.push({ name: 'inventory' })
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
  await loadEquipment()
  if (isEdit.value && partId.value) {
    await loadPart(partId.value)
  }
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'inventory' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        {{ isEdit ? 'Editar repuesto' : 'Nuevo repuesto' }}
      </div>
    </div>

    <q-card>
      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Identificación</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-4">
            <q-input v-model="form.sku" label="SKU *" outlined dense :disable="isEdit" />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model="form.part_number" label="Part number *" outlined dense />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model="form.sku_erp" label="SKU ERP (SAP)" outlined dense />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model="form.external_id" label="ID externo" outlined dense />
          </div>
          <div class="col-12 col-md-8">
            <q-input v-model="form.name" label="Nombre *" outlined dense />
          </div>
          <div class="col-12">
            <q-input v-model="form.description" label="Descripción" type="textarea" autogrow outlined dense />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Clasificación</div>
        <div class="row q-col-gutter-md">
          <div class="col-12 col-md-4">
            <q-input v-model="form.category" label="Categoría *" outlined dense />
          </div>
          <div class="col-12 col-md-4">
            <q-select
              v-model="form.unit_of_measure"
              :options="uomOptions"
              emit-value map-options
              label="Unidad de medida"
              outlined dense
            />
          </div>
          <div class="col-12 col-md-4">
            <q-select
              v-model="form.criticality"
              :options="critOptions"
              emit-value map-options
              label="Criticidad"
              outlined dense
            />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model="form.unit_cost" label="Costo unitario" type="number" step="0.01" outlined dense />
          </div>
          <div class="col-12 col-md-4">
            <q-input v-model.number="form.lead_time_days" label="Lead time (días)" type="number" outlined dense />
          </div>
        </div>
      </q-card-section>

      <q-separator />

      <q-card-section>
        <div class="text-subtitle1 text-weight-bold q-mb-md">Equipos compatibles</div>
        <q-select
          v-model="form.compatible_equipment"
          :options="equipmentOptions"
          emit-value map-options multiple use-chips
          label="Equipos que usan este repuesto"
          outlined dense
        />
      </q-card-section>

      <q-separator />

      <q-card-actions align="right">
        <q-btn flat label="Cancelar" no-caps @click="router.push({ name: 'inventory' })" />
        <q-btn color="primary" label="Guardar" no-caps :loading="saving" @click="save" />
      </q-card-actions>
    </q-card>

    <q-inner-loading :showing="loading" />
  </div>
</template>
