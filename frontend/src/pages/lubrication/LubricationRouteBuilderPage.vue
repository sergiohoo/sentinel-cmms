<script setup lang="ts">
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'
import lubricationApi from '@/api/lubrication'

interface Division { id: string; code: string; name: string }
interface PointOption {
  id: string
  code: string
  name: string
  equipment_code?: string
  equipment_name?: string
  frequency_type?: string
}
interface RoutePoint {
  id?: string
  point: string
  order: number
  special_instructions?: string | null
}
interface RouteListItem {
  id: string
  code: string
  name: string
  division_name?: string
  frequency_type?: string
  estimated_duration_minutes?: number
  point_count?: number
  is_active?: boolean
}
interface RouteForm {
  id?: string
  division: string | null
  name: string
  code: string
  frequency_type: string
  estimated_duration_minutes: number
  is_active: boolean
  route_points: RoutePoint[]
}

const $q = useQuasar()
const router = useRouter()

const divisions = ref<Division[]>([])
const points = ref<PointOption[]>([])
const routes = ref<RouteListItem[]>([])
const selectedId = ref<string | null>(null)
const loading = ref(false)
const saving = ref(false)
const search = ref('')

const emptyRoute = (): RouteForm => ({
  division: null,
  name: '',
  code: '',
  frequency_type: 'WEEKLY',
  estimated_duration_minutes: 60,
  is_active: true,
  route_points: [],
})

const form = ref<RouteForm>(emptyRoute())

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

const divisionOptions = computed(() =>
  divisions.value.map(d => ({ label: `${d.code} — ${d.name}`, value: d.id })),
)

const pointsInRoute = computed(() => new Set(form.value.route_points.map(rp => rp.point)))

const availablePoints = computed(() =>
  points.value.filter(p => !pointsInRoute.value.has(p.id)),
)

const filteredRoutes = computed(() => {
  if (!search.value) return routes.value
  const needle = search.value.toLowerCase()
  return routes.value.filter(r =>
    r.name.toLowerCase().includes(needle) || r.code.toLowerCase().includes(needle),
  )
})

async function loadRefs() {
  const [divResp, pointsResp] = await Promise.all([
    apiClient.get<any>('/divisions/'),
    lubricationApi.listPoints({ page_size: 500 }),
  ])
  const d = divResp.data as any
  divisions.value = Array.isArray(d) ? d : (d.results || [])
  const p = pointsResp.data as any
  points.value = Array.isArray(p) ? p : (p.results || [])
}

async function loadRoutes() {
  const { data } = await lubricationApi.listRoutes({ page_size: 200 })
  const d = data as any
  routes.value = Array.isArray(d) ? d : (d.results || [])
}

async function loadRoute(id: string) {
  loading.value = true
  try {
    const { data } = await lubricationApi.getRoute(id)
    const d = data as any
    form.value = {
      id: d.id,
      division: d.division ?? null,
      name: d.name ?? '',
      code: d.code ?? '',
      frequency_type: d.frequency_type ?? 'WEEKLY',
      estimated_duration_minutes: d.estimated_duration_minutes ?? 60,
      is_active: d.is_active ?? true,
      route_points: (d.route_points || []).map((rp: any) => ({
        id: rp.id,
        point: rp.point?.id || rp.point,
        order: rp.order,
        special_instructions: rp.special_instructions,
      })),
    }
    selectedId.value = id
  } finally {
    loading.value = false
  }
}

function newRoute() {
  form.value = emptyRoute()
  selectedId.value = null
}

function addPointToRoute(pointId: string) {
  form.value.route_points.push({
    point: pointId,
    order: form.value.route_points.length + 1,
    special_instructions: '',
  })
}

function removePointFromRoute(idx: number) {
  form.value.route_points.splice(idx, 1)
  form.value.route_points.forEach((rp, i) => { rp.order = i + 1 })
}

function moveUp(idx: number) {
  if (idx === 0) return
  const arr = form.value.route_points
  ;[arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]]
  arr.forEach((rp, i) => { rp.order = i + 1 })
}

function moveDown(idx: number) {
  const arr = form.value.route_points
  if (idx >= arr.length - 1) return
  ;[arr[idx], arr[idx + 1]] = [arr[idx + 1], arr[idx]]
  arr.forEach((rp, i) => { rp.order = i + 1 })
}

function pointLabel(pointId: string): string {
  const p = points.value.find(x => x.id === pointId)
  if (!p) return pointId
  const eq = p.equipment_code ? `${p.equipment_code} — ` : ''
  return `${eq}${p.code} · ${p.name}`
}

async function save() {
  if (!form.value.division || !form.value.name.trim() || !form.value.code.trim()) {
    $q.notify({ type: 'negative', message: 'División, nombre y código son obligatorios.' })
    return
  }
  saving.value = true
  try {
    const payload = { ...form.value }
    if (selectedId.value) {
      await lubricationApi.updateRoute(selectedId.value, payload as any)
      $q.notify({ type: 'positive', message: 'Ruta actualizada' })
    } else {
      const { data } = await lubricationApi.createRoute(payload as any)
      selectedId.value = (data as any).id
      form.value.id = (data as any).id
      $q.notify({ type: 'positive', message: 'Ruta creada' })
    }
    await loadRoutes()
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : JSON.stringify(v)}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar' })
  } finally {
    saving.value = false
  }
}

