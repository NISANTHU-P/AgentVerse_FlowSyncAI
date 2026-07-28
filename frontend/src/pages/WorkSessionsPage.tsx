import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Play, Square, Clock, History } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { workSessionApi } from '@/api'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea } from '@/components/common/FormFields'
import { Pagination } from '@/components/common/Pagination'
import { formatDateTime, getErrorMessage } from '@/utils'

const startSchema = z.object({
  task_id: z.string().min(1, 'Task ID is required'),
  notes: z.string().optional(),
})
const endSchema = z.object({
  interruptions: z.string().optional(),
  focus_score: z.string().optional(),
  notes: z.string().optional(),
})
type StartForm = z.infer<typeof startSchema>
type EndForm = z.infer<typeof endSchema>

export default function WorkSessionsPage() {
  const [page, setPage] = useState(1)
  const [showStart, setShowStart] = useState(false)
  const [showEnd, setShowEnd] = useState(false)
  const qc = useQueryClient()

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['work-sessions', page],
    queryFn: () => workSessionApi.getHistory({ page, page_size: 20, sort_order: 'desc' }),
  })

  const startSession = useMutation({
    mutationFn: (payload: { task_id: string; notes?: string }) => workSessionApi.start(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['work-sessions'] })
      toast.success('Session started!')
      setShowStart(false)
      startForm.reset()
    },
    onError: (err) => toast.error(getErrorMessage(err)),
  })

  const endSession = useMutation({
    mutationFn: (payload: { interruptions?: number; focus_score?: number; notes?: string }) =>
      workSessionApi.end(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['work-sessions'] })
      toast.success('Session ended!')
      setShowEnd(false)
      endForm.reset()
    },
    onError: (err) => toast.error(getErrorMessage(err)),
  })

  const startForm = useForm<StartForm>({ resolver: zodResolver(startSchema) })
  const endForm = useForm<EndForm>({ resolver: zodResolver(endSchema) })

  const onStart = (form: StartForm) => {
    startSession.mutate({ task_id: form.task_id, notes: form.notes || undefined })
  }

  const onEnd = (form: EndForm) => {
    endSession.mutate({
      interruptions: form.interruptions ? parseInt(form.interruptions) : undefined,
      focus_score: form.focus_score ? parseFloat(form.focus_score) : undefined,
      notes: form.notes || undefined,
    })
  }

  if (isLoading) return <PageLoader />
  if (error) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Work Sessions</h1>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setShowEnd(true)}>
            <Square className="h-4 w-4" /> End Session
          </Button>
          <Button onClick={() => setShowStart(true)}>
            <Play className="h-4 w-4" /> Start Session
          </Button>
        </div>
      </div>

      {data?.items.length === 0 ? (
        <EmptyState
          icon={Clock}
          title="No work sessions"
          description="Start a focused work session on a task to track your time."
          action={<Button onClick={() => setShowStart(true)}><Play className="h-4 w-4" /> Start Session</Button>}
        />
      ) : (
        <div className="space-y-3">
          {data?.items.map((s) => (
            <div key={s.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <div className={`h-2 w-2 rounded-full flex-shrink-0 ${s.ended_at ? 'bg-gray-400' : 'bg-green-500 animate-pulse'}`} />
                    <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
                      Task: <span className="font-mono text-xs">{s.task_id.slice(0, 8)}…</span>
                    </p>
                    {!s.ended_at && (
                      <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400 font-medium">
                        Active
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-gray-400 dark:text-gray-500">
                    Started: {formatDateTime(s.started_at)}
                    {s.ended_at && ` · Ended: ${formatDateTime(s.ended_at)}`}
                  </p>
                </div>
                <div className="text-right flex-shrink-0">
                  {s.duration_minutes != null && (
                    <p className="text-sm font-bold text-gray-900 dark:text-gray-100">{s.duration_minutes}m</p>
                  )}
                  {s.focus_score != null && (
                    <p className="text-xs text-gray-400">Focus: {s.focus_score.toFixed(1)}/10</p>
                  )}
                  {s.interruptions > 0 && (
                    <p className="text-xs text-orange-500">{s.interruptions} interruptions</p>
                  )}
                </div>
              </div>
              {s.notes && <p className="text-sm text-gray-500 dark:text-gray-400 mt-2 border-t border-gray-100 dark:border-gray-800 pt-2">{s.notes}</p>}
            </div>
          ))}
          <Pagination page={page} totalPages={data?.total_pages ?? 1} onPageChange={setPage} />
        </div>
      )}

      {/* Start Modal */}
      <Modal isOpen={showStart} onClose={() => { setShowStart(false); startForm.reset() }} title="Start Work Session">
        <form onSubmit={startForm.handleSubmit(onStart)} className="space-y-4">
          <Input
            label="Task ID"
            placeholder="Paste the task UUID"
            error={startForm.formState.errors.task_id?.message}
            {...startForm.register('task_id')}
          />
          <Textarea label="Notes" placeholder="Optional session notes" rows={2} {...startForm.register('notes')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowStart(false); startForm.reset() }}>Cancel</Button>
            <Button type="submit" isLoading={startSession.isPending}><Play className="h-4 w-4" /> Start</Button>
          </div>
        </form>
      </Modal>

      {/* End Modal */}
      <Modal isOpen={showEnd} onClose={() => { setShowEnd(false); endForm.reset() }} title="End Work Session">
        <form onSubmit={endForm.handleSubmit(onEnd)} className="space-y-4">
          <Input label="Interruptions" type="number" min="0" placeholder="0" {...endForm.register('interruptions')} />
          <Input label="Focus Score (0–10)" type="number" min="0" max="10" step="0.1" placeholder="e.g. 8.5" {...endForm.register('focus_score')} />
          <Textarea label="Notes" placeholder="Optional session notes" rows={2} {...endForm.register('notes')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowEnd(false); endForm.reset() }}>Cancel</Button>
            <Button type="submit" isLoading={endSession.isPending}><Square className="h-4 w-4" /> End Session</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
