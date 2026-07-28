import { apiClient } from './client'
import type {
  APIResponse,
  PaginatedResponse,
  ProjectResponse,
  ProjectCreate,
  ProjectUpdate,
  GoalResponse,
  GoalCreate,
  GoalUpdate,
  TaskResponse,
  TaskCreate,
  TaskUpdate,
  NotificationResponse,
  NotificationSummary,
  ProgressLogCreate,
  ProgressLogResponse,
  TaskProgressSummary,
  WorkSessionStart,
  WorkSessionEnd,
  WorkSessionResponse,
  AIRunRequest,
  AIRunResponse,
  AgentListResponse,
  AIHealthResponse,
  DependencyResponse,
  DependencyGraphResponse,
  MessageResponse,
} from '@/types'

// ── Projects ──────────────────────────────────────────────────────────────────
export const projectsApi = {
  list: async (params?: {
    page?: number
    page_size?: number
    status?: string
    search?: string
    sort_by?: string
    sort_order?: string
  }): Promise<PaginatedResponse<ProjectResponse>> => {
    const { data } = await apiClient.get<PaginatedResponse<ProjectResponse>>('/projects', { params })
    return data
  },

  get: async (id: string): Promise<ProjectResponse> => {
    const { data } = await apiClient.get<APIResponse<ProjectResponse>>(`/projects/${id}`)
    return data.data!
  },

  create: async (payload: ProjectCreate): Promise<ProjectResponse> => {
    const { data } = await apiClient.post<APIResponse<ProjectResponse>>('/projects', payload)
    return data.data!
  },

  update: async (id: string, payload: ProjectUpdate): Promise<ProjectResponse> => {
    const { data } = await apiClient.patch<APIResponse<ProjectResponse>>(`/projects/${id}`, payload)
    return data.data!
  },

  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/projects/${id}`)
  },
}

// ── Goals ─────────────────────────────────────────────────────────────────────
export const goalsApi = {
  list: async (
    projectId: string,
    params?: {
      page?: number
      page_size?: number
      status?: string
      priority?: string
      search?: string
      sort_by?: string
      sort_order?: string
    }
  ): Promise<PaginatedResponse<GoalResponse>> => {
    const { data } = await apiClient.get<PaginatedResponse<GoalResponse>>('/goals', {
      params: { project_id: projectId, ...params },
    })
    return data
  },

  get: async (goalId: string, projectId: string): Promise<GoalResponse> => {
    const { data } = await apiClient.get<APIResponse<GoalResponse>>(`/goals/${goalId}`, {
      params: { project_id: projectId },
    })
    return data.data!
  },

  create: async (payload: GoalCreate): Promise<GoalResponse> => {
    const { data } = await apiClient.post<APIResponse<GoalResponse>>('/goals', payload)
    return data.data!
  },

  update: async (goalId: string, projectId: string, payload: GoalUpdate): Promise<GoalResponse> => {
    const { data } = await apiClient.patch<APIResponse<GoalResponse>>(`/goals/${goalId}`, payload, {
      params: { project_id: projectId },
    })
    return data.data!
  },

  delete: async (goalId: string, projectId: string): Promise<void> => {
    await apiClient.delete(`/goals/${goalId}`, { params: { project_id: projectId } })
  },
}

// ── Tasks ─────────────────────────────────────────────────────────────────────
export const tasksApi = {
  list: async (
    goalId: string,
    params?: {
      page?: number
      page_size?: number
      status?: string
      priority?: string
      search?: string
      sort_by?: string
      sort_order?: string
    }
  ): Promise<PaginatedResponse<TaskResponse>> => {
    const { data } = await apiClient.get<PaginatedResponse<TaskResponse>>('/tasks', {
      params: { goal_id: goalId, ...params },
    })
    return data
  },

  get: async (taskId: string, goalId: string): Promise<TaskResponse> => {
    const { data } = await apiClient.get<APIResponse<TaskResponse>>(`/tasks/${taskId}`, {
      params: { goal_id: goalId },
    })
    return data.data!
  },

  create: async (payload: TaskCreate): Promise<TaskResponse> => {
    const { data } = await apiClient.post<APIResponse<TaskResponse>>('/tasks', payload)
    return data.data!
  },

  update: async (taskId: string, goalId: string, payload: TaskUpdate): Promise<TaskResponse> => {
    const { data } = await apiClient.patch<APIResponse<TaskResponse>>(`/tasks/${taskId}`, payload, {
      params: { goal_id: goalId },
    })
    return data.data!
  },

  delete: async (taskId: string, goalId: string): Promise<void> => {
    await apiClient.delete(`/tasks/${taskId}`, { params: { goal_id: goalId } })
  },
}

// ── Notifications ─────────────────────────────────────────────────────────────
export const notificationsApi = {
  list: async (params?: {
    page?: number
    page_size?: number
    is_read?: boolean
    notification_type?: string
    sort_order?: string
  }): Promise<PaginatedResponse<NotificationResponse>> => {
    const { data } = await apiClient.get<PaginatedResponse<NotificationResponse>>('/notifications', { params })
    return data
  },

  getSummary: async (): Promise<NotificationSummary> => {
    const { data } = await apiClient.get<APIResponse<NotificationSummary>>('/notifications/summary')
    return data.data!
  },

  markRead: async (id: string): Promise<NotificationResponse> => {
    const { data } = await apiClient.patch<APIResponse<NotificationResponse>>(`/notifications/${id}/read`)
    return data.data!
  },

  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/notifications/${id}`)
  },
}

