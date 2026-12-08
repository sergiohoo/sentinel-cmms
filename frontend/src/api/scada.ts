import type { AxiosResponse } from 'axios'

import apiClient from './client'

export interface ScadaReading {
  id: string
  equipment: string
  equipment_code?: string | null
  equipment_name?: string | null
  tag_name: string
  value: number | string
  unit?: string | null
  timestamp: string
  alarm_triggered?: string | null
  alarm_description?: string | null
  severity?: 'WARNING' | 'CRITICAL' | 'ALERT' | 'INFO' | null
  source?: string | null
  created_at?: string | null
}

export interface ScadaReadingListParams {
  equipment?: string
  tag?: string
  limit?: number
}

export default {
  list(params: ScadaReadingListParams = {}): Promise<AxiosResponse<ScadaReading[]>> {
    return apiClient.get<ScadaReading[]>('/scada/readings/', { params })
  },
}
