import { useState } from 'react'
import { useParams, Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Plus, Trash2, CheckSquare } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { useGoal, useUpdateGoal, useDeleteGoal } from '@/hooks/useGoals'
import { useTasks, useCreateTask, useDeleteTask, useUpdateTask } from '@/hooks/useTasks'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea, Select } from '@/components/common/FormFields'
import { Pagination } from '@/components/common/Pagination'
import { getStatusColor, getPriorityColor, formatDate, getErrorMessage } from '@/utils'

const taskSchema = z.object({
  title: z.string().min(1, 'Title is required').max(255),
  description: z.string().max(5000).optional(),
  priority: z.enum(['low', 'medium', 'high', 'critical']),
  estimated_hours: z.string().optional(),
})
type TaskForm = z.infer<typeof taskSchema>

export default function GoalDetailPage() {
  const { id: goalId } = useParams<{ id: string }>()
  const [searchParams] = useSearchParams()
  const projectId = searchParams.get('project_id') ?? ''
  const navigate = useNavigate()
  const [taskPage, setTaskPage] = useState(1)
  const [showCreateTask, setShowCreateTask] = useState(false)

  const { data: goal, isLoading, error, refetch } = useGoal(goalId!, projectId)
  const { data: tasks, isLoading: loadingTasks } = useTasks(goalId!, { page: taskPage })
  const createTask = useCreateTask()
  const deleteTask = useDeleteTask()
  const updateTask = useUpdateTask()
  const deleteGoal = useDeleteGoal()

  const taskForm = useForm<TaskForm>({ resolver: zodResolver(taskSchema), defaultValues: { priority: 'medium' } })

  const onCreateTask = async (form: TaskForm) => {
    try {
      await createTask.mutateAsync({
        goal_id: goalId!,
        title: form.title,
        description: form.description || undefined,
        priority: form.priority,
        estimated_hours: form.estimated_hours ? parseFloat(form.estimated_hours) : undefined,
      })
      toast.success('Task created!')
      taskForm.reset()
      setShowCreateTask(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleCompleteTask = async (taskId: string) => {
    try {
      await updateTask.mutateAsync({ taskId, goalId: goalId!, payload: { status: 'completed' } })
      toast.success('Task completed!')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleDeleteTask = async (taskId: string, title: string) => {
    if (!confirm(`Delete task "${title}"?`)) return
    try {
      await deleteTask.mutateAsync({ taskId, goalId: goalId! })
      toast.success('Task deleted')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const handleDeleteGoal = async () => {
    if (!confirm(`Delete goal "${goal?.title}"?`)) return
    try {
      await deleteGoal.mutateAsync({ goalId: goalId!, projectId })
      toast.success('Goal deleted')
      navigate(projectId ? `/projects/${projectId}` : '/goals')
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (isLoading) return <PageLoader />
  if (error || !goal) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start gap-4">
        <Link
          to={projectId ? `/projects/${projectId}` : '/goals'}
          className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors mt-0.5"
        >
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">{goal.title}</h1>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(goal.status)}`}>{goal.status}</span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(goal.priority)}`}>{goal.priority}</span>
          </div>
          {goal.description && <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">{goal.description}</p>}
          {goal.deadline && <p className="text-xs text-gray-400 mt-1">Due {formatDate(goal.deadline)}</p>}
        </div>
        <Button variant="danger" size="sm" onClick={handleDeleteGoal}>
          <Trash2 className="h-4 w-4" />
        </Button>
      </div>

      {/* Tasks */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-gray-900 dark:text-gray-100">Tasks</h2>
          <Button size="sm" onClick={() => setShowCreateTask(true)}>
            <Plus className="h-4 w-4" /> Add Task
          </Button>
        </div>

        {loadingTasks ? (
          <PageLoader />
        ) : tasks?.items.length === 0 ? (
          <EmptyState
            icon={CheckSquare}
            title="No tasks yet"
            description="Add tasks to track work for this goal."
            action={<Button size="sm" onClick={() => setShowCreateTask(true)}><Plus className="h-4 w-4" /> Add Task</Button>}
          />
        ) : (
          <div className="space-y-2">
            {tasks?.items.map((t) => (
              <div key={t.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
                <div className="flex items-start gap-3">
                  <button
                    onClick={() => t.status !== 'completed' && t.status !== 'cancelled' && handleCompleteTask(t.id)}
                    className={`mt-0.5 h-5 w-5 rounded border-2 flex-shrink-0 transition-colors ${
                      t.status === 'completed'
                        ? 'bg-green-500 border-green-500'
                        : 'border-gray-300 dark:border-gray-600 hover:border-blue-500'
                    }`}
                    aria-label={t.status === 'completed' ? 'Completed' : 'Mark complete'}
                  >
                    {t.status === 'completed' && (
                      <svg className="h-full w-full text-white p-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                      </svg>
                    )}
                  </button>
                  <div className="flex-1 min-w-0">
                    <Link
                      to={`/tasks/${t.id}?goal_id=${goalId}`}
                      className={`font-medium hover:text-blue-600 dark:hover:text-blue-400 ${
                        t.status === 'completed' ? 'line-through text-gray-400' : 'text-gray-900 dark:text-gray-100'
                      }`}
                    >
                      {t.title}
                    </Link>
                    <div className="flex items-center gap-2 mt-1">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(t.status)}`}>{t.status}</span>
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(t.priority)}`}>{t.priority}</span>
                      {t.estimated_hours && <span className="text-xs text-gray-400">{t.estimated_hours}h est.</span>}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDeleteTask(t.id, t.title)}
                    className="p-1.5 text-gray-400 hover:text-red-500 transition-colors flex-shrink-0"
                    aria-label="Delete task"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
            <Pagination page={taskPage} totalPages={tasks?.total_pages ?? 1} onPageChange={setTaskPage} />
          </div>
        )}
      </div>

      {/* Create Task Modal */}
      <Modal isOpen={showCreateTask} onClose={() => { setShowCreateTask(false); taskForm.reset() }} title="New Task">
        <form onSubmit={taskForm.handleSubmit(onCreateTask)} className="space-y-4">
          <Input label="Title" placeholder="Task title" error={taskForm.formState.errors.title?.message} {...taskForm.register('title')} />
          <Textarea label="Description" placeholder="Optional" rows={2} {...taskForm.register('description')} />
          <Select
            label="Priority"
            options={[
              { value: 'low', label: 'Low' },
              { value: 'medium', label: 'Medium' },
              { value: 'high', label: 'High' },
              { value: 'critical', label: 'Critical' },
            ]}
            {...taskForm.register('priority')}
          />
          <Input label="Estimated Hours" type="number" step="0.5" min="0" placeholder="e.g. 2.5" {...taskForm.register('estimated_hours')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowCreateTask(false); taskForm.reset() }}>Cancel</Button>
            <Button type="submit" isLoading={createTask.isPending}>Create</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
