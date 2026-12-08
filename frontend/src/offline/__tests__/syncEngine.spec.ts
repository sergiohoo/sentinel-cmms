import { beforeEach, describe, expect, it, vi } from 'vitest'

type MetaRow = { key: string, value: unknown }

const syncMetaStore = new Map<string, MetaRow>()
const workOrdersStore = new Map<string, Record<string, unknown>>()
const equipmentStore = new Map<string, Record<string, unknown>>()
const spareStore = new Map<string, Record<string, unknown>>()

function makeTable<T extends Record<string, unknown>>(store: Map<string, T>) {
  const chain = {
    async toArray() { return [...store.values()] },
    async count() { return store.size },
    modify: vi.fn(async () => undefined),
    async first() { return store.values().next().value },
  }
  return {
    get: vi.fn(async (id: string) => store.get(id)),
    put: vi.fn(async (obj: T & { id?: string, key?: string }) => {
      const key = (obj.id as string) ?? (obj.key as string)
      store.set(key, obj)
      return key
    }),
    add: vi.fn(async (obj: T) => { store.set(String(store.size + 1), obj); return store.size }),
    clear: vi.fn(async () => { store.clear() }),
    update: vi.fn(async () => undefined),
    delete: vi.fn(async (key: string) => { store.delete(key) }),
    where: vi.fn(() => ({
      equals: vi.fn(() => chain),
      anyOf: vi.fn(() => chain),
    })),
    orderBy: vi.fn(() => chain),
  }
}

const fakeDb = {
  syncMeta: {
    ...makeTable<MetaRow>(syncMetaStore),
    get: vi.fn(async (key: string) => syncMetaStore.get(key)),
    put: vi.fn(async (row: MetaRow) => { syncMetaStore.set(row.key, row); return row.key }),
    delete: vi.fn(async (key: string) => { syncMetaStore.delete(key) }),
  },
  workOrders: makeTable(workOrdersStore),
  equipment: makeTable(equipmentStore),
  spareParts: makeTable(spareStore),
  procedures: makeTable(new Map<string, Record<string, unknown>>()),
  checklistTemplates: makeTable(new Map<string, Record<string, unknown>>()),
  checklistResponses: makeTable(new Map<string, Record<string, unknown>>()),
  meterReadings: makeTable(new Map<string, Record<string, unknown>>()),
  failureCodes: makeTable(new Map<string, Record<string, unknown>>()),
  causeCodes: makeTable(new Map<string, Record<string, unknown>>()),
  remedyCodes: makeTable(new Map<string, Record<string, unknown>>()),
  lubricationRoutes: makeTable(new Map<string, Record<string, unknown>>()),
  lubricationPoints: makeTable(new Map<string, Record<string, unknown>>()),
  lubricationExecutions: makeTable(new Map<string, Record<string, unknown>>()),
  lubricantCatalog: makeTable(new Map<string, Record<string, unknown>>()),
  predictiveRoutes: makeTable(new Map<string, Record<string, unknown>>()),
  measurementPoints: makeTable(new Map<string, Record<string, unknown>>()),
  predictiveReadings: makeTable(new Map<string, Record<string, unknown>>()),
  alerts: makeTable(new Map<string, Record<string, unknown>>()),
  aiFeedback: makeTable(new Map<string, Record<string, unknown>>()),
  offlinePhotos: makeTable(new Map<string, Record<string, unknown>>()),
  syncQueue: makeTable(new Map<string, Record<string, unknown>>()),
}

const apiGet = vi.fn()

vi.mock('@/offline/db', () => ({
  default: fakeDb,
}))

vi.mock('@/api/client', () => ({
  default: { get: apiGet },
}))

vi.mock('@/api/workOrders', () => ({
  default: {
    submitChecklist: vi.fn(),
  },
}))

async function importFresh() {
  vi.resetModules()
  return await import('../syncEngine')
}

function resetAll() {
  syncMetaStore.clear()
  workOrdersStore.clear()
  equipmentStore.clear()
  spareStore.clear()
  apiGet.mockReset()
  fakeDb.workOrders.clear.mockClear()
  fakeDb.equipment.clear.mockClear()
  fakeDb.spareParts.clear.mockClear()
}

function buildDownloadResponse(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      work_orders: [],
      equipment: [],
      spare_parts: [],
      failure_codes: [],
      cause_codes: [],
      remedy_codes: [],
      schema_version: 4,
      is_delta: false,
      since: null,
      server_time: new Date().toISOString(),
      downloaded_at: new Date().toISOString(),
      ...overrides,
    },
    headers: { 'content-length': '512' },
  }
}

