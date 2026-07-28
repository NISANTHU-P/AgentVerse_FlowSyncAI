import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { goalsApi } from '@/api'
import type { GoalCreate, GoalUpdate } from '@/types'

export const goalKeys = {
  all: ['goals'] as const,
  list: (projectId: string, params?: object) => [...goalKeys.all, 'list', projectId, params] as const,
  detail: (id: string) => [...goalKeys.all, 'detail', id] as const,
}

export function useGoals(
  projectId: string,
  params?: {
    page?: number
    page_size?: number
    status?: string
    priority?: string
    search?: string
  }
) {
  return useQuery({
    queryKey: goalKeys.list(projectId, params),
    queryFn: () => goalsApi.list(projectId, params),
    enabled: !!projectId,
  })
}

export function useGoal(goalId: string, projectId: string) {
  return useQuery({
    queryKey: goalKeys.detail(goalId),
    queryFn: () => goalsApi.get(goalId, projectId),
    enabled: !!goalId && !!projectId,
  })
}

export function useCreateGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: GoalCreate) => goalsApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: goalKeys.all }),
  })
}

export function useUpdateGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ goalId, projectId, payload }: { goalId: string; projectId: string; payload: GoalUpdate }) =>
      goalsApi.update(goalId, projectId, payload),
    onSuccess: (_, { goalId }) => {
      qc.invalidateQueries({ queryKey: goalKeys.all })
      qc.invalidateQueries({ queryKey: goalKeys.detail(goalId) })
    },
  })
}

export function useDeleteGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ goalId, projectId }: { goalId: string; projectId: string }) =>
      goalsApi.delete(goalId, projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: goalKeys.all }),
  })
}
