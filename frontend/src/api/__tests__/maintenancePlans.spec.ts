import { describe, expect, it, vi, beforeEach } from 'vitest'

import apiClient from '@/api/client'
import maintenancePlansApi from '@/api/maintenancePlans'

vi.mock('@/api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}))

const mockedClient = vi.mocked(apiClient, true)

describe('maintenancePlansApi', () => {
  beforeEach(() => {
    mockedClient.get.mockReset()
    mockedClient.post.mockReset()
    mockedClient.delete.mockReset()
  })

  describe('searchPlans', () => {
    it('hits the list endpoint with search query when provided', async () => {
      mockedClient.get.mockResolvedValue({
        data: { results: [{ id: 'p1', code: 'PM-001', name: 'PM Bomba' }] },
      } as never)

      await maintenancePlansApi.searchPlans('PM')

      expect(mockedClient.get).toHaveBeenCalledWith(
        '/maintenance-plans/?search=PM',
      )
    })

    it('drops the query string when search is empty/whitespace', async () => {
      mockedClient.get.mockResolvedValue({ data: { results: [] } } as never)

      await maintenancePlansApi.searchPlans('   ')

      expect(mockedClient.get).toHaveBeenCalledWith('/maintenance-plans/')
    })

    it('url-encodes the query', async () => {
      mockedClient.get.mockResolvedValue({ data: { results: [] } } as never)

      await maintenancePlansApi.searchPlans('PM Bomba')

      expect(mockedClient.get).toHaveBeenCalledWith(
        '/maintenance-plans/?search=PM%20Bomba',
      )
    })
  })

  describe('attachProcedure', () => {
    it('posts the body unchanged and returns created flag (201)', async () => {
      mockedClient.post.mockResolvedValue({
        data: {
          id: 'pp-1', plan_id: 'p1', procedure_id: 'proc-1',
          order: 5, frequency_override: { interval_days: 14 },
          created: true,
        },
      } as never)

      const response = await maintenancePlansApi.attachProcedure('p1', {
        procedure_id: 'proc-1',
        order: 5,
        frequency_override: { interval_days: 14 },
      })

      expect(mockedClient.post).toHaveBeenCalledWith(
        '/maintenance-plans/p1/procedures/',
        {
          procedure_id: 'proc-1',
          order: 5,
          frequency_override: { interval_days: 14 },
        },
      )
      expect(response.data.created).toBe(true)
      expect(response.data.order).toBe(5)
    })

    it('exposes created=false when backend returns 200 (idempotent)', async () => {
      mockedClient.post.mockResolvedValue({
        data: {
          id: 'pp-existing', plan_id: 'p1', procedure_id: 'proc-1',
          order: 2, frequency_override: null,
          created: false,
        },
      } as never)

      const response = await maintenancePlansApi.attachProcedure('p1', {
        procedure_id: 'proc-1',
      })

      expect(response.data.created).toBe(false)
      // Existing values preserved by the backend (no overwrite).
      expect(response.data.order).toBe(2)
      expect(response.data.frequency_override).toBeNull()
    })

    it('propagates backend 400 errors (cross-tenant procedure)', async () => {
      mockedClient.post.mockRejectedValue({
        response: {
          status: 400,
          data: { procedure_id: ['El procedimiento pertenece a otra empresa.'] },
        },
      } as never)

      await expect(
        maintenancePlansApi.attachProcedure('p1', { procedure_id: 'cross-tenant' }),
      ).rejects.toMatchObject({ response: { status: 400 } })
    })
  })

  describe('detachProcedure', () => {
    it('hits DELETE on the nested url', async () => {
      mockedClient.delete.mockResolvedValue({} as never)

      await maintenancePlansApi.detachProcedure('p1', 'proc-1')

      expect(mockedClient.delete).toHaveBeenCalledWith(
        '/maintenance-plans/p1/procedures/proc-1/',
      )
    })

    it('propagates backend 404 errors (link missing)', async () => {
      mockedClient.delete.mockRejectedValue({
        response: { status: 404, data: '' },
      } as never)

      await expect(
        maintenancePlansApi.detachProcedure('p1', 'proc-not-attached'),
      ).rejects.toMatchObject({ response: { status: 404 } })
    })
  })
})
