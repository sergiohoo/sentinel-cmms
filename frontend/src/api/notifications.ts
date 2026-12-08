import apiClient from './client'

export type NotificationKind =
  | 'WO_ASSIGNED'
  | 'WO_RESCHEDULED'
  | 'WO_CANCELLED'
  | 'PROPOSAL_PENDING'
  | 'PROPOSAL_APPROVED'
  | 'PROPOSAL_REJECTED'

export interface AppNotification {
  id: string
  kind: NotificationKind
  title: string
  body: string
  link: string
  is_read: boolean
  created_at: string
  read_at: string | null
  related_work_order_id: string | null
  related_proposal_id: string | null
}

export interface NotificationListResponse {
  results: AppNotification[]
  unread_count: number
}

const notificationsApi = {
  list(params: { unread?: boolean | 1 | '1'; limit?: number } = {}) {
    return apiClient.get<NotificationListResponse>('/notifications/', {
      params: {
        ...params,
        unread: params.unread ? 1 : undefined,
      },
    })
  },
  markRead(id: string) {
    return apiClient.post<AppNotification>(`/notifications/${id}/mark-read/`, {})
  },
  markAllRead() {
    return apiClient.post<{ updated: number }>('/notifications/mark-all-read/', {})
  },
}

export default notificationsApi
