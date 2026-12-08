import type { AxiosResponse } from 'axios'

import type { SyncUploadResponse } from '@/types/offline'
import apiClient from './client'

export default {
  download(): Promise<AxiosResponse<Record<string, unknown>>> {
    return apiClient.get('/sync/download/')
  },
  upload(data: Record<string, unknown>): Promise<AxiosResponse<SyncUploadResponse>> {
    return apiClient.post('/sync/upload/', data)
  },
  status(): Promise<AxiosResponse<Record<string, unknown>>> {
    return apiClient.get('/sync/status/')
  },
  resolveConflict(data: Record<string, unknown>): Promise<AxiosResponse<Record<string, unknown>>> {
    return apiClient.post('/sync/resolve-conflict/', data)
  },
}
