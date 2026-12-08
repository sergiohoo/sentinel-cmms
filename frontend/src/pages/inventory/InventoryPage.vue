<script setup lang="ts">
import { useQuasar, type QTableColumn } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import apiClient from '@/api/client'
import inventoryApi from '@/api/inventory'
import { useAuthStore } from '@/stores/auth'
import { useStockLevelStore, type StockLevel } from '@/stores/stockLevels'
import type { SparePart, StockAlert } from '@/types/domain'

interface Division { id: string; code: string; name: string }
interface Warehouse { id: string; code: string; name: string; division: string; division_name?: string; location_description?: string | null }
interface StockMovement {
  id: string
  spare_part: string
  spare_part_sku: string
  spare_part_name: string
  warehouse: string
  warehouse_name: string
  movement_type: string
  quantity: string | number
  performed_at: string
  performed_by_name?: string | null
  reference?: string | null
  notes?: string | null
}
const { t, locale } = useI18n()
const $q = useQuasar()
const router = useRouter()
const authStore = useAuthStore()

const canEdit = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'SUPERVISOR', 'PLANNER'].includes(authStore.userRole || ''),
)
// Stage 7: reorder-config (min/max/reorder/bin) requires PLANNER+; SUPERVISOR excluded.
const canEditReorder = computed(() =>
  ['PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER'].includes(authStore.userRole || ''),
)

const stockLevelStore = useStockLevelStore()

const loading = ref(true)
const errorMessage = ref('')
const spareParts = ref<SparePart[]>([])
const totalParts = ref(0)
const alerts = ref<StockAlert[]>([])
const warehouses = ref<Warehouse[]>([])
const divisions = ref<Division[]>([])
const movements = ref<StockMovement[]>([])
const stockLevels = computed<StockLevel[]>(() => stockLevelStore.items)

const search = ref('')
const categoryFilter = ref<string | null>(null)
const tab = ref<'parts' | 'stock' | 'movements' | 'warehouses' | 'alerts'>('parts')
const categories = ref<Array<{ label: string; value: string | null }>>([])

const critColors: Record<string, string> = { A: 'negative', B: 'warning', C: 'grey' }

const movementTypeLabels: Record<string, string> = {
  IN_PURCHASE: 'Compra',
  IN_RETURN: 'Devolución',
  OUT_WORK_ORDER: 'Consumo OT',
  OUT_ADJUSTMENT: 'Ajuste salida',
  TRANSFER: 'Transferencia',
}

function formatCurrency(value: unknown) {
  const numericValue = Number(value ?? 0)
  return `$${numericValue.toLocaleString(locale.value === 'en' ? 'en-US' : locale.value === 'pt' ? 'pt-BR' : 'es-CL')}`
}

