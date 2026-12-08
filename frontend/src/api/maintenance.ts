import apiClient from './client'

import type { PaginatedResponse } from '@/types/domain'

export interface FailureCode {
  id: string
  code: string
  description: string
  category: 'MECHANICAL' | 'ELECTRICAL' | 'INSTRUMENTATION' | 'STRUCTURAL' | 'PROCESS' | 'OTHER'
}

export interface CauseCode {
  id: string
  code: string
  description: string
}

export interface RemedyCode {
  id: string
  code: string
  description: string
}

type ListParams = Record<string, unknown>

function toList<T>(data: PaginatedResponse<T> | T[]): T[] {
  if (Array.isArray(data)) return data
  return data?.results || []
}

export const failureCodesApi = {
  list(params: ListParams = {}) {
    return apiClient.get<PaginatedResponse<FailureCode> | FailureCode[]>('/failure-codes/', {
      params: { page_size: 500, ...params },
    })
  },
  async listAll(params: ListParams = {}): Promise<FailureCode[]> {
    const { data } = await failureCodesApi.list(params)
    return toList<FailureCode>(data)
  },
  get(id: string) {
    return apiClient.get<FailureCode>(`/failure-codes/${id}/`)
  },
}

export const causeCodesApi = {
  list(params: ListParams = {}) {
    return apiClient.get<PaginatedResponse<CauseCode> | CauseCode[]>('/cause-codes/', {
      params: { page_size: 500, ...params },
    })
  },
  async listAll(params: ListParams = {}): Promise<CauseCode[]> {
    const { data } = await causeCodesApi.list(params)
    return toList<CauseCode>(data)
  },
  get(id: string) {
    return apiClient.get<CauseCode>(`/cause-codes/${id}/`)
  },
}

export const remedyCodesApi = {
  list(params: ListParams = {}) {
    return apiClient.get<PaginatedResponse<RemedyCode> | RemedyCode[]>('/remedy-codes/', {
      params: { page_size: 500, ...params },
    })
  },
  async listAll(params: ListParams = {}): Promise<RemedyCode[]> {
    const { data } = await remedyCodesApi.list(params)
    return toList<RemedyCode>(data)
  },
  get(id: string) {
    return apiClient.get<RemedyCode>(`/remedy-codes/${id}/`)
  },
}

export default {
  failureCodes: failureCodesApi,
  causeCodes: causeCodesApi,
  remedyCodes: remedyCodesApi,
}