async function removeRoute() {
  if (!selectedId.value) return
  $q.dialog({
    title: 'Eliminar ruta', message: `¿Eliminar "${form.value.name}"?`, cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await lubricationApi.deleteRoute(selectedId.value!)
      $q.notify({ type: 'positive', message: 'Ruta eliminada' })
      newRoute()
      await loadRoutes()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

onMounted(async () => {
  await Promise.all([loadRefs(), loadRoutes()])
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-md">
      <q-btn flat round icon="arrow_back" @click="router.push({ name: 'lubrication' })" />
      <div class="text-h5 text-weight-bold q-ml-sm">
        <q-icon name="route" class="q-mr-sm" />
        Constructor de rutas de lubricación
      </div>
    </div>

    <div class="row q-col-gutter-md">
      <!-- Left: route list -->
      <div class="col-12 col-md-3">
        <q-card>
          <q-card-section class="row items-center q-gutter-sm">
            <div class="text-subtitle1 text-weight-bold">Rutas</div>
            <q-space />
            <q-btn color="primary" icon="add" dense no-caps label="Nueva" @click="newRoute" />
          </q-card-section>
          <q-separator />
          <q-card-section>
            <q-input v-model="search" dense outlined placeholder="Buscar..." clearable>
              <template #prepend><q-icon name="search" /></template>
            </q-input>
          </q-card-section>
          <q-list separator>
            <q-item
              v-for="r in filteredRoutes"
              :key="r.id"
              clickable
              :active="selectedId === r.id"
              active-class="bg-blue-1 text-primary"
              @click="loadRoute(r.id)"
            >
              <q-item-section>
                <q-item-label>{{ r.code }}</q-item-label>
                <q-item-label caption>
                  {{ r.name }} · {{ r.point_count || 0 }} puntos · {{ r.estimated_duration_minutes }} min
                </q-item-label>
              </q-item-section>
            </q-item>
            <q-item v-if="!filteredRoutes.length">
              <q-item-section class="text-grey-6 text-center">Sin rutas</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </div>

      <!-- Middle: route editor -->
      <div class="col-12 col-md-5">
        <q-card>
          <q-card-section class="row items-center">
            <div class="text-subtitle1 text-weight-bold">
              {{ selectedId ? 'Editar ruta' : 'Nueva ruta' }}
            </div>
            <q-space />
            <q-btn v-if="selectedId" flat dense color="negative" icon="delete" label="Eliminar" no-caps @click="removeRoute" />
          </q-card-section>
          <q-separator />
          <q-card-section class="q-gutter-sm">
            <q-select
              v-model="form.division"
              :options="divisionOptions"
              emit-value map-options
              label="División *" outlined dense
            />
            <div class="row q-col-gutter-sm">
              <q-input v-model="form.code" class="col" label="Código *" outlined dense />
              <q-input v-model="form.name" class="col-7" label="Nombre *" outlined dense />
            </div>
            <div class="row q-col-gutter-sm">
              <q-select
                v-model="form.frequency_type"
                :options="frequencyOptions"
                emit-value map-options
                class="col"
                label="Frecuencia" outlined dense
              />
              <q-input v-model.number="form.estimated_duration_minutes" class="col" label="Duración (min)" type="number" outlined dense />
            </div>
            <q-toggle v-model="form.is_active" label="Activa" />
          </q-card-section>

          <q-separator />

          <q-card-section>
            <div class="text-subtitle2 text-weight-bold q-mb-sm">
              Puntos en la ruta ({{ form.route_points.length }})
            </div>
            <div v-if="!form.route_points.length" class="text-grey-6 text-center q-pa-md">
              Arrastra o agrega puntos desde la lista de la derecha.
            </div>
            <q-list separator>
              <q-item v-for="(rp, idx) in form.route_points" :key="idx">
                <q-item-section avatar>
                  <q-avatar color="primary" text-color="white" size="32px">{{ rp.order }}</q-avatar>
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ pointLabel(rp.point) }}</q-item-label>
                  <q-input
                    v-model="rp.special_instructions"
                    dense borderless placeholder="Instrucciones especiales..."
                    class="q-mt-xs"
                  />
                </q-item-section>
                <q-item-section side>
                  <div class="row q-gutter-xs">
                    <q-btn flat dense round icon="arrow_upward" size="sm" :disable="idx === 0" @click="moveUp(idx)" />
                    <q-btn flat dense round icon="arrow_downward" size="sm" :disable="idx === form.route_points.length - 1" @click="moveDown(idx)" />
                    <q-btn flat dense round icon="close" size="sm" color="negative" @click="removePointFromRoute(idx)" />
                  </div>
                </q-item-section>
              </q-item>
            </q-list>
          </q-card-section>

          <q-separator />
          <q-card-actions align="right">
            <q-btn flat label="Cancelar" no-caps @click="newRoute" />
            <q-btn color="primary" label="Guardar" no-caps :loading="saving" @click="save" />
          </q-card-actions>
        </q-card>
      </div>

      <!-- Right: available points -->
      <div class="col-12 col-md-4">
        <q-card>
          <q-card-section>
            <div class="text-subtitle1 text-weight-bold">Puntos disponibles ({{ availablePoints.length }})</div>
            <div class="text-caption text-grey-6">Click para agregar a la ruta</div>
          </q-card-section>
          <q-separator />
          <q-list separator dense style="max-height: 600px; overflow-y: auto;">
            <q-item
              v-for="p in availablePoints"
              :key="p.id"
              clickable
              @click="addPointToRoute(p.id)"
            >
              <q-item-section>
                <q-item-label class="text-weight-medium">{{ p.code }}</q-item-label>
                <q-item-label caption>
                  {{ p.equipment_code }} · {{ p.name }}
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <q-icon name="add_circle" color="primary" />
              </q-item-section>
            </q-item>
            <q-item v-if="!availablePoints.length">
              <q-item-section class="text-grey-6 text-center">Todos los puntos están en esta ruta</q-item-section>
            </q-item>
          </q-list>
        </q-card>
      </div>
    </div>

    <q-inner-loading :showing="loading" />
  </div>
</template>
