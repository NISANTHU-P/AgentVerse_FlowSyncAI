import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { notificationsApi } from '@/api'

export const notificationKeys = {
  all: ['notifications'] as const,
  list: (params?: object) => [...notificationKeys.all, 'list', params] as const,
  summary: () => [...notificationKeys.all, 'summary'] as const,
}

export function useNotifications(params?: {
  page?: number
  page_size?: number
  is_read?: boolean
  notification_type?: string
  sort_order?: string
}) {
  return useQuery({
    queryKey: notificationKeys.list(params),
    queryFn: () => notificationsApi.list(params),
  })
}

export function useNotificationSummary() {
  return useQuery({
    queryKey: notificationKeys.summary(),
    queryFn: () => notificationsApi.getSummary(),
    refetchInterval: 30000, // poll every 30s
  })
}

export function useMarkNotificationRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => notificationsApi.markRead(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: notificationKeys.all })
    },
  })
}

export function useDeleteNotification() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => notificationsApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}
