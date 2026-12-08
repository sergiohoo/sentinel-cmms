import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import authApi from '@/api/auth'
import {
    ACCESS_TOKEN_KEY,
    REFRESH_TOKEN_KEY,
    clearStoredTokens,
    getStoredAccessToken,
    getStoredRefreshToken,
    setStoredTokens,
} from '@/api/client'
import type { AuthUser, UserRole } from '@/types/auth'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthUser | null>(null)
  const accessToken = ref<string | null>(getStoredAccessToken())
  const refreshToken = ref<string | null>(getStoredRefreshToken())
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(accessToken.value))
  const userRole = computed(() => user.value?.role || null)
  // effective_roles = primary role + all currently-active UserRoleMembership
  // grants. The backend computes this; the frontend just consumes it. Falls
  // back to `[user.role]` for legacy responses without the field.
  const effectiveRoles = computed<UserRole[]>(() => {
    const fromBackend = user.value?.effective_roles
    if (Array.isArray(fromBackend) && fromBackend.length) return fromBackend
    return userRole.value ? [userRole.value] : []
  })
  const hasRole = (...roles: UserRole[]) =>
    roles.some(r => effectiveRoles.value.includes(r))
  const isSuperintendent = computed(() => hasRole('SUPERINTENDENT'))
  const isSupervisor = computed(() => hasRole('SUPERVISOR'))
  const isTechnician = computed(() => hasRole('TECHNICIAN'))
  const userName = computed(() => {
    if (!user.value) return ''
    return user.value.full_name || user.value.username
  })

  async function login(username: string, password: string) {
    const { data } = await authApi.login(username, password)
    accessToken.value = data.access
    refreshToken.value = data.refresh
    setStoredTokens(data.access, data.refresh)
    await fetchUser()
  }

  async function fetchUser() {
    if (!accessToken.value) return null
    loading.value = true
    try {
      const { data } = await authApi.me()
      user.value = data
      return data
    } catch {
      user.value = null
      return null
    } finally {
      loading.value = false
    }
  }

  async function logout() {
    try {
      if (refreshToken.value) {
        await authApi.logout(refreshToken.value)
      }
    } catch {
      // Always continue with local logout even if the network call fails.
    } finally {
      user.value = null
      accessToken.value = null
      refreshToken.value = null
      clearStoredTokens()
      localStorage.removeItem(ACCESS_TOKEN_KEY)
      localStorage.removeItem(REFRESH_TOKEN_KEY)
    }
  }

  return {
    user,
    accessToken,
    refreshToken,
    loading,
    isAuthenticated,
    userRole,
    effectiveRoles,
    hasRole,
    isSuperintendent,
    isSupervisor,
    isTechnician,
    userName,
    login,
    fetchUser,
    logout,
  }
})
