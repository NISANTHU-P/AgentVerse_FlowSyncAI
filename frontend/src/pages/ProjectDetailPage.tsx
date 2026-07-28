import { useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Plus, Edit2, Trash2, Target } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { useProject, useUpdateProject, useDeleteProject } from '@/hooks/useProjects'
import { useGoals, useCreateGoal, useDeleteGoal } from '@/hooks/useGoals'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea, Select } from '@/components/common/FormFields'
import { Pagination } from '@/components/common/Pagination'
import { getStatusColor, getPriorityColor, formatDate, getErrorMessage } from '@/utils'
import type { GoalCreate } from '@/types'

const goalSchema = z.object({
  title: z.string().min(1, 'Title is required').max(255),
  description: z.string().max(5000).optional(),
  priority: z.enum(['low', 'medium', 'high', 'critical']),
  deadline: z.string().optional(),
})
type GoalForm = z.infer<typeof goalSchema>

const editSchema = z.object({
  title: z.string().min(1).max(255),
  description: z.string().max(5000).optional(),
  status: z.enum(['active', 'completed', 'archived', 'on_hold']),
  deadline: z.string().optional(),
})
type EditForm = z.infer<typeof editSchema>

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [goalPage, setGoalPage] = useState(1)
  const [showCreateGoal, setShowCreateGoal] = useState(false)
  const [showEditProject, setShowEditProject] = useState(false)

  const { data: project, isLoading, error, refetch } = useProject(id!)
  const { data: goals, isLoading: loadingGoals } = useGoals(id!, { page: goalPage })
  const createGoal = useCreateGoal()
  const deleteGoal = useDeleteGoal()
  const updateProject = useUpdateProject()
  const deleteProject = useDeleteProject()

  const goalForm = useForm<GoalForm>({ resolver: zodResolver(goalSchema), defaultValues: { priority: 'medium' } })
  const editForm = useForm<EditForm>({ resolver: zodResolver(editSchema) })

  const onCreateGoal = async (form: GoalForm) => {
    try {
      await createGoal.mutateAsync({
        project_id: id!,
        title: form.title,
        description: form.description || undefined,
        priority: form.priority,
        deadline: form.deadline ? new Date(form.deadline).toISOString() : undefined,
      })
      toast.success('Goal created!')
      goalForm.reset()
      setShowCreateGoal(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const onEditProject = async (form: EditForm) => {
    try {
      await updateProject.mutateAsync({
        id: id!,
        payload: {
          title: form.title,
          description: form.description || undefined,
          status: form.status,
          deadline: form.deadline ? new Date(form.deadline).toISOString() : undefined,
        },
      })
      toast.success('Project updated!')
      setShowEditProject(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleDeleteProject = async () => {
    if (!confirm(`Archive "${project?.title}"?`)) return
    try {
      await deleteProject.mutateAsync(id!)
      toast.success('Project archived')
      navigate('/projects')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleDeleteGoal = async (goalId: string, title: string) => {
    if (!confirm(`Delete goal "${title}"?`)) return
    try {
      await deleteGoal.mutateAsync({ goalId, projectId: id! })
      toast.success('Goal deleted')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (isLoading) return <PageLoader />
  if (error || !project) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start gap-4">
        <Link to="/projects" className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors mt-0.5">
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">{project.title}</h1>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(project.status)}`}>
              {project.status}
            </span>
          </div>
          {project.description && (
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">{project.description}</p>
          )}
          {project.deadline && (
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">Due {formatDate(project.deadline)}</p>
          )}
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              editForm.reset({
                title: project.title,
                description: project.description ?? '',
                status: project.status,
                deadline: project.deadline ? project.deadline.slice(0, 16) : '',
              })
              setShowEditProject(true)
            }}
          >
            <Edit2 className="h-4 w-4" />
          </Button>
          <Button variant="danger" size="sm" onClick={handleDeleteProject}>
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Goals */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-gray-900 dark:text-gray-100">Goals</h2>
          <Button size="sm" onClick={() => setShowCreateGoal(true)}>
            <Plus className="h-4 w-4" /> Add Goal
          </Button>
        </div>

        {loadingGoals ? (
          <PageLoader />
        ) : goals?.items.length === 0 ? (
          <EmptyState
            icon={Target}
            title="No goals yet"
            description="Add goals to break this project into milestones."
            action={<Button size="sm" onClick={() => setShowCreateGoal(true)}><Plus className="h-4 w-4" /> Add Goal</Button>}
          />
        ) : (
          <div className="space-y-3">
            {goals?.items.map((g) => (
              <div key={g.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link
                      to={`/goals/${g.id}?project_id=${id}`}
                      className="font-medium text-gray-900 dark:text-gray-100 hover:text-blue-600 dark:hover:text-blue-400"
                    >
                      {g.title}
                    </Link>
                    {g.description && (
                      <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5 line-clamp-1">{g.description}</p>
                    )}
                    <div className="flex items-center gap-2 mt-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(g.status)}`}>{g.status}</span>
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(g.priority)}`}>{g.priority}</span>
                      {g.deadline && <span className="text-xs text-gray-400">Due {formatDate(g.deadline)}</span>}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDeleteGoal(g.id, g.title)}
                    className="p-1.5 text-gray-400 hover:text-red-500 transition-colors flex-shrink-0"
                    aria-label="Delete goal"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
            <Pagination page={goalPage} totalPages={goals?.total_pages ?? 1} onPageChange={setGoalPage} />
          </div>
        )}
      </div>

      {/* Create Goal Modal */}
      <Modal isOpen={showCreateGoal} onClose={() => { setShowCreateGoal(false); goalForm.reset() }} title="New Goal">
        <form onSubmit={goalForm.handleSubmit(onCreateGoal)} className="space-y-4">
          <Input label="Title" placeholder="Goal title" error={goalForm.formState.errors.title?.message} {...goalForm.register('title')} />
          <Textarea label="Description" placeholder="Optional" rows={2} {...goalForm.register('description')} />
          <Select
            label="Priority"
            options={[
              { value: 'low', label: 'Low' },
              { value: 'medium', label: 'Medium' },
              { value: 'high', label: 'High' },
              { value: 'critical', label: 'Critical' },
            ]}
            {...goalForm.register('priority')}
          />
          <Input label="Deadline" type="datetime-local" {...goalForm.register('deadline')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowCreateGoal(false); goalForm.reset() }}>Cancel</Button>
            <Button type="submit" isLoading={createGoal.isPending}>Create</Button>
          </div>
        </form>
      </Modal>

      {/* Edit Project Modal */}
      <Modal isOpen={showEditProject} onClose={() => setShowEditProject(false)} title="Edit Project">
        <form onSubmit={editForm.handleSubmit(onEditProject)} className="space-y-4">
          <Input label="Title" error={editForm.formState.errors.title?.message} {...editForm.register('title')} />
          <Textarea label="Description" rows={2} {...editForm.register('description')} />
          <Select
            label="Status"
            options={[
              { value: 'active', label: 'Active' },
              { value: 'on_hold', label: 'On Hold' },
              { value: 'completed', label: 'Completed' },
              { value: 'archived', label: 'Archived' },
            ]}
            {...editForm.register('status')}
          />
          <Input label="Deadline" type="datetime-local" {...editForm.register('deadline')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowEditProject(false)}>Cancel</Button>
            <Button type="submit" isLoading={updateProject.isPending}>Save</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
