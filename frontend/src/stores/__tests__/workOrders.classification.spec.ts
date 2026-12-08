import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import workOrdersApi from '@/api/workOrders'
import { useWorkOrderStore } from '@/stores/workOrders'

vi.mock('@/api/workOrders', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    start: vi.fn(),
    pause: vi.fn(),
    complete: vi.fn(),
    close: vi.fn(),
    reschedule: vi.fn(),
    assign: vi.fn(),
    submitChecklist: vi.fn(),
  },
}))

vi.mock('@/offline/db', () => ({
  default: {
    syncQueue: {
      where: vi.fn(() => ({ anyOf: vi.fn(() => ({ toArray: vi.fn(async () => []) })) })),
    },
    workOrders: { get: vi.fn(), toArray: vi.fn(async () => []) },
  },
}))

vi.mock('@/offline/syncEngine', () => ({
  SYNC_STATUS_EVENT_NAME: 'sync-status-change',
}))

const mockedApi = vi.mocked(workOrdersApi, true)

describe('useWorkOrderStore — completeWO', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('forwards classification payload to the API', async () => {
    mockedApi.complete.mockResolvedValue({
      data: { id: 'wo-1', status: 'COMPLETED' },
    } as any)

    const store = useWorkOrderStore()
    const payload = {
      failure_code: 'fc-1',
      cause_code: 'cc-1',
      remedy_code: 'rc-1',
    }

    await store.completeWO('wo-1', payload)

    expect(mockedApi.complete).toHaveBeenCalledTimes(1)
    expect(mockedApi.complete).toHaveBeenCalledWith('wo-1', payload)
  })

  it('surfaces backend classificationRequired error so the caller can react', async () => {
    mockedApi.complete.mockRejectedValue({
      response: {
        status: 400,
        data: {
          failure_code: [
            'Las OTs correctivas requieren clasificar el modo de falla antes de cerrarse.',
          ],
        },
      },
    })

    const store = useWorkOrderStore()

    await expect(store.completeWO('wo-1', {})).rejects.toMatchObject({
      response: {
        status: 400,
        data: expect.objectContaining({ failure_code: expect.any(Array) }),
      },
    })
  })
})
