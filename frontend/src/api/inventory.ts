import apiClient from './client'

import type { PaginatedResponse, SparePart, StockAlert } from '@/types/domain'

export default {
  listSpareParts(params: Record<string, unknown> = {}) {
    return apiClient.get<PaginatedResponse<SparePart>>('/spare-parts/', { params })
  },
  getSparePart(id: string | number) {
    return apiClient.get<SparePart>(`/spare-parts/${id}/`)
  },
  createSparePart(data: Record<string, unknown>) {
    return apiClient.post<SparePart>('/spare-parts/', data)
  },
  updateSparePart(id: string | number, data: Record<string, unknown>) {
    return apiClient.put<SparePart>(`/spare-parts/${id}/`, data)
  },
  deleteSparePart(id: string | number) {
    return apiClient.delete(`/spare-parts/${id}/`)
  },
  movements(id: string | number) {
    return apiClient.get(`/spare-parts/${id}/movements/`)
  },
  listMovements(params: Record<string, unknown> = {}) {
    return apiClient.get('/stock-movements/', { params })
  },
  createMovement(data: Record<string, unknown>) {
    return apiClient.post('/stock-movements/', data)
  },
  stockAlerts() {
    return apiClient.get<StockAlert[]>('/stock-alerts/')
  },
  // Warehouses
  listWarehouses(params: Record<string, unknown> = {}) {
    return apiClient.get('/warehouses/', { params })
  },
  createWarehouse(data: Record<string, unknown>) {
    return apiClient.post('/warehouses/', data)
  },
  updateWarehouse(id: string | number, data: Record<string, unknown>) {
    return apiClient.put(`/warehouses/${id}/`, data)
  },
  deleteWarehouse(id: string | number) {
    return apiClient.delete(`/warehouses/${id}/`)
  },
  // Stock levels
  listStockLevels(params: Record<string, unknown> = {}) {
    return apiClient.get('/stock-levels/', { params })
  },
  updateStockLevel(id: string | number, data: Record<string, unknown>) {
    return apiClient.patch(`/stock-levels/${id}/`, data)
  },
  updateReorderConfig(id: string | number, data: {
    min_stock?: string | number
    max_stock?: string | number
    reorder_point?: string | number
    bin_location?: string | null
  }) {
    return apiClient.patch(`/stock-levels/${id}/reorder-config/`, data)
  },
}
