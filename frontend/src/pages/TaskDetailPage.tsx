import { useState } from 'react'
import { useParams, Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Plus, Clock, TrendingUp } from 'lucide-react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { useTask, useUpdateTask, useDeleteTask } from '@/hooks/useTasks'
import { progressApi, workSessionApi } from '@/api'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea, Select } from '@/components/common/FormFields'
import { getStatusColor, getPriorityColor, formatDate, formatDateTime, getErrorMessage } from '@/utils'

const progressSchema = z.object({
  completion_percentage: z.string().refine((v) => {
    const n = parseFloat(v)
    return !isNaN(n) && n >= 0 && n <= 100
  }, 'Must be 0–100'),
  notes: z.string().max(2000).optional(),
})
type ProgressForm = z.infer<typeof progressSchema>

export default function TaskDetailPage() {
  const { id: taskId } = useParams<{ id: string }>()
  const [searchParams] = useSearchParams()
  const goalId = searchParams.get('goal_id') ?? ''
  const [showProgress, setShowProgress] = useState(false)
  const [showSession, setShowSession] = useState(false)

  const { data: task, isLoading, error, refetch } = useTask(taskId!, goalId)
  const updateTask = useUpdateTask()
  const deleteTask = useDeleteTask()
  const qc = useQueryClient()

  const { data: progressData } = useQuery({
    queryKey: ['progress', taskId],
    queryFn: () => progressApi.getTaskProgress(taskId!),
    enabled: !!taskId,
  })

  const logProgress = useMutation({
    mutationFn: (payload: { task_id: string; completion_percentage: number; notes?: string }) =>
      progressApi.log(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['progress', taskId] })
      qc.invalidateQueries({ queryKey: ['tasks'] })
    },
  })

  const startSession = useMutation({
    mutationFn: () => workSessionApi.start({ task_id: taskId! }),
    onSuccess: () => toast.success('Work session started!'),
  })

  const progressForm = useForm<ProgressForm>({ resolver: zodResolver(progressSchema) })

  const onLogProgress = async (form: ProgressForm) => {
    try {
      await logProgress.mutateAsync({
        task_id: taskId!,
        completion_percentage: parseFloat(form.completion_percentage),
        notes: form.notes || undefined,
      })
      toast.success('Progress logged!')
      progressForm.reset()
      setShowProgress(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (isLoading) return <PageLoader />
  if (error || !task) return <ErrorState error={error} onRetry={refetch} />

  const latestPct = progressData?.latest_percentage ?? 0

  return (
    <div className="space-y-6 max-w-3xl">
      {/* Header */}
      <div className="flex items-start gap-4">
        <Link
          to={goalId ? `/goals/${task.goal_id}?project_id=` : '/tasks'}
          className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors mt-0.5"
        >
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">{task.title}</h1>
          <div className="flex items-center gap-2 mt-2 flex-wrap">
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getStatusColor(task.status)}`}>{task.status}</span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${getPriorityColor(task.priority)}`}>{task.priority}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" onClick={() => setShowProgress(true)}>
            <TrendingUp className="h-4 w-4" /> Log Progress
          </Button>
          <Button size="sm" variant="ghost" onClick={() => startSession.mutate()}>
            <Clock className="h-4 w-4" /> Start Session
          </Button>
        </div>
      </div>

      {/* Details */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5 space-y-4">
        {task.description && (
          <div>
            <p className="text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-1">Description</p>
            <p className="text-sm text-gray-700 dark:text-gray-300">{task.description}</p>
          </div>
        )}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
          <div>
            <p className="text-xs text-gray-500 dark:text-gray-400">Estimated</p>
            <p className="font-medium text-gray-900 dark:text-gray-100">{task.estimated_hours ? `${task.estimated_hours}h` : '—'}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500 dark:text-gray-400">Actual</p>
            <p className="font-medium text-gray-900 dark:text-gray-100">{task.actual_hours ? `${task.actual_hours}h` : '—'}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500 dark:text-gray-400">Start</p>
            <p className="font-medium text-gray-900 dark:text-gray-100">{formatDate(task.start_time)}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500 dark:text-gray-400">End</p>
            <p className="font-medium text-gray-900 dark:text-gray-100">{formatDate(task.end_time)}</p>
          </div>
        </div>
      </div>

      {/* Progress */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-semibold text-gray-900 dark:text-gray-100">Progress</h2>
          <span className="text-sm font-bold text-blue-600 dark:text-blue-400">{latestPct}%</span>
        </div>
        <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-4">
          <div
            className="bg-blue-600 h-2 rounded-full transition-all duration-500"
            style={{ width: `${latestPct}%` }}
          />
        </div>
        {progressData?.logs && progressData.logs.length > 0 ? (
          <ul className="space-y-2 max-h-48 overflow-y-auto">
            {progressData.logs.map((log) => (
              <li key={log.id} className="flex items-center justify-between text-sm">
                <span className="text-gray-600 dark:text-gray-400">{log.notes || 'Progress update'}</span>
                <div className="flex items-center gap-3">
                  <span className="font-medium text-gray-900 dark:text-gray-100">{log.completion_percentage}%</span>
                  <span className="text-xs text-gray-400">{formatDateTime(log.logged_at)}</span>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-gray-400 dark:text-gray-500">No progress logged yet.</p>
        )}
      </div>

      {/* Log Progress Modal */}
      <Modal isOpen={showProgress} onClose={() => { setShowProgress(false); progressForm.reset() }} title="Log Progress">
        <form onSubmit={progressForm.handleSubmit(onLogProgress)} className="space-y-4">
          <Input
            label="Completion %"
            type="number"
            min="0"
            max="100"
            step="1"
            placeholder="e.g. 75"
            error={progressForm.formState.errors.completion_percentage?.message}
            {...progressForm.register('completion_percentage')}
          />
          <Textarea label="Notes" placeholder="Optional notes" rows={2} {...progressForm.register('notes')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowProgress(false); progressForm.reset() }}>Cancel</Button>
            <Button type="submit" isLoading={logProgress.isPending}>Log</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
