import apiClient from './client'

const CHECKLIST_FIELDS = [
  'template_id',
  'value_check',
  'value_numeric',
  'value_text',
  'value_photo',
  'notes',
  'started_at',
  'duration_minutes',
  'client_updated_at',
  'force_override',
] as const

type ChecklistField = (typeof CHECKLIST_FIELDS)[number]
type ChecklistPayloadValue = string | number | boolean | Blob | File | null | undefined
type ChecklistPayloadItem = Partial<Record<ChecklistField, ChecklistPayloadValue>>

function sanitizeChecklistItem(item: ChecklistPayloadItem = {}): ChecklistPayloadItem {
  return CHECKLIST_FIELDS.reduce<ChecklistPayloadItem>((acc, field) => {
    const value = item[field]
    if (value !== undefined) acc[field] = value
    return acc
  }, {})
}

function isBinaryPhoto(value: ChecklistPayloadValue) {
  return Boolean(
    value && (
      (typeof File !== 'undefined' && value instanceof File) ||
      (typeof Blob !== 'undefined' && value instanceof Blob) ||
      (typeof value === 'string' && value.startsWith('data:image/'))
    ),
  )
}

function dataUrlToBlob(dataUrl) {
  const [meta, content] = dataUrl.split(',')
  const mime = meta.match(/data:(.*?);base64/)?.[1] || 'image/jpeg'
  const binary = atob(content)
  const bytes = new Uint8Array(binary.length)

  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }

  return new Blob([bytes], { type: mime })
}

function buildChecklistFormData(item: ChecklistPayloadItem) {
  const formData = new FormData()
  const payload = sanitizeChecklistItem(item)

  for (const [field, value] of Object.entries(payload) as Array<[ChecklistField, ChecklistPayloadValue]>) {
    if (value === undefined || value === null || value === '') continue

    if (field === 'value_photo') {
      if (typeof value === 'string' && value.startsWith('data:image/')) {
        formData.append(field, dataUrlToBlob(value), 'checklist-photo.jpg')
      } else if (value instanceof Blob) {
        formData.append(field, value)
      }
      continue
    }

    formData.append(field, typeof value === 'boolean' ? String(value) : String(value))
  }

  return formData
}

export default {
  list(params = {}) {
    return apiClient.get('/work-orders/', { params })
  },
  get(id) {
    return apiClient.get(`/work-orders/${id}/`)
  },
  create(data) {
    return apiClient.post('/work-orders/', data)
  },
  update(id, data) {
    return apiClient.patch(`/work-orders/${id}/`, data)
  },
  start(id, data = {}) {
    return apiClient.post(`/work-orders/${id}/start/`, data)
  },
  pause(id, reasonOrData?: string | Record<string, unknown>) {
    const payload = typeof reasonOrData === 'string'
      ? { reason: reasonOrData }
      : (reasonOrData || {})
    return apiClient.post(`/work-orders/${id}/pause/`, payload)
  },
  complete(id, data = {}) {
    return apiClient.post(`/work-orders/${id}/complete/`, data)
  },
  close(id, data = {}) {
    return apiClient.post(`/work-orders/${id}/close/`, data)
  },
  reschedule(id, data) {
    return apiClient.post(`/work-orders/${id}/reschedule/`, data)
  },
  assign(id, data) {
    return apiClient.post(`/work-orders/${id}/assign/`, data)
  },
  async submitChecklist(id: string | number, items: ChecklistPayloadItem | ChecklistPayloadItem[]) {
    const normalizedItems: ChecklistPayloadItem[] = (Array.isArray(items) ? items : [items]).map(sanitizeChecklistItem)
    const hasBinaryPayload = normalizedItems.some(item => isBinaryPhoto(item.value_photo))

    if (!hasBinaryPayload) {
      return apiClient.post(`/work-orders/${id}/checklist/`, Array.isArray(items) ? normalizedItems : normalizedItems[0])
    }

    if (normalizedItems.length === 1) {
      return apiClient.post(
        `/work-orders/${id}/checklist/`,
        buildChecklistFormData(normalizedItems[0]),
        { headers: { 'Content-Type': 'multipart/form-data' } },
      )
    }

    const collectedResponses = []
    for (const item of normalizedItems) {
      const payload = isBinaryPhoto(item.value_photo) ? buildChecklistFormData(item) : item
      const config = payload instanceof FormData
        ? { headers: { 'Content-Type': 'multipart/form-data' } }
        : undefined
      const { data } = await apiClient.post(`/work-orders/${id}/checklist/`, payload, config)
      collectedResponses.push(...(Array.isArray(data) ? data : [data]))
    }

    return { data: collectedResponses }
  },
}
