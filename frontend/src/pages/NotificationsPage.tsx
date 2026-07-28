import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bell, Check, Trash2 } from 'lucide-react'
import { useNotifications, useMarkNotificationRead, useDeleteNotification } from '@/hooks/useNotifications'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Pagination } from '@/components/common/Pagination'
import { formatRelativeTime } from '@/utils'
import toast from 'react-hot-toast'

const TYPE_COLORS: Record<string, string> = {
  reminder: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  deadline_warning: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  risk_alert: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  progress_update: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  schedule_change: 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400',
  agent_insight: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  meeting: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400',
  system: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
}

export default function NotificationsPage() {
  const [page, setPage] = useState(1)
  const [isReadFilter, setIsReadFilter] = useState<boolean | undefined>(undefined)

  const { data, isLoading, error, refetch } = useNotifications({
    page,
    page_size: 20,
    is_read: isReadFilter,
    sort_order: 'desc',
  })

  const markRead = useMarkNotificationRead()
  const deleteNotif = useDeleteNotification()

  if (isLoading) return <PageLoader />
  if (error) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Notifications</h1>
        <div className="flex gap-2">
          {[
            { label: 'All', value: undefined },
            { label: 'Unread', value: false },
            { label: 'Read', value: true },
          ].map((opt) => (
            <button
              key={String(opt.value)}
              onClick={() => { setIsReadFilter(opt.value); setPage(1) }}
              className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-colors ${
                isReadFilter === opt.value
                  ? 'bg-blue-600 text-white'
                  : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 border border-gray-200 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {data?.items.length === 0 ? (
        <EmptyState icon={Bell} title="No notifications" description="You're all caught up!" />
      ) : (
        <div className="space-y-2">
          {data?.items.map((n) => (
            <div
              key={n.id}
              className={`bg-white dark:bg-gray-900 rounded-xl border p-4 transition-colors ${
                n.is_read
                  ? 'border-gray-200 dark:border-gray-800'
                  : 'border-blue-200 dark:border-blue-800 bg-blue-50/30 dark:bg-blue-900/10'
              }`}
            >
              <div className="flex items-start gap-3">
                <div className={`mt-0.5 h-2 w-2 rounded-full flex-shrink-0 ${n.is_read ? 'bg-gray-300 dark:bg-gray-600' : 'bg-blue-500'}`} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <p className="font-medium text-sm text-gray-900 dark:text-gray-100">{n.title}</p>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${TYPE_COLORS[n.notification_type] ?? TYPE_COLORS.system}`}>
                      {n.notification_type.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="text-sm text-gray-600 dark:text-gray-400">{n.message}</p>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">{formatRelativeTime(n.created_at)}</p>
                </div>
                <div className="flex gap-1 flex-shrink-0">
                  {!n.is_read && (
                    <button
                      onClick={() => markRead.mutate(n.id)}
                      className="p-1.5 text-gray-400 hover:text-green-500 transition-colors"
                      aria-label="Mark as read"
                    >
                      <Check className="h-4 w-4" />
                    </button>
                  )}
                  <button
                    onClick={() => deleteNotif.mutate(n.id)}
                    className="p-1.5 text-gray-400 hover:text-red-500 transition-colors"
                    aria-label="Delete notification"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
          <Pagination page={page} totalPages={data?.total_pages ?? 1} onPageChange={setPage} />
        </div>
      )}
    </div>
  )
}
