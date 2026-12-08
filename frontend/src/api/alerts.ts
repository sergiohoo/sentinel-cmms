import type { AxiosResponse } from 'axios'

import apiClient from './client'

export interface AlertRecord {
  id: string
  category?: string
  severity?: string
  title?: string
  message?: string
  is_read?: boolean
  is_resolved?: boolean
  [key: string]: unknown
}

export default {
  list(params: Record<string, unknown> = {}): Promise<AxiosResponse<{ results?: AlertRecord[] } | AlertRecord[]>> {
    return apiClient.get('/alerts/', { params })
  },
  resolve(id: string | number): Promise<AxiosResponse<AlertRecord>> {
    return apiClient.post(`/alerts/${id}/resolve/`)
  },
  markRead(id: string | number): Promise<AxiosResponse<AlertRecord>> {
    return apiClient.post(`/alerts/${id}/read/`)
  },
}
