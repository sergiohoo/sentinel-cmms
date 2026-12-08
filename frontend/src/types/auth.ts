export type UserRole =
  | 'PLATFORM_ADMIN'
  | 'SUPERINTENDENT'
  | 'SUPERVISOR'
  | 'TECHNICIAN'
  | 'PLANNER'
  | 'VIEWER'
  | string

export interface UserRoleMembership {
  id: string
  role: UserRole
  granted_by?: string | null
  granted_by_username?: string | null
  granted_at?: string
  valid_from?: string | null
  valid_until?: string | null
  notes?: string
}

export interface AuthUser {
  id: string
  username: string
  full_name?: string
  first_name?: string
  last_name?: string
  email?: string | null
  role?: UserRole | null
  effective_roles?: UserRole[]
  role_memberships?: UserRoleMembership[]
  employee_code?: string | null
  phone?: string | null
  company?: string | null
  company_name?: string | null
  company_industry_profile?: string | null
  division?: string | null
  division_name?: string | null
  preferred_language?: string | null
  avatar?: string | null
  [key: string]: unknown
}

export interface LoginPayload {
  username: string
  password: string
}

export interface AuthTokens {
  access: string
  refresh: string
}

export interface RefreshPayload {
  refresh: string
}

export interface LogoutPayload {
  refresh: string
}

export interface AuthMessageResponse {
  detail?: string
  status?: string
}

export interface JwtPayload {
  exp?: number
  iat?: number
  user_id?: string
  token_type?: string
  [key: string]: unknown
}
