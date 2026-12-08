import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import type { AuthUser } from '@/types/auth'

function buildUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return {
    id: 'u-1',
    username: 'tester',
    role: 'SUPERVISOR',
    effective_roles: ['SUPERVISOR'],
    ...overrides,
  }
}

describe('useAuthStore — multi-role (1.B.4)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('effectiveRoles falls back to [role] when backend omits the field', () => {
    const store = useAuthStore()
    store.user = buildUser({ effective_roles: undefined })
    expect(store.effectiveRoles).toEqual(['SUPERVISOR'])
  })

  it('effectiveRoles uses the backend-provided list when available', () => {
    const store = useAuthStore()
    store.user = buildUser({ effective_roles: ['SUPERVISOR', 'PLANNER'] })
    expect(store.effectiveRoles).toEqual(['SUPERVISOR', 'PLANNER'])
  })

  it('hasRole returns true for any role contained in effective_roles', () => {
    const store = useAuthStore()
    store.user = buildUser({ effective_roles: ['SUPERVISOR', 'PLANNER'] })
    expect(store.hasRole('PLANNER')).toBe(true)
    expect(store.hasRole('SUPERVISOR')).toBe(true)
    expect(store.hasRole('SUPERINTENDENT')).toBe(false)
    expect(store.hasRole('SUPERINTENDENT', 'PLANNER')).toBe(true)
  })

  it('hasRole returns false when no user is loaded', () => {
    const store = useAuthStore()
    expect(store.hasRole('SUPERINTENDENT')).toBe(false)
  })

  it('isSupervisor uses effective_roles, not just primary role', () => {
    const store = useAuthStore()
    store.user = buildUser({
      role: 'TECHNICIAN',
      effective_roles: ['TECHNICIAN', 'SUPERVISOR'],
    })
    expect(store.isSupervisor).toBe(true)
    expect(store.isTechnician).toBe(true)
  })
})
