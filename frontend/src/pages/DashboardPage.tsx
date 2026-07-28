import { useQuery } from '@tanstack/react-query'
import { FolderKanban, Target, CheckSquare, Bot, TrendingUp, Clock } from 'lucide-react'
import { projectsApi, goalsApi, tasksApi, notificationsApi, aiApi } from '@/api'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { Badge } from '@/components/common/Badge'
import { useAuth } from '@/context/AuthContext'
import { formatRelativeTime, getStatusColor, getPriorityColor } from '@/utils'
import type { ProjectResponse, GoalResponse, TaskResponse } from '@/types'

function StatCard({
  icon: Icon,
  label,
  value,
  sub,
  color,
}: {
  icon: React.ElementType
  label: string
  value: number | string
  sub?: string
  color: string
}) {
  return (
    <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-gray-500 dark:text-gray-400">{label}</span>
        <div className={`p-2 rounded-lg ${color}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{value}</p>
      {sub && <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{sub}</p>}
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()

  const { data: projects, isLoading: loadingProjects, error: projectsError, refetch: refetchProjects } = useQuery({
    queryKey: ['dashboard-projects'],
    queryFn: () => projectsApi.list({ page_size: 5, sort_by: 'updated_at', sort_order: 'desc' }),
  })

  const { data: notifications } = useQuery({
    queryKey: ['dashboard-notifications'],
    queryFn: () => notificationsApi.list({ page_size: 5, sort_order: 'desc' }),
  })

  const { data: aiHealth } = useQuery({
    queryKey: ['ai-health'],
    queryFn: () => aiApi.health(),
  })

  if (loadingProjects) return <PageLoader />
  if (projectsError) return <ErrorState error={projectsError} onRetry={refetchProjects} />

  const activeProjects = projects?.items.filter((p) => p.status === 'active').length ?? 0
  const completedProjects = projects?.items.filter((p) => p.status === 'completed').length ?? 0

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">
          Good {getGreeting()}, {user?.full_name?.split(' ')[0]}!
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Here's what's happening with your projects today.
        </p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={FolderKanban}
          label="Total Projects"
          value={projects?.total ?? 0}
          sub={`${activeProjects} active`}
          color="bg-blue-50 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400"
        />
        <StatCard
          icon={Target}
          label="Completed"
          value={completedProjects}
          sub="projects done"
          color="bg-green-50 text-green-600 dark:bg-green-900/30 dark:text-green-400"
        />
        <StatCard
          icon={Bot}
          label="AI Agents"
          value={aiHealth?.registered_agents ?? '—'}
          sub={aiHealth ? `${aiHealth.registry_status}` : 'checking...'}
          color="bg-purple-50 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400"
        />
        <StatCard
          icon={TrendingUp}
          label="AI Tools"
          value={aiHealth?.registered_tools ?? '—'}
          sub="registered"
          color="bg-orange-50 text-orange-600 dark:bg-orange-900/30 dark:text-orange-400"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Projects */}
        <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-gray-900 dark:text-gray-100">Recent Projects</h2>
            <a href="/projects" className="text-xs text-blue-600 hover:text-blue-700 dark:text-blue-400">
              View all
            </a>
          </div>
          {projects?.items.length === 0 ? (
            <p className="text-sm text-gray-500 dark:text-gray-400 py-4 text-center">No projects yet</p>
          ) : (
            <ul className="space-y-3">
              {projects?.items.map((p: ProjectResponse) => (
                <li key={p.id} className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <a
                      href={`/projects/${p.id}`}
                      className="text-sm font-medium text-gray-900 dark:text-gray-100 hover:text-blue-600 dark:hover:text-blue-400 truncate block"
                    >
                      {p.title}
                    </a>
                    <p className="text-xs text-gray-400 dark:text-gray-500">
                      {formatRelativeTime(p.updated_at)}
                    </p>
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded-full font-medium flex-shrink-0 ${getStatusColor(p.status)}`}>
                    {p.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Recent Notifications */}
        <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-gray-900 dark:text-gray-100">Recent Activity</h2>
            <a href="/notifications" className="text-xs text-blue-600 hover:text-blue-700 dark:text-blue-400">
              View all
            </a>
          </div>
          {!notifications?.items.length ? (
            <p className="text-sm text-gray-500 dark:text-gray-400 py-4 text-center">No recent activity</p>
          ) : (
            <ul className="space-y-3">
              {notifications?.items.map((n) => (
                <li key={n.id} className="flex items-start gap-3">
                  <div className={`mt-0.5 h-2 w-2 rounded-full flex-shrink-0 ${n.is_read ? 'bg-gray-300 dark:bg-gray-600' : 'bg-blue-500'}`} />
                  <div className="min-w-0">
                    <p className="text-sm text-gray-900 dark:text-gray-100 font-medium truncate">{n.title}</p>
                    <p className="text-xs text-gray-400 dark:text-gray-500">{formatRelativeTime(n.created_at)}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* AI Health */}
      {aiHealth && (
        <div className="bg-gradient-to-r from-blue-600 to-purple-600 rounded-xl p-5 text-white">
          <div className="flex items-center gap-3 mb-3">
            <Bot className="h-5 w-5" />
            <h2 className="font-semibold">AI Orchestration Status</h2>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div>
              <p className="text-blue-100 text-xs">Registry</p>
              <p className="font-bold capitalize">{aiHealth.registry_status}</p>
            </div>
            <div>
              <p className="text-blue-100 text-xs">Agents</p>
              <p className="font-bold">{aiHealth.registered_agents} / {aiHealth.total_agent_types}</p>
            </div>
            <div>
              <p className="text-blue-100 text-xs">Orchestrator</p>
              <p className="font-bold">{aiHealth.orchestrator_available ? 'Online' : 'Offline'}</p>
            </div>
            <div>
              <p className="text-blue-100 text-xs">Workflow Engine</p>
              <p className="font-bold">{aiHealth.workflow_engine_available ? 'Online' : 'Offline'}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function getGreeting() {
  const h = new Date().getHours()
  if (h < 12) return 'morning'
  if (h < 17) return 'afternoon'
  return 'evening'
}
