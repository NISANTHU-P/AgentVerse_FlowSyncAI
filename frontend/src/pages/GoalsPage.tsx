import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Target, Search } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { projectsApi } from '@/api'
import { useGoals } from '@/hooks/useGoals'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { EmptyState } from '@/components/common/EmptyState'
import { Pagination } from '@/components/common/Pagination'
import { getStatusColor, getPriorityColor, formatDate } from '@/utils'

export default function GoalsPage() {
  const [selectedProject, setSelectedProject] = useState('')
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')

  const { data: projects } = useQuery({
    queryKey: ['projects-for-goals'],
    queryFn: () => projectsApi.list({ page_size: 100 }),
  })

  const { data: goals, isLoading } = useGoals(selectedProject, {
    page,
    page_size: 20,
    search: search || undefined,
  })

  return (
    <div className="space-y-5">
      <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Goals</h1>

      <div className="flex flex-col sm:flex-row gap-3">
        <select
          value={selectedProject}
          onChange={(e) => { setSelectedProject(e.target.value); setPage(1) }}
          className="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="">Select a project…</option>
          {projects?.items.map((p) => (
            <option key={p.id} value={p.id}>{p.title}</option>
          ))}
        </select>
        {selectedProject && (
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <input
              type="search"
              placeholder="Search goals…"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1) }}
              className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
        )}
      </div>

      {!selectedProject ? (
        <EmptyState icon={Target} title="Select a project" description="Choose a project above to view its goals." />
      ) : isLoading ? (
        <PageLoader />
      ) : goals?.items.length === 0 ? (
        <EmptyState icon={Target} title="No goals" description="This project has no goals yet. Open the project to add one." />
      ) : (
        <div className="space-y-3">
          {goals?.items.map((g) => (
            <div key={g.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <Link
                    to={`/goals/${g.id}?project_id=${selectedProject}`}
                    className="font-medium text-gray-900 dark:text-gray-100 hover:text-blue-600 dark:hover:text-blue-400"
                  >
                    {g.title}
                  </Link>
                  {g.description && (
                    <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5 line-clamp-1">{g.description}</p>
                  )}
                  <div className="flex items-center gap-2 mt-2 flex-wrap">
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(g.status)}`}>{g.status}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(g.priority)}`}>{g.priority}</span>
                    {g.deadline && <span className="text-xs text-gray-400">Due {formatDate(g.deadline)}</span>}
                  </div>
                </div>
              </div>
            </div>
          ))}
          <Pagination page={page} totalPages={goals?.total_pages ?? 1} onPageChange={setPage} />
        </div>
      )}
    </div>
  )
}
