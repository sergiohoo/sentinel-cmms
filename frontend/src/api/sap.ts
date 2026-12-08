import apiClient from './client'

function withCompany(params: Record<string, unknown> = {}, companyId?: string | null) {
  if (companyId) return { ...params, company: companyId }
  return params
}

export default {
  getConfig(companyId?: string | null) {
    return apiClient.get('/sap/config/', { params: withCompany({}, companyId) })
  },
  updateConfig(data: Record<string, unknown>, companyId?: string | null) {
    return apiClient.put('/sap/config/', data, { params: withCompany({}, companyId) })
  },
  testConnection(companyId?: string | null) {
    return apiClient.post('/sap/test-connection/', {}, { params: withCompany({}, companyId) })
  },
  runSync(entity: string, direction = 'PULL', companyId?: string | null) {
    return apiClient.post(
      '/sap/run-sync/',
      { entity, direction },
      { params: withCompany({}, companyId) },
    )
  },
  getSyncRuns(companyId?: string | null) {
    return apiClient.get('/sap/sync-runs/', { params: withCompany({}, companyId) })
  },
  getMappings(entityType?: string, companyId?: string | null) {
    const params: Record<string, unknown> = entityType ? { entity_type: entityType } : {}
    return apiClient.get('/sap/mappings/', { params: withCompany(params, companyId) })
  },
}
