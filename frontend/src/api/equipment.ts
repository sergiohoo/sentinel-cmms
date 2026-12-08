import apiClient from './client'

import type {
    Equipment,
    EquipmentDetail,
    EquipmentKpis,
    PaginatedResponse,
    WorkOrder,
} from '@/types/domain'

export interface EquipmentDocument {
  id: string
  equipment?: string
  equipment_code?: string
  title: string
  document_type: 'MANUAL' | 'DATASHEET' | 'DRAWING' | 'PHOTO' | 'CERTIFICATE' | 'OTHER'
  file: string
  uploaded_by?: string | null
  uploaded_by_name?: string | null
  uploaded_at: string
  is_active?: boolean
  file_size?: number | null
}

export default {
  list(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<Equipment>>('/equipment/', { params })
  },
  get(id: string | number) {
    return apiClient.get<EquipmentDetail>(`/equipment/${id}/`)
  },
  create(data: Record<string, unknown>) {
    return apiClient.post<EquipmentDetail>('/equipment/', data)
  },
  update(id: string | number, data: Record<string, unknown>) {
    return apiClient.put<EquipmentDetail>(`/equipment/${id}/`, data)
  },
  remove(id: string | number) {
    return apiClient.delete(`/equipment/${id}/`)
  },
  history(id: string | number) {
    return apiClient.get<WorkOrder[] | PaginatedResponse<WorkOrder>>(`/equipment/${id}/history/`)
  },
  meters(id: string | number) {
    return apiClient.get(`/equipment/${id}/meters/`)
  },
  addMeterReading(id: string | number, data: Record<string, unknown>) {
    return apiClient.post(`/equipment/${id}/meters/`, data)
  },
  kpis(id: string | number) {
    return apiClient.get<EquipmentKpis>(`/equipment/${id}/kpis/`)
  },
  byQr(qrCode: string) {
    return apiClient.get<EquipmentDetail>(`/equipment/by-qr/${qrCode}/`)
  },
  listDocuments(id: string | number) {
    return apiClient.get<EquipmentDocument[]>(`/equipment/${id}/documents/`)
  },
  uploadDocument(id: string | number, payload: FormData) {
    return apiClient.post<EquipmentDocument>(
      `/equipment/${id}/documents/`, payload,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    )
  },
  deleteDocument(docId: string) {
    return apiClient.delete(`/equipment-documents/${docId}/`)
  },
}
