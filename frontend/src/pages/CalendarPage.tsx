import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2, CalendarDays } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import toast from 'react-hot-toast'
import { apiClient } from '@/api/client'
import type { CalendarEventResponse, PaginatedResponse, APIResponse } from '@/types'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { EmptyState } from '@/components/common/EmptyState'
import { Button } from '@/components/common/Button'
import { Modal } from '@/components/common/Modal'
import { Input, Textarea, Select } from '@/components/common/FormFields'
import { Pagination } from '@/components/common/Pagination'
import { formatDateTime, getErrorMessage } from '@/utils'

const EVENT_TYPES = [
  { value: 'meeting', label: 'Meeting' },
  { value: 'personal', label: 'Personal' },
  { value: 'deadline', label: 'Deadline' },
  { value: 'focus_time', label: 'Focus Time' },
  { value: 'break', label: 'Break' },
  { value: 'task_block', label: 'Task Block' },
  { value: 'work_block', label: 'Work Block' },
]

const RECURRENCE_OPTIONS = [
  { value: 'none', label: 'No recurrence' },
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'monthly', label: 'Monthly' },
]

const TYPE_COLORS: Record<string, string> = {
  meeting: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  personal: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  deadline: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  focus_time: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  break: 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400',
  task_block: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  work_block: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400',
}

const schema = z.object({
  title: z.string().min(1, 'Title is required').max(255),
  description: z.string().max(5000).optional(),
  event_type: z.string().min(1),
  event_start: z.string().min(1, 'Start time is required'),
  event_end: z.string().min(1, 'End time is required'),
  recurrence: z.string(),
})
type FormData = z.infer<typeof schema>

export default function CalendarPage() {
  const [page, setPage] = useState(1)
  const [showCreate, setShowCreate] = useState(false)
  const qc = useQueryClient()

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['calendar-events', page],
    queryFn: () =>
      apiClient
        .get<PaginatedResponse<CalendarEventResponse>>('/calendar/events', {
          params: { page, page_size: 20, sort_order: 'asc' },
        })
        .then((r) => r.data),
  })

  const createEvent = useMutation({
    mutationFn: (payload: FormData) =>
      apiClient
        .post<APIResponse<CalendarEventResponse[]>>('/calendar/events', {
          ...payload,
          event_start: new Date(payload.event_start).toISOString(),
          event_end: new Date(payload.event_end).toISOString(),
        })
        .then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calendar-events'] }),
  })

  const deleteEvent = useMutation({
    mutationFn: (id: string) => apiClient.delete(`/calendar/events/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calendar-events'] }),
  })

  const { register, handleSubmit, reset, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { event_type: 'meeting', recurrence: 'none' },
  })

  const onSubmit = async (form: FormData) => {
    try {
      await createEvent.mutateAsync(form)
      toast.success('Event created!')
      reset()
      setShowCreate(false)
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (isLoading) return <PageLoader />
  if (error) return <ErrorState error={error} onRetry={refetch} />

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Calendar</h1>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" /> New Event
        </Button>
      </div>

      {data?.items.length === 0 ? (
        <EmptyState
          icon={CalendarDays}
          title="No events"
          description="Schedule meetings, deadlines, and focus blocks."
          action={<Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> New Event</Button>}
        />
      ) : (
        <div className="space-y-3">
          {data?.items.map((ev) => (
            <div key={ev.id} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <p className="font-medium text-gray-900 dark:text-gray-100">{ev.title}</p>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${TYPE_COLORS[ev.event_type] ?? 'bg-gray-100 text-gray-600'}`}>
                      {ev.event_type.replace('_', ' ')}
                    </span>
                    {ev.recurrence !== 'none' && (
                      <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400">
                        {ev.recurrence}
                      </span>
                    )}
                  </div>
                  {ev.description && (
                    <p className="text-sm text-gray-500 dark:text-gray-400 mb-1">{ev.description}</p>
                  )}
                  <p className="text-xs text-gray-400 dark:text-gray-500">
                    {formatDateTime(ev.event_start)} → {formatDateTime(ev.event_end)}
                  </p>
                </div>
                <button
                  onClick={() => deleteEvent.mutate(ev.id)}
                  className="p-1.5 text-gray-400 hover:text-red-500 transition-colors flex-shrink-0"
                  aria-label="Delete event"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
          <Pagination page={page} totalPages={data?.total_pages ?? 1} onPageChange={setPage} />
        </div>
      )}

      <Modal isOpen={showCreate} onClose={() => { setShowCreate(false); reset() }} title="New Calendar Event">
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <Input label="Title" placeholder="Event title" error={errors.title?.message} {...register('title')} />
          <Textarea label="Description" placeholder="Optional" rows={2} {...register('description')} />
          <Select label="Event Type" options={EVENT_TYPES} {...register('event_type')} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Start" type="datetime-local" error={errors.event_start?.message} {...register('event_start')} />
            <Input label="End" type="datetime-local" error={errors.event_end?.message} {...register('event_end')} />
          </div>
          <Select label="Recurrence" options={RECURRENCE_OPTIONS} {...register('recurrence')} />
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setShowCreate(false); reset() }}>Cancel</Button>
            <Button type="submit" isLoading={createEvent.isPending}>Create</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
