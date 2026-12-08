import apiClient from './client'

export interface AdminCompany {
  id: string
  code: string
  name: string
  industry: string
  industry_profile: string
  timezone: string
  language: string
}

export interface AdminDivision {
  id: string
  company: string
  company_name?: string
  code: string
  name: string
  location_description?: string | null
  is_active: boolean
}

export interface AdminArea {
  id: string
  division: string
  division_name?: string
  code: string
  name: string
  description?: string | null
}

export interface AdminUser {
  id: string
  username: string
  email: string
  first_name: string
  last_name: string
  full_name?: string
  employee_code: string
  role: string
  effective_roles?: string[]
  company: string | null
  division: string | null
  phone?: string | null
  is_field_worker: boolean
  preferred_language: string
  is_active: boolean
}

export interface AdminRoleMembership {
  id: string
  role: string
  granted_by?: string | null
  granted_by_username?: string | null
  granted_at?: string
  valid_from?: string | null
  valid_until?: string | null
  notes?: string
}

function crud<T>(resource: string) {
  return {
    list: (params?: Record<string, unknown>) => apiClient.get<{ results: T[] } | T[]>(`/admin/${resource}/`, { params }),
    get: (id: string) => apiClient.get<T>(`/admin/${resource}/${id}/`),
    create: (data: Partial<T>) => apiClient.post<T>(`/admin/${resource}/`, data),
    update: (id: string, data: Partial<T>) => apiClient.put<T>(`/admin/${resource}/${id}/`, data),
    patch: (id: string, data: Partial<T>) => apiClient.patch<T>(`/admin/${resource}/${id}/`, data),
    remove: (id: string) => apiClient.delete(`/admin/${resource}/${id}/`),
  }
}

export const adminApi = {
  companies: crud<AdminCompany>('companies'),
  divisions: crud<AdminDivision>('divisions'),
  areas: crud<AdminArea>('areas'),
  users: {
    ...crud<AdminUser>('users'),
    resetPassword: (id: string, password: string) =>
      apiClient.post(`/admin/users/${id}/reset-password/`, { password }),
  },
}

export default adminApi
