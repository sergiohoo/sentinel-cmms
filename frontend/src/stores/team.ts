import { defineStore } from 'pinia'
import { ref } from 'vue'

import teamApi, { type TeamMember, type TeamMemberPayload } from '@/api/team'
import type { UserRole } from '@/types/auth'

function unwrapList(data: unknown): TeamMember[] {
  if (Array.isArray(data)) return data as TeamMember[]
  const envelope = data as { results?: TeamMember[] } | null
  return envelope?.results || []
}

export const useTeamStore = defineStore('team', () => {
  const items = ref<TeamMember[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await teamApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createMember(payload: TeamMemberPayload) {
    saving.value = true
    try {
      const { data } = await teamApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateMember(id: string, payload: TeamMemberPayload) {
    saving.value = true
    try {
      const { data } = await teamApi.update(id, payload)
      const idx = items.value.findIndex(m => m.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeMember(id: string) {
    await teamApi.remove(id)
    // soft-delete on the backend: mark inactive locally if we still show it.
    const idx = items.value.findIndex(m => m.id === id)
    if (idx >= 0) items.value[idx] = { ...items.value[idx], is_active: false }
  }

  async function setRole(id: string, role: UserRole) {
    const { data } = await teamApi.setRole(id, role)
    const idx = items.value.findIndex(m => m.id === id)
    if (idx >= 0) items.value[idx] = data
    return data
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    createMember,
    updateMember,
    removeMember,
    setRole,
  }
})
