// API Response envelopes matching backend schemas exactly

export interface APIResponse<T> {
  success: boolean
  message: string
  data: T | null
}

export interface PaginatedResponse<T> {
  success: boolean
  message: string
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface MessageResponse {
  success: boolean
  message: string
}

// Auth
export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
}

export interface AuthResponse {
  success: boolean
  message: string
  data: TokenResponse
  user: UserResponse
}

// User
export interface UserResponse {
  id: string
  full_name: string
  email: string
  is_active: boolean
  is_verified: boolean
  timezone: string
  created_at: string
  updated_at: string
}

export interface UserUpdate {
  full_name?: string
  timezone?: string
}

export interface PasswordChange {
  current_password: string
  new_password: string
  confirm_password: string
}

// Project
export type ProjectStatus = 'active' | 'completed' | 'archived' | 'on_hold'

export interface ProjectResponse {
  id: string
  user_id: string
  title: string
  description: string | null
  status: ProjectStatus
  deadline: string | null
  created_at: string
  updated_at: string
}

export interface ProjectCreate {
  title: string
  description?: string
  deadline?: string
}

export interface ProjectUpdate {
  title?: string
  description?: string
  status?: ProjectStatus
  deadline?: string
}

// Goal
export type GoalStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled'
export type Priority = 'low' | 'medium' | 'high' | 'critical'

export interface GoalResponse {
  id: string
  project_id: string
  title: string
  description: string | null
  priority: Priority
  status: GoalStatus
  deadline: string | null
  created_at: string
  updated_at: string
}

export interface GoalCreate {
  project_id: string
  title: string
  description?: string
  priority?: Priority
  deadline?: string
}

export interface GoalUpdate {
  title?: string
  description?: string
  priority?: Priority
  status?: GoalStatus
  deadline?: string
}

// Task
export type TaskStatus = 'pending' | 'in_progress' | 'completed' | 'blocked' | 'cancelled'

export interface TaskResponse {
  id: string
  goal_id: string
  title: string
  description: string | null
  status: TaskStatus
  priority: Priority
  estimated_hours: number | null
  actual_hours: number | null
  start_time: string | null
  end_time: string | null
  created_at: string
  updated_at: string
}

export interface TaskCreate {
  goal_id: string
  title: string
  description?: string
  priority?: Priority
  estimated_hours?: number
  start_time?: string
  end_time?: string
}

export interface TaskUpdate {
  title?: string
  description?: string
  status?: TaskStatus
  priority?: Priority
  estimated_hours?: number
  actual_hours?: number
  start_time?: string
  end_time?: string
}

// Notification
export type NotificationType =
  | 'reminder'
  | 'deadline_warning'
  | 'risk_alert'
  | 'progress_update'
  | 'schedule_change'
  | 'agent_insight'
  | 'meeting'
  | 'system'

export interface NotificationResponse {
  id: string
  user_id: string
  title: string
  message: string
  notification_type: NotificationType
  is_read: boolean
  created_at: string
}

export interface NotificationSummary {
  total: number
  unread: number
}

// Progress
export interface ProgressLogResponse {
  id: string
  task_id: string
  completion_percentage: number
  notes: string | null
  logged_at: string
}

export interface ProgressLogCreate {
  task_id: string
  completion_percentage: number
  notes?: string
}

export interface TaskProgressSummary {
  task_id: string
  latest_percentage: number
  log_count: number
  first_logged_at: string | null
  last_logged_at: string | null
  logs: ProgressLogResponse[]
}

// Work Session
export interface WorkSessionResponse {
  id: string
  user_id: string
  task_id: string
  started_at: string
  ended_at: string | null
  duration_minutes: number | null
  interruptions: number
  focus_score: number | null
  notes: string | null
}

export interface WorkSessionStart {
  task_id: string
  notes?: string
}

export interface WorkSessionEnd {
  interruptions?: number
  focus_score?: number
  notes?: string
}

// AI
export interface AIRunRequest {
  request: string
  project_id?: string
  goal_id?: string
  task_id?: string
  conversation_id?: string
  metadata?: Record<string, unknown>
}

export interface AIRunResponse {
  orchestration_id: string
  workflow_id: string
  success: boolean
  intent: string
  execution_status: string
  selected_agents: {
    run: number
    succeeded: number
    failed: number
    skipped: number
  }
  outputs: Record<string, Record<string, unknown>>
  warnings: string[]
  errors: string[]
  execution_time: number
  started_at: string
  finished_at: string | null
}

export interface AgentInfo {
  agent_type: string
  class_name: string
  tier: string
  registered: boolean
}

export interface AgentListResponse {
  total_defined: number
  total_registered: number
  agents: AgentInfo[]
}

export interface AIHealthResponse {
  registry_status: string
  registered_agents: number
  total_agent_types: number
  registered_tools: number
  orchestrator_available: boolean
  workflow_engine_available: boolean
}

// Schedule
export interface ScheduleResponse {
  id: string
  user_id: string
  task_id: string
  project_id: string
  scheduled_start: string
  scheduled_end: string
  status: string
  created_at: string
  updated_at: string
}

// Calendar
export interface CalendarEventResponse {
  id: string
  user_id: string
  title: string
  description: string | null
  event_type: string
  event_start: string
  event_end: string
  recurrence: string
  created_at: string
  updated_at: string
}

// Dependency
export interface DependencyResponse {
  id: string
  task_id: string
  depends_on_task_id: string
  created_at: string
}

export interface DependencyGraphResponse {
  task_id: string
  dependencies: DependencyResponse[]
  dependents: DependencyResponse[]
}

// Chat message (frontend-only)
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  isLoading?: boolean
  error?: boolean
  aiResponse?: AIRunResponse
}
