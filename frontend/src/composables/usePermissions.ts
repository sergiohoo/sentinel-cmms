import { computed } from 'vue'

import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types/auth'

const WO_CREATE_ROLES: UserRole[] = ['SUPERINTENDENT', 'SUPERVISOR', 'PLANNER']
const WO_ASSIGN_ROLES: UserRole[] = ['SUPERINTENDENT', 'SUPERVISOR']
const WO_EXECUTE_ROLES: UserRole[] = ['TECHNICIAN', 'SUPERVISOR']

/** Pure helper for code that can't reach the auth store (route guards,
 *  server-side renders). Prefer `auth.hasRole()` from useAuthStore inside
 *  components — it stays reactive when the user is refetched.
 */
export function userHasRole(
  effectiveRoles: UserRole[] | null | undefined,
  ...allowedRoles: UserRole[]
): boolean {
  if (!effectiveRoles?.length) return false
  return allowedRoles.some(r => effectiveRoles.includes(r))
}

export function usePermissions() {
  const auth = useAuthStore()
  const currentRole = computed(() => auth.userRole ?? null)
  const effectiveRoles = computed(() => auth.effectiveRoles)

  const canCreateWO = computed(() => auth.hasRole(...WO_CREATE_ROLES))
  const canAssignWO = computed(() => auth.hasRole(...WO_ASSIGN_ROLES))
  const canCloseWO = computed(() => auth.hasRole(...WO_ASSIGN_ROLES))
  const canRescheduleWO = computed(() => auth.hasRole(...WO_ASSIGN_ROLES))
  const canExecuteWO = computed(() => auth.hasRole(...WO_EXECUTE_ROLES))
  const canViewAllDivisions = computed(() => auth.hasRole('SUPERINTENDENT'))
  const canManageInventory = computed(() => auth.hasRole(...WO_CREATE_ROLES))

  return {
    currentRole,
    effectiveRoles,
    canCreateWO,
    canAssignWO,
    canCloseWO,
    canRescheduleWO,
    canExecuteWO,
    canViewAllDivisions,
    canManageInventory,
  }
}
