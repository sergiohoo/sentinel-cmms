import { defineStore } from 'pinia'
import { ref } from 'vue'

import externalProvidersApi, {
  type ExternalProvider,
  type ExternalProviderPayload,
} from '@/api/externalProviders'

function unwrapList(data: unknown): ExternalProvider[] {
  if (Array.isArray(data)) return data as ExternalProvider[]
  const envelope = data as { results?: ExternalProvider[] } | null
  return envelope?.results || []
}

export const useExternalProviderStore = defineStore('externalProviders', () => {
  const items = ref<ExternalProvider[]>([])
  const loading = ref(false)
  const saving = ref(false)

  async function fetchList(params: Record<string, unknown> = {}) {
    loading.value = true
    try {
      const { data } = await externalProvidersApi.list(params)
      items.value = unwrapList(data)
      return items.value
    } finally {
      loading.value = false
    }
  }

  async function createItem(payload: ExternalProviderPayload) {
    saving.value = true
    try {
      const { data } = await externalProvidersApi.create(payload)
      items.value = [data, ...items.value]
      return data
    } finally {
      saving.value = false
    }
  }

  async function updateItem(id: string, payload: ExternalProviderPayload) {
    saving.value = true
    try {
      const { data } = await externalProvidersApi.update(id, payload)
      const idx = items.value.findIndex(p => p.id === id)
      if (idx >= 0) items.value[idx] = data
      return data
    } finally {
      saving.value = false
    }
  }

  async function removeItem(id: string) {
    await externalProvidersApi.remove(id)
    const idx = items.value.findIndex(p => p.id === id)
    if (idx >= 0) items.value[idx] = { ...items.value[idx], is_active: false }
  }

  return {
    items,
    loading,
    saving,
    fetchList,
    createItem,
    updateItem,
    removeItem,
  }
})
