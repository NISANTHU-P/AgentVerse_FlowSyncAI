import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { tasksApi } from '@/api'
import type { TaskCreate, TaskUpdate } from '@/types'

export const taskKeys = {
  all: ['tasks'] as const,
  list: (goalId: string, params?: object) => [...taskKeys.all, 'list', goalId, params] as const,
  detail: (id: string) => [...taskKeys.all, 'detail', id] as const,
}

export function useTasks(
  goalId: string,
  params?: {
    page?: number
    page_size?: number
    status?: string
    priority?: string
    search?: string
  }
) {
  return useQuery({
    queryKey: taskKeys.list(goalId, params),
    queryFn: () => tasksApi.list(goalId, params),
    enabled: !!goalId,
  })
}

export function useTask(taskId: string, goalId: string) {
  return useQuery({
    queryKey: taskKeys.detail(taskId),
    queryFn: () => tasksApi.get(taskId, goalId),
    enabled: !!taskId && !!goalId,
  })
}

export function useCreateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: TaskCreate) => tasksApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: taskKeys.all }),
  })
}

export function useUpdateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ taskId, goalId, payload }: { taskId: string; goalId: string; payload: TaskUpdate }) =>
      tasksApi.update(taskId, goalId, payload),
    onSuccess: (_, { taskId }) => {
      qc.invalidateQueries({ queryKey: taskKeys.all })
      qc.invalidateQueries({ queryKey: taskKeys.detail(taskId) })
    },
  })
}

export function useDeleteTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ taskId, goalId }: { taskId: string; goalId: string }) =>
      tasksApi.delete(taskId, goalId),
    onSuccess: () => qc.invalidateQueries({ queryKey: taskKeys.all }),
  })
}