function formatDate(iso?: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

const columns = computed<QTableColumn<SparePart>[]>(() => [
  { name: 'sku', label: 'SKU', field: 'sku', sortable: true, align: 'left' },
  { name: 'name', label: t('common.name'), field: 'name', sortable: true, align: 'left' },
  { name: 'part_number', label: t('inventory.partNumber'), field: 'part_number', align: 'left' },
  { name: 'category', label: t('inventory.category'), field: 'category', align: 'left' },
  { name: 'criticality', label: t('inventory.criticality'), field: 'criticality', align: 'center' },
  { name: 'unit_cost', label: t('inventory.unitCost'), field: 'unit_cost', align: 'right', format: (v: unknown) => formatCurrency(v) },
  { name: 'actions', label: '', field: 'id', align: 'right' },
])

const movementColumns: QTableColumn<StockMovement>[] = [
  { name: 'performed_at', label: 'Fecha', field: 'performed_at', align: 'left', format: (v: any) => formatDate(v) },
  { name: 'movement_type', label: 'Tipo', field: 'movement_type', align: 'left', format: (v: string) => movementTypeLabels[v] || v },
  { name: 'spare_part', label: 'Repuesto', field: 'spare_part_sku', align: 'left', format: (_v, row) => `${row.spare_part_sku} — ${row.spare_part_name}` },
  { name: 'warehouse', label: 'Bodega', field: 'warehouse_name', align: 'left' },
  { name: 'quantity', label: 'Cantidad', field: 'quantity', align: 'right' },
  { name: 'reference', label: 'Referencia', field: 'reference', align: 'left' },
  { name: 'performed_by', label: 'Usuario', field: 'performed_by_name', align: 'left' },
]

const stockLevelColumns: QTableColumn<StockLevel>[] = [
  { name: 'spare_part', label: 'Repuesto', field: 'spare_part_sku', align: 'left', format: (_v, row) => `${row.spare_part_sku} — ${row.spare_part_name}` },
  { name: 'warehouse', label: 'Bodega', field: 'warehouse_name', align: 'left' },
  { name: 'quantity_on_hand', label: 'En stock', field: 'quantity_on_hand', align: 'right' },
  { name: 'min_stock', label: 'Mín.', field: 'min_stock', align: 'right' },
  { name: 'max_stock', label: 'Máx.', field: 'max_stock', align: 'right' },
  { name: 'reorder_point', label: 'Reorden', field: 'reorder_point', align: 'right' },
  { name: 'bin_location', label: 'Ubicación', field: 'bin_location', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

const warehouseColumns: QTableColumn<Warehouse>[] = [
  { name: 'code', label: 'Código', field: 'code', align: 'left' },
  { name: 'name', label: 'Nombre', field: 'name', align: 'left' },
  { name: 'division_name', label: 'División', field: 'division_name', align: 'left' },
  { name: 'actions', label: '', field: 'id', align: 'right' },
]

// ----- Movement dialog -----
const moveDialog = ref(false)
const moveForm = ref({
  spare_part: '' as string,
  warehouse: '' as string,
  movement_type: 'IN_PURCHASE',
  quantity: '',
  reference: '',
  notes: '',
})
const movementTypeOptions = Object.entries(movementTypeLabels).map(([value, label]) => ({ label, value }))
const sparePartOptions = computed(() =>
  spareParts.value.map(sp => ({ label: `${sp.sku} — ${sp.name}`, value: sp.id })),
)
const warehouseOptions = computed(() =>
  warehouses.value.map(w => ({ label: `${w.code} — ${w.name}`, value: w.id })),
)

// Filtro de bodega para los tabs stock + movements (cross-tenant —
// útil cuando hay múltiples bodegas geográficas, como una sanitaria
// regional con 4 localidades o tenants mineros multi-faena).
const warehouseFilter = ref<string>('')
const warehouseFilterOptions = computed(() => [
  { label: 'Todas las bodegas', value: '' },
  ...warehouseOptions.value,
])

function openMovementDialog() {
  moveForm.value = {
    spare_part: sparePartOptions.value[0]?.value || '',
    warehouse: warehouseOptions.value[0]?.value || '',
    movement_type: 'IN_PURCHASE',
    quantity: '',
    reference: '',
    notes: '',
  }
  moveDialog.value = true
}

async function submitMovement() {
  if (!moveForm.value.spare_part || !moveForm.value.warehouse || !moveForm.value.quantity) {
    $q.notify({ type: 'negative', message: 'Repuesto, bodega y cantidad son obligatorios.' })
    return
  }
  try {
    await inventoryApi.createMovement(moveForm.value)
    $q.notify({ type: 'positive', message: 'Movimiento registrado' })
    moveDialog.value = false
    await Promise.all([loadData(), loadMovements(), loadStockLevels()])
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al registrar movimiento' })
  }
}

// ----- Warehouse dialog -----
const whDialog = ref(false)
const whEditing = ref<Warehouse | null>(null)
const whForm = ref<Partial<Warehouse>>({})

function openWarehouseCreate() {
  whEditing.value = null
  whForm.value = { code: '', name: '', division: divisions.value[0]?.id, location_description: '' }
  whDialog.value = true
}

function openWarehouseEdit(w: Warehouse) {
  whEditing.value = w
  whForm.value = { ...w }
  whDialog.value = true
}

async function saveWarehouse() {
  if (!whForm.value.division || !whForm.value.code || !whForm.value.name) {
    $q.notify({ type: 'negative', message: 'División, código y nombre son obligatorios.' })
    return
  }
  try {
    if (whEditing.value) {
      await inventoryApi.updateWarehouse(whEditing.value.id, whForm.value as any)
      $q.notify({ type: 'positive', message: 'Bodega actualizada' })
    } else {
      await inventoryApi.createWarehouse(whForm.value as any)
      $q.notify({ type: 'positive', message: 'Bodega creada' })
    }
    whDialog.value = false
    await loadWarehouses()
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`).join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al guardar bodega' })
  }
}

async function removeWarehouse(w: Warehouse) {
  $q.dialog({
    title: 'Eliminar bodega', message: `¿Eliminar "${w.name}"?`, cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await inventoryApi.deleteWarehouse(w.id)
      $q.notify({ type: 'positive', message: 'Bodega eliminada' })
      await loadWarehouses()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

// ----- Stock level edit dialog -----
const levelDialog = ref(false)
const levelEditing = ref<StockLevel | null>(null)
const levelForm = ref({ min_stock: '0', max_stock: '0', reorder_point: '0', bin_location: '' })

function openLevelEdit(level: StockLevel) {
  levelEditing.value = level
  levelForm.value = {
    min_stock: String(level.min_stock),
    max_stock: String(level.max_stock),
    reorder_point: String(level.reorder_point),
    bin_location: level.bin_location || '',
  }
  levelDialog.value = true
}

async function saveLevel() {
  if (!levelEditing.value) return
  try {
    await stockLevelStore.updateReorderConfig(levelEditing.value.id, {
      min_stock: levelForm.value.min_stock,
      max_stock: levelForm.value.max_stock,
      reorder_point: levelForm.value.reorder_point,
      bin_location: levelForm.value.bin_location || null,
    })
    $q.notify({ type: 'positive', message: 'Niveles actualizados' })
    levelDialog.value = false
  } catch (err: any) {
    const detail = err?.response?.data
    const msg = typeof detail === 'string'
      ? detail
      : Object.entries(detail || {})
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : v}`)
        .join(' | ')
    $q.notify({ type: 'negative', message: msg || 'Error al actualizar niveles' })
  }
}

// ----- Loaders -----
async function loadData() {
  loading.value = true
  errorMessage.value = ''
  try {
    const params: Record<string, string> = {}
    if (search.value) params.search = search.value
    if (categoryFilter.value) params.category = categoryFilter.value
    if (warehouseFilter.value) params.warehouse = warehouseFilter.value

    const [partsResp, alertsResp] = await Promise.all([
      inventoryApi.listSpareParts(params),
      inventoryApi.stockAlerts(),
    ])

    const parts = partsResp.data.results || []
    spareParts.value = parts
    totalParts.value = partsResp.data.count || parts.length
    alerts.value = alertsResp.data || []

    const uniqueCategories = Array.from(
      new Set(parts.map(p => p.category).filter((c): c is string => Boolean(c))),
    )
    categories.value = [
      { label: t('common.all'), value: null },
      ...uniqueCategories.map(c => ({ label: c, value: c })),
    ]
  } catch (error) {
    errorMessage.value = t('inventory.loadError')
    spareParts.value = []
    totalParts.value = 0
    alerts.value = []
    $q.notify({ type: 'negative', message: t('inventory.loadError') })
    console.error('Failed to load inventory data', error)
  } finally {
    loading.value = false
  }
}

async function loadWarehouses() {
  try {
    const [whResp, divResp] = await Promise.all([
      inventoryApi.listWarehouses({ page_size: 200 }),
      apiClient.get<any>('/divisions/'),
    ])
    const whData = whResp.data as any
    warehouses.value = Array.isArray(whData) ? whData : (whData.results || [])
    const divData = divResp.data as any
    divisions.value = Array.isArray(divData) ? divData : (divData.results || [])
  } catch (err) {
    console.error('load warehouses', err)
  }
}

async function loadMovements() {
  try {
    const params: Record<string, unknown> = { page_size: 100 }
    if (warehouseFilter.value) params.warehouse = warehouseFilter.value
    const { data } = await inventoryApi.listMovements(params)
    const d = data as any
    movements.value = Array.isArray(d) ? d : (d.results || [])
  } catch (err) {
    console.error('load movements', err)
  }
}

async function loadStockLevels() {
  try {
    const params: Record<string, unknown> = { page_size: 200 }
    if (warehouseFilter.value) params.warehouse = warehouseFilter.value
    await stockLevelStore.fetchList(params)
  } catch (err) {
    console.error('load stock levels', err)
  }
}

function onWarehouseFilterChange() {
  // Recarga los 3 tabs que dependen del filtro: parts (catálogo filtrado
  // por SKUs con stock en la bodega), niveles de stock y movimientos.
  loadData()
  loadStockLevels()
  loadMovements()
}

function editSparePart(id: string) {
  router.push({ name: 'spare-part-edit', params: { id } })
}

async function removeSparePart(id: string) {
  $q.dialog({
    title: 'Eliminar repuesto', message: '¿Confirmas eliminar este repuesto?', cancel: true, persistent: true,
  }).onOk(async () => {
    try {
      await inventoryApi.deleteSparePart(id)
      $q.notify({ type: 'positive', message: 'Repuesto eliminado' })
      await loadData()
    } catch {
      $q.notify({ type: 'negative', message: 'Error al eliminar' })
    }
  })
}

onMounted(async () => {
  await Promise.all([loadData(), loadWarehouses(), loadMovements(), loadStockLevels()])
})
</script>

<template>
  <div>
    <div class="row items-center q-mb-lg q-gutter-sm">
      <div class="text-h4 text-weight-bold">{{ t('inventory.title') }}</div>
      <q-space />
      <q-btn
        v-if="canEdit"
        color="primary" icon="add" label="Nuevo repuesto" no-caps
        :to="{ name: 'spare-part-new' }"
      />
      <q-btn
        v-if="canEdit"
        color="secondary" icon="swap_horiz" label="Registrar movimiento" no-caps
        @click="openMovementDialog"
      />
      <q-badge v-if="alerts.length" color="negative" class="text-subtitle2 q-pa-sm">
        {{ alerts.length }} {{ t('inventory.lowStockAlert').toLowerCase() }}
      </q-badge>
    </div>

    <q-banner v-if="errorMessage" dense rounded class="bg-red-1 text-negative q-mb-md">
      {{ errorMessage }}
    </q-banner>

    <q-tabs v-model="tab" class="text-grey-7 q-mb-md" active-color="primary" indicator-color="primary" align="left" no-caps>
      <q-tab name="parts" icon="inventory_2" :label="t('inventory.spareParts')" />
      <q-tab name="stock" icon="warehouse" label="Niveles de stock" />
      <q-tab name="movements" icon="swap_horiz" label="Movimientos" />
      <q-tab name="warehouses" icon="store" label="Bodegas" />
      <q-tab name="alerts" icon="warning">
        <template #default>
          {{ t('inventory.lowStockAlert') }}
          <q-badge v-if="alerts.length" color="negative" floating>{{ alerts.length }}</q-badge>
        </template>
      </q-tab>
    </q-tabs>

    <!-- PARTS TAB -->
    <template v-if="tab === 'parts'">
      <q-card class="q-mb-md">
        <q-card-section class="row q-col-gutter-md items-end">
          <div class="col-12 col-sm-5">
            <q-input v-model="search" :label="t('common.search')" dense outlined debounce="400" @update:model-value="loadData">
              <template #prepend><q-icon name="search" /></template>
            </q-input>
          </div>
          <div class="col-12 col-sm-3">
            <q-select v-model="categoryFilter" :options="categories" :label="t('inventory.category')" dense outlined emit-value map-options @update:model-value="loadData" />
          </div>
          <div class="col-12 col-sm-4">
            <q-select
              v-model="warehouseFilter"
              :options="warehouseFilterOptions"
              label="Bodega"
              dense outlined emit-value map-options
              @update:model-value="onWarehouseFilterChange"
            />
          </div>
        </q-card-section>
      </q-card>

      <div v-if="loading" class="flex flex-center q-pa-xl">
        <q-spinner-orbit color="primary" size="40px" />
      </div>

      <q-table
        v-else
        :rows="spareParts"
        :columns="columns"
        row-key="id"
        flat bordered
        :rows-per-page-options="[25, 50]"
      >
        <template #body-cell-criticality="props">
          <q-td :props="props">
            <q-badge :color="critColors[props.value] || 'grey'" :label="props.value" />
          </q-td>
        </template>
        <template #body-cell-actions="props">
          <q-td :props="props" align="right">
            <q-btn v-if="canEdit" flat dense round icon="edit" @click="editSparePart(props.row.id)" />
            <q-btn v-if="canEdit" flat dense round icon="delete" color="negative" @click="removeSparePart(props.row.id)" />
          </q-td>
        </template>
      </q-table>

      <div class="text-caption text-grey-6 q-mt-sm">
        {{ t('inventory.partsCount', { count: totalParts }) }}
      </div>
    </template>

    <!-- STOCK LEVELS TAB -->
    <template v-if="tab === 'stock'">
      <q-card class="q-mb-md">
        <q-card-section class="row q-col-gutter-md items-end">
          <div class="col-12 col-sm-5">
            <q-select
              v-model="warehouseFilter"
              :options="warehouseFilterOptions"
              label="Bodega"
              dense outlined emit-value map-options
              @update:model-value="onWarehouseFilterChange"
            />
          </div>
        </q-card-section>
      </q-card>
      <q-table
        :rows="stockLevels"
        :columns="stockLevelColumns"
        row-key="id"
        flat bordered
        :rows-per-page-options="[25, 50]"
      >
        <template #body-cell-actions="props">
          <q-td :props="props" align="right">
            <q-btn v-if="canEditReorder" flat dense round icon="edit" @click="openLevelEdit(props.row)">
              <q-tooltip>Editar mín/máx/reorden</q-tooltip>
            </q-btn>
          </q-td>
        </template>
      </q-table>
    </template>

    <!-- MOVEMENTS TAB -->
    <template v-if="tab === 'movements'">
      <q-card class="q-mb-md">
        <q-card-section class="row q-col-gutter-md items-end">
          <div class="col-12 col-sm-5">
            <q-select
              v-model="warehouseFilter"
              :options="warehouseFilterOptions"
              label="Bodega"
              dense outlined emit-value map-options
              @update:model-value="onWarehouseFilterChange"
            />
          </div>
        </q-card-section>
      </q-card>
      <q-table
        :rows="movements"
        :columns="movementColumns"
        row-key="id"
        flat bordered
        :rows-per-page-options="[25, 50]"
      />
    </template>

    <!-- WAREHOUSES TAB -->
    <template v-if="tab === 'warehouses'">
      <q-card class="q-mb-md">
        <q-card-section class="row items-center q-gutter-sm">
          <div class="text-subtitle1 text-weight-bold">Bodegas ({{ warehouses.length }})</div>
          <q-space />
          <q-btn v-if="canEdit" color="primary" icon="add" label="Nueva bodega" no-caps @click="openWarehouseCreate" />
        </q-card-section>
        <q-separator />
        <q-table
          :rows="warehouses"
          :columns="warehouseColumns"
          row-key="id"
          flat dense
          :rows-per-page-options="[25, 50]"
        >
          <template #body-cell-actions="props">
            <q-td :props="props" align="right">
              <q-btn v-if="canEdit" flat dense round icon="edit" @click="openWarehouseEdit(props.row)" />
              <q-btn v-if="canEdit" flat dense round icon="delete" color="negative" @click="removeWarehouse(props.row)" />
            </q-td>
          </template>
        </q-table>
      </q-card>
    </template>

    <!-- ALERTS TAB -->
    <template v-if="tab === 'alerts'">
      <div v-if="loading" class="flex flex-center q-pa-xl">
        <q-spinner-orbit color="primary" size="40px" />
      </div>
      <q-card v-else>
        <q-list separator>
          <q-item v-for="alert in alerts" :key="alert.spare_part_id" style="min-height: 48px;">
            <q-item-section avatar>
              <q-icon name="warning" color="negative" />
            </q-item-section>
            <q-item-section>
              <q-item-label>
                <span class="text-weight-medium">{{ alert.spare_part_sku }}</span> — {{ alert.spare_part_name }}
              </q-item-label>
              <q-item-label caption>
                {{ alert.warehouse_name }} | {{ t('inventory.criticality') }}: {{ alert.spare_part_criticality }}
              </q-item-label>
            </q-item-section>
            <q-item-section side>
              <div class="column items-end">
                <span class="text-negative text-weight-bold">{{ alert.quantity_on_hand }}</span>
                <span class="text-caption text-grey-6">{{ t('inventory.minStock') }}: {{ alert.min_stock }}</span>
              </div>
            </q-item-section>
          </q-item>
          <q-item v-if="!alerts.length">
            <q-item-section class="text-grey-5 text-center q-pa-lg">
              {{ t('common.noData') }}
            </q-item-section>
          </q-item>
        </q-list>
      </q-card>
    </template>

    <!-- Movement dialog -->
    <q-dialog v-model="moveDialog" persistent>
      <q-card style="min-width: 460px">
        <q-card-section>
          <div class="text-h6">Registrar movimiento de stock</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select v-model="moveForm.spare_part" :options="sparePartOptions" emit-value map-options use-input input-debounce="200" label="Repuesto *" outlined dense />
          <q-select v-model="moveForm.warehouse" :options="warehouseOptions" emit-value map-options label="Bodega *" outlined dense />
          <q-select v-model="moveForm.movement_type" :options="movementTypeOptions" emit-value map-options label="Tipo *" outlined dense />
          <q-input v-model="moveForm.quantity" label="Cantidad *" type="number" step="0.01" outlined dense />
          <q-input v-model="moveForm.reference" label="Referencia (OC, guía, ajuste...)" outlined dense />
          <q-input v-model="moveForm.notes" label="Notas" type="textarea" autogrow outlined dense />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Registrar" @click="submitMovement" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Warehouse dialog -->
    <q-dialog v-model="whDialog" persistent>
      <q-card style="min-width: 420px">
        <q-card-section>
          <div class="text-h6">{{ whEditing ? 'Editar bodega' : 'Nueva bodega' }}</div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-select
            v-model="whForm.division"
            :options="divisions.map(d => ({ label: `${d.code} - ${d.name}`, value: d.id }))"
            emit-value map-options
            label="División *" outlined dense
          />
          <q-input v-model="whForm.code" label="Código *" outlined dense />
          <q-input v-model="whForm.name" label="Nombre *" outlined dense />
          <q-input v-model="whForm.location_description" label="Ubicación" type="textarea" autogrow outlined dense />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" @click="saveWarehouse" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Stock level dialog -->
    <q-dialog v-model="levelDialog" persistent>
      <q-card style="min-width: 400px">
        <q-card-section>
          <div class="text-h6">Editar niveles</div>
          <div class="text-caption text-grey-7">
            {{ levelEditing?.spare_part_sku }} @ {{ levelEditing?.warehouse_name }}
          </div>
        </q-card-section>
        <q-card-section class="q-gutter-sm">
          <q-input v-model="levelForm.min_stock" label="Stock mínimo" type="number" step="0.01" outlined dense />
          <q-input v-model="levelForm.max_stock" label="Stock máximo" type="number" step="0.01" outlined dense />
          <q-input v-model="levelForm.reorder_point" label="Punto de reorden" type="number" step="0.01" outlined dense />
          <q-input v-model="levelForm.bin_location" label="Ubicación (bin)" outlined dense />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup />
          <q-btn color="primary" label="Guardar" @click="saveLevel" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>
