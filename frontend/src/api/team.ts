import apiClient from './client'
import type { UserRole } from '@/types/auth'

export interface DivisionMembership {
  id: string
  division: string
  division_code: string
  division_name: string
  granted_by: string | null
  granted_by_username: string | null
  granted_at: string
  valid_from: string | null
  valid_until: string | null
  notes: string
}

export interface RoleMembership {
  id: string
  role: UserRole
  granted_by: string | null
  granted_by_username: string | null
  granted_at: string
  valid_from: string | null
  valid_until: string | null
  notes: string
}

export interface TeamMember {
  id: string
  username: string
  first_name?: string
  last_name?: string
  full_name?: string
  email?: string | null
  role: UserRole
  /** Effective_roles = primary role + active UserRoleMembership grants
   *  (only on detail payloads from /users/<id>/). */
  effective_roles?: UserRole[]
  /** Full role memberships (only on detail payloads). */
  role_memberships?: RoleMembership[]
  employee_code?: string | null
  phone?: string | null
  division?: string | null
  division_name?: string | null
  /** Count of `additional_divisions` (only on list payloads). */
  additional_divisions_count?: number
  /** Full memberships nested (only on detail payloads). */
  additional_divisions?: DivisionMembership[]
  is_field_worker?: boolean
  preferred_language?: string
  is_active: boolean
}

export interface TeamMemberPayload {
  username?: string
  password?: string
  email?: string | null
  first_name?: string
  last_name?: string
  role?: UserRole
  employee_code?: string | null
  phone?: string | null
  division?: string | null
  is_field_worker?: boolean
  preferred_language?: string
  is_active?: boolean
}

export interface MembershipPayload {
  division: string
  valid_from?: string | null
  valid_until?: string | null
  notes?: string
}

export interface RoleMembershipPayload {
  role: UserRole
  valid_from?: string | null
  valid_until?: string | null
  notes?: string
}

export interface PaginatedList<T> {
  count?: number
  results?: T[]
}

const BASE = '/auth/users/'

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedList<TeamMember> | TeamMember[]>(BASE, { params })
  },
  get(id: string) {
    return apiClient.get<TeamMember>(`${BASE}${id}/`)
  },
  create(payload: TeamMemberPayload) {
    return apiClient.post<TeamMember>(BASE, payload)
  },
  update(id: string, payload: TeamMemberPayload) {
    return apiClient.patch<TeamMember>(`${BASE}${id}/`, payload)
  },
  remove(id: string) {
    return apiClient.delete(`${BASE}${id}/`)
  },
  setRole(id: string, role: UserRole) {
    return apiClient.post<TeamMember>(`${BASE}${id}/set-role/`, { role })
  },
  listMemberships(userId: string) {
    return apiClient.get<DivisionMembership[]>(`${BASE}${userId}/divisions/`)
  },
  addMembership(userId: string, payload: MembershipPayload) {
    return apiClient.post<DivisionMembership>(`${BASE}${userId}/divisions/`, payload)
  },
  removeMembership(userId: string, membershipId: string) {
    return apiClient.delete(`${BASE}${userId}/divisions/${membershipId}/`)
  },
  listRoleMemberships(userId: string) {
    return apiClient.get<RoleMembership[]>(`${BASE}${userId}/roles/`)
  },
  addRoleMembership(userId: string, payload: RoleMembershipPayload) {
    return apiClient.post<RoleMembership>(`${BASE}${userId}/roles/`, payload)
  },
  removeRoleMembership(userId: string, membershipId: string) {
    return apiClient.delete(`${BASE}${userId}/roles/${membershipId}/`)
  },
}
