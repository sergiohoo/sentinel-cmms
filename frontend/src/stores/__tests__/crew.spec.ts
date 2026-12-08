import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import crewApi, { type CrewAssignment } from '@/api/crew'
import { useCrewStore } from '@/stores/crew'

vi.mock('@/api/crew', () => ({
  default: {
    list: vi.fn(),
    get: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
  },
}))

const mockedApi = vi.mocked(crewApi, true)

function buildAssignment(overrides: Partial<CrewAssignment> = {}): CrewAssignment {
  return {
    id: 'crew-1',
    user: 'user-1',
    user_name: 'Juan Pérez',
    user_username: 'jperez',
    user_role: 'TECHNICIAN',
    shift: 'shift-1',
    shift_name: 'Turno Día',
    supervisor: 'sv-1',
    supervisor_name: 'María López',
    start_date: '2026-04-01',
    end_date: null,
    notes: '',
    is_active: true,
    ...overrides,
  }
}

describe('useCrewStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-04-18T10:00:00Z'))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('fetchList supports paginated envelope', async () => {
    mockedApi.list.mockResolvedValue({ data: { results: [buildAssignment()], count: 1 } } as never)
    const store = useCrewStore()

    await store.fetchList({ is_active: 'true' })

    expect(mockedApi.list).toHaveBeenCalledWith({ is_active: 'true' })
    expect(store.items).toHaveLength(1)
  })

  it('createAssignment prepends result and returns it', async () => {
    const created = buildAssignment({ id: 'crew-new' })
    mockedApi.create.mockResolvedValue({ data: created } as never)
    const store = useCrewStore()
    store.items = [buildAssignment()]

    const result = await store.createAssignment({
      user: 'user-1', shift: 'shift-1', supervisor: 'sv-1',
      start_date: '2026-04-10',
    })

    expect(mockedApi.create).toHaveBeenCalled()
    expect(result).toEqual(created)
    expect(store.items[0]).toEqual(created)
  })

  it('updateAssignment replaces item in place', async () => {
    const original = buildAssignment({ notes: '' })
    const updated = { ...original, notes: 'Turno nocturno' }
    mockedApi.update.mockResolvedValue({ data: updated } as never)
    const store = useCrewStore()
    store.items = [original]

    await store.updateAssignment(original.id, { notes: 'Turno nocturno' })

    expect(store.items[0].notes).toBe('Turno nocturno')
  })

  it('terminate calls api and stamps end_date with today locally', async () => {
    const assignment = buildAssignment({ end_date: null, is_active: true })
    mockedApi.remove.mockResolvedValue({ data: null } as never)
    const store = useCrewStore()
    store.items = [assignment]

    await store.terminate(assignment.id)

    expect(mockedApi.remove).toHaveBeenCalledWith(assignment.id)
    expect(store.items[0].end_date).toBe('2026-04-18')
    expect(store.items[0].is_active).toBe(false)
  })
})
