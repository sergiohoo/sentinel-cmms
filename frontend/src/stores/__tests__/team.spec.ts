import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import teamApi, { type TeamMember } from '@/api/team'
import { useTeamStore } from '@/stores/team'

vi.mock('@/api/team', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    setRole: vi.fn(),
  },
}))

const mockedApi = vi.mocked(teamApi, true)

function buildMember(overrides: Partial<TeamMember> = {}): TeamMember {
  return {
    id: 'uid-1',
    username: 'tech1',
    first_name: 'Juan',
    last_name: 'Pérez',
    full_name: 'Juan Pérez',
    email: 'tech1@example.com',
    role: 'TECHNICIAN',
    is_active: true,
    ...overrides,
  }
}

describe('useTeamStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetchList stores results from paginated response', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildMember()], count: 1 } } as never)
    const store = useTeamStore()

    await store.fetchList({ include_inactive: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ include_inactive: 'true' })
    expect(store.items).toHaveLength(1)
    expect(store.items[0].username).toBe('tech1')
  })

  it('fetchList tolerates an array payload (no pagination envelope)', async () => {
    mockedApi.list.mockResolvedValue({ data: [buildMember(), buildMember({ id: 'uid-2', username: 'tech2' })] } as never)
    const store = useTeamStore()

    await store.fetchList()

    expect(store.items).toHaveLength(2)
  })

  it('createMember prepends the new member and exposes it', async () => {
    const created = buildMember({ id: 'uid-new', username: 'new_tech' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useTeamStore()
    store.items = [buildMember()]

    const result = await store.createMember({
      username: 'new_tech',
      password: 'DemoLocal2026!',
      role: 'TECHNICIAN',
    })

    expect(mockedApi.create).toHaveBeenCalledWith({
      username: 'new_tech',
      password: 'DemoLocal2026!',
      role: 'TECHNICIAN',
    })
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('setRole replaces the member in place', async () => {
    const original = buildMember({ role: 'TECHNICIAN' })
    const updated = { ...original, role: 'PLANNER' as const }
    mockedApi.setRole.mockResolvedValue({ data: updated } as never)
    const store = useTeamStore()
    store.items = [original]

    await store.setRole(original.id, 'PLANNER')

    expect(mockedApi.setRole).toHaveBeenCalledWith(original.id, 'PLANNER')
    expect(store.items[0].role).toBe('PLANNER')
  })

  it('removeMember soft-deactivates the member locally', async () => {
    const member = buildMember({ is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useTeamStore()
    store.items = [member]

    await store.removeMember(member.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(member.id)
    expect(store.items[0].is_active).toBe(false)
  })
})