describe('syncEngine.downloadDataPackage delta behaviour', () => {
  beforeEach(() => {
    resetAll()
  })

  it('sends the stored lastSyncAt as ?since= on delta runs', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    apiGet.mockResolvedValueOnce(buildDownloadResponse({
      is_delta: true,
      since: '2026-04-20T12:00:00Z',
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    expect(apiGet).toHaveBeenCalledWith('/sync/download/', {
      params: { since: '2026-04-20T12:00:00Z' },
    })
    expect(syncMetaStore.get('lastSyncWasDelta')?.value).toBe(true)
    expect(syncMetaStore.get('lastSyncBytes')?.value).toBe(512)
  })

  it('does not clear work orders in delta mode (merge-not-replace)', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    workOrdersStore.set('existing-wo', { id: 'existing-wo', number: 'WO-KEEP' })
    apiGet.mockResolvedValueOnce(buildDownloadResponse({
      is_delta: true,
      since: '2026-04-20T12:00:00Z',
      work_orders: [{
        id: 'new-wo',
        number: 'WO-NEW',
        title: 't',
        status: 'SCHEDULED',
        priority: 'MEDIUM',
        maintenance_type: 'PM_TIME',
        equipment: 'eq-1',
      }],
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    expect(fakeDb.workOrders.clear).not.toHaveBeenCalled()
    expect(workOrdersStore.has('existing-wo')).toBe(true)
    expect(workOrdersStore.has('new-wo')).toBe(true)
    expect(syncMetaStore.get('lastSyncWasEmpty')?.value).toBe(false)
  })

  it('flags an empty delta and keeps locally-deleted work orders gone', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    // Simulate the user purged a WO locally — store starts empty.
    apiGet.mockResolvedValueOnce(buildDownloadResponse({
      is_delta: true,
      since: '2026-04-20T12:00:00Z',
      work_orders: [],
      equipment: [],
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    expect(workOrdersStore.size).toBe(0)
    expect(syncMetaStore.get('lastSyncWasEmpty')?.value).toBe(true)
  })

  it('drops the delta cursor when the stored schema version mismatches', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 1 })
    apiGet.mockResolvedValue(buildDownloadResponse({
      is_delta: false,
      since: null,
      work_orders: [{
        id: 'wo-1',
        number: 'WO-1',
        title: 't',
        status: 'SCHEDULED',
        priority: 'MEDIUM',
        maintenance_type: 'PM_TIME',
        equipment: 'eq-1',
      }],
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    // Must refetch without since — the stale cursor is discarded pre-request.
    const downloadCalls = apiGet.mock.calls.filter(([url]) => url === '/sync/download/')
    expect(downloadCalls).toHaveLength(1)
    expect(downloadCalls[0][1]).toEqual({ params: undefined })
    expect(syncMetaStore.get('syncSchemaVersion')?.value).toBe(4)
  })

  it('applies deleted_ids by purging local records before merging', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    // Pre-seed Dexie with a failure code the server has since deleted
    // and a work order we want removed from the offline cache.
    const fakeFailureCodes = new Map<string, Record<string, unknown>>([
      ['doomed-fc', { id: 'doomed-fc', code: 'FM-GONE' }],
    ])
    const boundTable = makeTable(fakeFailureCodes)
    fakeDb.failureCodes.put = boundTable.put
    fakeDb.failureCodes.delete = boundTable.delete
    fakeDb.failureCodes.get = boundTable.get as typeof fakeDb.failureCodes.get
    workOrdersStore.set('doomed-wo', { id: 'doomed-wo', number: 'WO-KILL' })

    apiGet.mockResolvedValueOnce(buildDownloadResponse({
      is_delta: true,
      since: '2026-04-20T12:00:00Z',
      deleted_ids: {
        work_orders: ['doomed-wo'],
        failure_codes: ['doomed-fc'],
      },
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    expect(workOrdersStore.has('doomed-wo')).toBe(false)
    expect(fakeFailureCodes.has('doomed-fc')).toBe(false)
    expect(syncMetaStore.get('lastSyncWasEmpty')?.value).toBe(false)
  })

  it('counts a payload with only deletes as a non-empty delta', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    apiGet.mockResolvedValueOnce(buildDownloadResponse({
      is_delta: true,
      since: '2026-04-20T12:00:00Z',
      deleted_ids: { failure_codes: ['ghost'] },
    }))

    const mod = await importFresh()
    await mod.downloadDataPackage()

    expect(syncMetaStore.get('lastSyncWasEmpty')?.value).toBe(false)
  })

  it('resetDeltaCursor deletes the cursor + schema version entries', async () => {
    syncMetaStore.set('lastSyncAt', { key: 'lastSyncAt', value: '2026-04-20T12:00:00Z' })
    syncMetaStore.set('syncSchemaVersion', { key: 'syncSchemaVersion', value: 4 })
    syncMetaStore.set('lastSyncWasDelta', { key: 'lastSyncWasDelta', value: true })

    const mod = await importFresh()
    await mod.resetDeltaCursor()

    expect(syncMetaStore.has('lastSyncAt')).toBe(false)
    expect(syncMetaStore.has('syncSchemaVersion')).toBe(false)
    expect(syncMetaStore.has('lastSyncWasDelta')).toBe(false)
  })
})
