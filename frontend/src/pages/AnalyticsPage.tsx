import { BarChart3 } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'

export default function AnalyticsPage() {
  return (
    <div className="space-y-5">
      <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Analytics</h1>
      <EmptyState
        icon={BarChart3}
        title="Analytics coming soon"
        description="The backend does not currently expose a dedicated analytics endpoint. Analytics will be available in a future release when the backend provides aggregated productivity metrics."
      />
    </div>
  )
}