// ── Progress ──────────────────────────────────────────────────────────────────
export const progressApi = {
  log: async (payload: ProgressLogCreate): Promise<ProgressLogResponse> => {
    const { data } = await apiClient.post<APIResponse<ProgressLogResponse>>('/progress', payload)
    return data.data!
  },

  getTaskProgress: async (taskId: string): Promise<TaskProgressSummary> => {
    const { data } = await apiClient.get<APIResponse<TaskProgressSummary>>(`/progress/task/${taskId}`)
    return data.data!
  },
}

// ── Work Sessions ─────────────────────────────────────────────────────────────
export const workSessionApi = {
  start: async (payload: WorkSessionStart): Promise<WorkSessionResponse> => {
    const { data } = await apiClient.post<APIResponse<WorkSessionResponse>>('/work-session/start', payload)
    return data.data!
  },

  end: async (payload: WorkSessionEnd): Promise<WorkSessionResponse> => {
    const { data } = await apiClient.post<APIResponse<WorkSessionResponse>>('/work-session/end', payload)
    return data.data!
  },

  getHistory: async (params?: {
    page?: number
    page_size?: number
    task_id?: string
    from_date?: string
    to_date?: string
    sort_order?: string
  }): Promise<PaginatedResponse<WorkSessionResponse>> => {
    const { data } = await apiClient.get<PaginatedResponse<WorkSessionResponse>>('/work-session/history', { params })
    return data
  },
}

// ── AI ────────────────────────────────────────────────────────────────────────
export const aiApi = {
  run: async (payload: AIRunRequest): Promise<AIRunResponse> => {
    const { data } = await apiClient.post<AIRunResponse>('/ai/run', payload)
    return data
  },

  listAgents: async (): Promise<AgentListResponse> => {
    const { data } = await apiClient.get<AgentListResponse>('/ai/agents')
    return data
  },

  health: async (): Promise<AIHealthResponse> => {
    const { data } = await apiClient.get<AIHealthResponse>('/ai/health')
    return data
  },
}

// ── Dependencies ──────────────────────────────────────────────────────────────
export const dependenciesApi = {
  create: async (payload: { task_id: string; depends_on_task_id: string }): Promise<DependencyResponse> => {
    const { data } = await apiClient.post<APIResponse<DependencyResponse>>('/dependencies', payload)
    return data.data!
  },

  getTaskGraph: async (taskId: string): Promise<DependencyGraphResponse> => {
    const { data } = await apiClient.get<APIResponse<DependencyGraphResponse>>(`/dependencies/task/${taskId}`)
    return data.data!
  },

  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/dependencies/${id}`)
  },
}
