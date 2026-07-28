import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckSquare, Search } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { projectsApi, goalsApi } from '@/api'
import { useTasks } from '@/hooks/useTasks'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { EmptyState } from '@/components/common/EmptyState'
import { Pagination } from '@/components/common/Pagination'
import { getStatusColor, getPriorityColor, formatDate } from '@/utils'

export default function TasksPage() {
  const [selectedProject, setSelectedProject] = useState('')
  const [selectedGoal, setSelectedGoal] = useState('')
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const { data: projects } = useQuery({
    queryKey: ['projects-for-tasks'],
    queryFn: () => projectsApi.list({ page_size: 100 }),
  })

  const { data: goals } = useQuery({
    queryKey: ['goals-for-tasks', selectedProject],
    queryFn: () => goalsApi.list(selectedProject, { page_size: 100 }),
    enabled: !!selectedProject,
  })

  const { data: tasks, isLoading } = useTasks(selectedGoal, {
    page,
    page_size: 20,
    search: search || undefined,
    status: statusFilter || undefined,
  })

  return (
    <div className="space-y-5">
      <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Tasks</h1>

      <div className="flex flex-col sm:flex-row gap-3 flex-wrap">
        <select
          value={selectedProject}
          onChange={(e) => { setSelectedProject(e.target.value); setSelectedGoal(''); setPage(1) }}
          className="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="">Select project…</option>
          {projects?.items.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
        </select>

        {selectedProject && (
          <select
            value={selectedGoal}
            onChange={(e) => { setSelectedGoal(e.target.value); setPage(1) }}
            className="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">Select goal…</option>
            {goals?.items.map((g) => <option key={g.id} value={g.id}>{g.title}</option>)}
          </select>
        )}

        {selectedGoal && (
          <>
            <div className="relative flex-1 min-w-[160px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
              <input
                type="search"
                placeholder="Search tasks…"
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
              className="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              <option value="">All statuses</option>
              <option value="pending">Pending</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
              <option value="blocked">Blocked</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </>
        )}
      </div>

      {!selectedGoal ? (
        <EmptyState icon={CheckSquare} title="Select a goal" description="Choose a project and goal above to view tasks." />
      ) : isLoading ? (
        <PageLoader />
      ) : tasks?.items.length === 0 ? (
        <EmptyState icon={CheckSquare} title="No tasks" description="This goal has no tasks yet. Open the goal to add one." />
      ) : (
        <div className="space-y-2">
          {tasks?.items.map((t) => (
            <div key={t.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
              <div className="flex items-start gap-3">
                <div className={`mt-0.5 h-2 w-2 rounded-full flex-shrink-0 ${t.status === 'completed' ? 'bg-green-500' : t.status === 'in_progress' ? 'bg-blue-500' : 'bg-gray-300'}`} />
                <div className="flex-1 min-w-0">
                  <Link
                    to={`/tasks/${t.id}?goal_id=${selectedGoal}`}
                    className={`font-medium hover:text-blue-600 dark:hover:text-blue-400 ${t.status === 'completed' ? 'line-through text-gray-400' : 'text-gray-900 dark:text-gray-100'}`}
                  >
                    {t.title}
                  </Link>
                  <div className="flex items-center gap-2 mt-1 flex-wrap">
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(t.status)}`}>{t.status}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(t.priority)}`}>{t.priority}</span>
                    {t.estimated_hours && <span className="text-xs text-gray-400">{t.estimated_hours}h</span>}
                    {t.end_time && <span className="text-xs text-gray-400">Due {formatDate(t.end_time)}</span>}
                  </div>
                </div>
              </div>
            </div>
          ))}
          <Pagination page={page} totalPages={tasks?.total_pages ?? 1} onPageChange={setPage} />
        </div>
      )}
    </div>
  )
}
