import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search, FolderKanban } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { useProjects, useCreateProject, useDeleteProject, useUpdateProject } from '@/hooks/useProjects'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea, Select } from '@/components/common/FormFields'
import { Pagination } from '@/components/common/Pagination'
import { getStatusColor, formatDate, getErrorMessage } from '@/utils'
import type { ProjectResponse } from '@/types'

const createSchema = z.object({
  title: z.string().min(1, 'Title is required').max(255),
  description: z.string().max(5000).optional(),
  deadline: z.string().optional(),
})
type CreateForm = z.infer<typeof createSchema>

const STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'active', label: 'Active' },
  { value: 'on_hold', label: 'On Hold' },
  { value: 'completed', label: 'Completed' },
  { value: 'archived', label: 'Archived' },
]

export default function ProjectsPage() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [showCreate, setShowCreate] = useState(false)

  const { data, isLoading, error, refetch } = useProjects({
    page,
    page_size: 20,
    search: search || undefined,
    status: statusFilter || undefined,
    sort_by: 'updated_at',
    sort_order: 'desc',
  })

  const createProject = useCreateProject()
  const deleteProject = useDeleteProject()

  const { register, handleSubmit, reset, formState: { errors } } = useForm<CreateForm>({
    resolver: zodResolver(createSchema),
  })

  const onSubmit = async (form: CreateForm) => {
    try {
      await createProject.mutateAsync({
        title: form.title,
        description: form.description || undefined,
        deadline: form.deadline ? new Date(form.deadline).toISOString() : undefined,
      })
      toast.success('Project created!')
      reset()
      setShowCreate(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleDelete = async (p: ProjectResponse) => {
    if (!confirm(`Archive "${p.title}"?`)) return
    try {
      await deleteProject.mutateAsync(p.id)
      toast.success('Project archived')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (isLoading) return <PageLoader />
  if (error) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Projects</h1>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" /> New Project
        </Button>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
          <input
            type="search"
            placeholder="Search projects..."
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
          {STATUS_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>

      {/* List */}
      {data?.items.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="No projects found"
          description={search || statusFilter ? 'Try adjusting your filters.' : 'Create your first project to get started.'}
          action={
            !search && !statusFilter ? (
              <Button onClick={() => setShowCreate(true)}>
                <Plus className="h-4 w-4" /> New Project
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {data?.items.map((p) => (
            <div
              key={p.id}
              className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5 hover:border-blue-300 dark:hover:border-blue-700 transition-colors"
            >
              <div className="flex items-start justify-between gap-2 mb-3">
                <Link
                  to={`/projects/${p.id}`}
                  className="font-semibold text-gray-900 dark:text-gray-100 hover:text-blue-600 dark:hover:text-blue-400 line-clamp-2"
                >
                  {p.title}
                </Link>
                <span className={`text-xs px-2 py-0.5 rounded-full font-medium flex-shrink-0 ${getStatusColor(p.status)}`}>
                  {p.status}
                </span>
              </div>
              {p.description && (
                <p className="text-sm text-gray-500 dark:text-gray-400 line-clamp-2 mb-3">{p.description}</p>
              )}
              <div className="flex items-center justify-between text-xs text-gray-400 dark:text-gray-500">
                <span>{p.deadline ? `Due ${formatDate(p.deadline)}` : 'No deadline'}</span>
                <button
                  onClick={() => handleDelete(p)}
                  className="text-red-400 hover:text-red-600 transition-colors"
                >
                  Archive
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Pagination page={page} totalPages={data?.total_pages ?? 1} onPageChange={setPage} />

      {/* Create Modal */}
      <Modal isOpen={showCreate} onClose={() => { setShowCreate(false); reset() }} title="New Project">
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <Input label="Title" placeholder="Project title" error={errors.title?.message} {...register('title')} />
          <Textarea label="Description" placeholder="Optional description" rows={3} error={errors.description?.message} {...register('description')} />
          <Input label="Deadline" type="datetime-local" error={errors.deadline?.message} {...register('deadline')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowCreate(false); reset() }}>Cancel</Button>
            <Button type="submit" isLoading={createProject.isPending}>Create</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
