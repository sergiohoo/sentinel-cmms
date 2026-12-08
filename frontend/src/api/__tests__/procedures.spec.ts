import { describe, expect, it, vi } from 'vitest'

import apiClient from '@/api/client'
import proceduresApi from '@/api/procedures'

vi.mock('@/api/client', () => ({
  default: {
    post: vi.fn(),
  },
}))

const mockedClient = vi.mocked(apiClient, true)

describe('proceduresApi.duplicate', () => {
  it('posts to the duplicate endpoint with the new name', async () => {
    mockedClient.post.mockResolvedValue({
      data: {
        id: 'new-id',
        name: 'Variante turno noche',
        version: 1,
        estimated_duration_minutes: 60,
        required_specialties: [],
        checklist_items_count: 3,
        source_procedure_id: 'src-id',
      },
    } as never)

    const response = await proceduresApi.duplicate(
      'src-id',
      'Variante turno noche',
    )

    expect(mockedClient.post).toHaveBeenCalledWith(
      '/maintenance-procedures/src-id/duplicate/',
      { name: 'Variante turno noche' },
    )
    expect(response.data.id).toBe('new-id')
    expect(response.data.checklist_items_count).toBe(3)
  })
})
