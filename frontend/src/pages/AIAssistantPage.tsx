import { useState, useRef, useEffect, useCallback } from 'react'
import { Send, RefreshCw, Bot, User, Copy, Check, Zap } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import toast from 'react-hot-toast'
import { aiApi } from '@/api'
import { LoadingSpinner } from '@/components/common/LoadingSpinner'
import { getErrorMessage } from '@/utils'
import type { ChatMessage, AIRunResponse } from '@/types'
import { useAuth } from '@/context/AuthContext'

function generateId() {
  return Math.random().toString(36).slice(2)
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const handleCopy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <button
      onClick={handleCopy}
      className="p-1 rounded text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 transition-colors"
      aria-label="Copy message"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  )
}

function MessageBubble({ msg, onRetry }: { msg: ChatMessage; onRetry?: (msg: ChatMessage) => void }) {
  const isUser = msg.role === 'user'

  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      <div className={`flex-shrink-0 h-8 w-8 rounded-full flex items-center justify-center ${isUser ? 'bg-blue-600' : 'bg-purple-600'}`}>
        {isUser ? <User className="h-4 w-4 text-white" /> : <Bot className="h-4 w-4 text-white" />}
      </div>
      <div className={`max-w-[80%] ${isUser ? 'items-end' : 'items-start'} flex flex-col gap-1`}>
        <div
          className={`rounded-2xl px-4 py-3 text-sm ${
            isUser
              ? 'bg-blue-600 text-white rounded-tr-sm'
              : msg.error
              ? 'bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-400 rounded-tl-sm'
              : 'bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-gray-900 dark:text-gray-100 rounded-tl-sm'
          }`}
        >
          {msg.isLoading ? (
            <div className="flex items-center gap-2">
              <LoadingSpinner size="sm" />
              <span className="text-gray-500 dark:text-gray-400">Thinking…</span>
            </div>
          ) : isUser ? (
            <p className="whitespace-pre-wrap">{msg.content}</p>
          ) : (
            <div className="prose prose-sm dark:prose-invert max-w-none">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
            </div>
          )}
        </div>

        {/* Actions */}
        {!msg.isLoading && (
          <div className={`flex items-center gap-1 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
            <CopyButton text={msg.content} />
            {msg.error && onRetry && (
              <button
                onClick={() => onRetry(msg)}
                className="flex items-center gap-1 text-xs text-red-500 hover:text-red-700 transition-colors"
              >
                <RefreshCw className="h-3 w-3" /> Retry
              </button>
            )}
            {msg.aiResponse && (
              <span className="text-xs text-gray-400 dark:text-gray-500">
                {msg.aiResponse.execution_time}s · {msg.aiResponse.selected_agents.run} agents
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

const SUGGESTIONS = [
  'Analyze my current projects and suggest priorities',
  'What tasks are at risk of missing their deadlines?',
  'Help me break down a complex goal into tasks',
  'Summarize my productivity this week',
]

export default function AIAssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [conversationId] = useState(() => generateId())
  const [liveLogs, setLiveLogs] = useState<any[]>([])
  const { user } = useAuth()
  const bottomRef = useRef<HTMLDivElement>(null)
  const logsBottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (!user) return
    const wsUrl = `ws://localhost:8001/api/v1/ws/${user.id}`
    const ws = new WebSocket(wsUrl)
    
    ws.onopen = () => {
      console.log('Live analytics connected')
    }
    
    ws.onmessage = (event) => {
      try {
        const logData = JSON.parse(event.data)
        setLiveLogs(prev => [...prev, logData])
      } catch (err) {
        console.error('Failed to parse WS log', err)
      }
    }

    return () => {
      ws.close()
    }
  }, [user])

  useEffect(() => {
    logsBottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [liveLogs])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const sendMessage = useCallback(async (text: string) => {
    if (!text.trim() || isLoading) return

    const userMsg: ChatMessage = {
      id: generateId(),
      role: 'user',
      content: text.trim(),
      timestamp: new Date().toISOString(),
    }
    const loadingMsg: ChatMessage = {
      id: generateId(),
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
      isLoading: true,
    }

    setMessages((prev) => [...prev, userMsg, loadingMsg])
    setInput('')
    setIsLoading(true)

    try {
      // Clear logs for new run
      setLiveLogs([])
      const response = await aiApi.run({
        request: text.trim(),
        conversation_id: conversationId,
      })

      // Build a readable response from agent outputs
      const content = buildResponseContent(response)

      setMessages((prev) =>
        prev.map((m) =>
          m.id === loadingMsg.id
            ? { ...m, isLoading: false, content, aiResponse: response }
            : m
        )
      )
    } catch (err) {
      const errorContent = getErrorMessage(err)
      setMessages((prev) =>
        prev.map((m) =>
          m.id === loadingMsg.id
            ? { ...m, isLoading: false, content: errorContent, error: true }
            : m
        )
      )
    } finally {
      setIsLoading(false)
      inputRef.current?.focus()
    }
  }, [isLoading, conversationId])

  const handleRetry = useCallback((failedMsg: ChatMessage) => {
    // Find the user message before this one
    setMessages((prev) => {
      const idx = prev.findIndex((m) => m.id === failedMsg.id)
      if (idx <= 0) return prev
      const userMsg = prev[idx - 1]
      if (userMsg.role !== 'user') return prev
      // Remove the failed assistant message
      return prev.filter((m) => m.id !== failedMsg.id)
    })
    // Re-send after state update
    setTimeout(() => {
      const userMsg = messages.find((_, i) => {
        const idx = messages.findIndex((m) => m.id === failedMsg.id)
        return i === idx - 1
      })
      if (userMsg) sendMessage(userMsg.content)
    }, 50)
  }, [messages, sendMessage])

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] max-w-7xl mx-auto gap-6">
      
      {/* Left Chat Pane */}
      <div className="flex flex-col flex-1 max-w-3xl">
        <div className="flex items-center gap-3 mb-4">
          <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-blue-600 to-purple-600 flex items-center justify-center">
            <Zap className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">AI Assistant</h1>
            <p className="text-xs text-gray-500 dark:text-gray-400">Powered by FlowSync AI Orchestrator</p>
          </div>
        </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto space-y-4 pb-4">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-6">
            <div className="text-center">
              <Bot className="h-16 w-16 text-gray-200 dark:text-gray-700 mx-auto mb-3" />
              <p className="text-gray-500 dark:text-gray-400 text-sm">
                Ask me anything about your projects, goals, and tasks.
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full max-w-lg">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => sendMessage(s)}
                  className="text-left px-4 py-3 text-sm rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:border-blue-300 dark:hover:border-blue-700 hover:bg-blue-50 dark:hover:bg-blue-900/20 transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <MessageBubble key={msg.id} msg={msg} onRetry={handleRetry} />
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t border-gray-200 dark:border-gray-800 pt-4">
        <div className="flex gap-3 items-end bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 p-3 focus-within:border-blue-500 transition-colors">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask the AI assistant… (Enter to send, Shift+Enter for newline)"
            rows={1}
            className="flex-1 resize-none bg-transparent text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 focus:outline-none max-h-32"
            style={{ minHeight: '24px' }}
            disabled={isLoading}
            aria-label="Message input"
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={!input.trim() || isLoading}
            className="flex-shrink-0 h-8 w-8 rounded-xl bg-blue-600 text-white flex items-center justify-center hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            aria-label="Send message"
          >
            {isLoading ? <LoadingSpinner size="sm" /> : <Send className="h-4 w-4" />}
          </button>
        </div>
        <p className="text-xs text-gray-400 dark:text-gray-500 mt-2 text-center">
          AI responses are generated by the FlowSync orchestrator and may take a few seconds.
        </p>
        </div>
      </div>

      {/* Right Live Analytics Pane */}
      <div className="hidden lg:flex flex-col w-96 bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 rounded-2xl overflow-hidden shadow-sm">
        <div className="bg-gray-50 dark:bg-gray-800/50 border-b border-gray-200 dark:border-gray-800 p-4">
          <h2 className="font-bold text-gray-900 dark:text-gray-100 text-sm flex items-center gap-2">
            <Zap className="h-4 w-4 text-blue-500" />
            Live Agent Stream
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">Real-time orchestration analytics</p>
        </div>
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {liveLogs.length === 0 ? (
            <p className="text-xs text-gray-400 text-center py-10">Waiting for agent execution...</p>
          ) : (
            liveLogs.map((log, idx) => (
              <div key={idx} className="text-xs bg-gray-50 dark:bg-gray-800 p-3 rounded-xl border border-gray-100 dark:border-gray-700">
                <div className="flex justify-between items-center mb-2">
                  <span className="font-semibold text-blue-600 dark:text-blue-400 uppercase tracking-wider">{log.agent_name || log.type}</span>
                  {log.status && (
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${log.status === 'success' ? 'bg-green-100 text-green-700' : log.status === 'failed' ? 'bg-red-100 text-red-700' : 'bg-gray-200 text-gray-700'}`}>
                      {log.status}
                    </span>
                  )}
                </div>
                {log.reasoning && (
                  <p className="text-gray-600 dark:text-gray-300 mt-1 mb-2 border-l-2 border-blue-400 pl-2">
                    {log.reasoning}
                  </p>
                )}
                {log.data && Object.keys(log.data).length > 0 && (
                  <pre className="bg-gray-100 dark:bg-gray-900 p-2 rounded text-[10px] text-gray-500 dark:text-gray-400 overflow-x-auto">
                    {JSON.stringify(log.data, null, 2)}
                  </pre>
                )}
              </div>
            ))
          )}
          <div ref={logsBottomRef} />
        </div>
      </div>
    </div>
  )
}

function buildResponseContent(response: AIRunResponse): string {
  if (!response.success && response.errors.length > 0) {
    return `❌ **Orchestration failed**\n\n${response.errors.join('\n')}`
  }

  const parts: string[] = []

  // Collect meaningful outputs from agents
  for (const [agentName, output] of Object.entries(response.outputs)) {
    if (output && typeof output === 'object') {
      const obj = output as Record<string, unknown>
      
      const message = obj.message
      const body = obj.body
      const updateText = obj.update_text
      const analysis = obj.analysis
      const recommendations = obj.recommendations
      const reasoning = obj.reasoning
      const objective = obj.objective
      const scope = obj.scope
      const tasks = obj.tasks
      const blocks = obj.blocks
      const criticalPath = obj.critical_path_tasks

      const title = formatAgentName(agentName)
      parts.push(`### 🤖 ${title}`)

      const displayMessage = message || body || updateText || reasoning
      if (displayMessage && typeof displayMessage === 'string') {
        parts.push(displayMessage)
      }

      if (objective && typeof objective === 'string') {
        parts.push(`**Objective**: ${objective}`)
      }
      if (scope && typeof scope === 'string') {
        parts.push(`**Scope**: ${scope}`)
      }

      if (analysis && typeof analysis === 'string') {
        parts.push(analysis)
      }

      if (tasks && Array.isArray(tasks)) {
        const taskLines = tasks.map((t: any) => {
          if (typeof t === 'object' && t !== null) {
            return `- **${t.title || 'Task'}**: ${t.description || ''} *(${t.estimated_hours || 0} hrs, Priority: ${t.priority || 'medium'})*`
          }
          return `- ${t}`
        }).join('\n')
        parts.push(`**Tasks Decomposed:**\n${taskLines}`)
      }

      if (blocks && Array.isArray(blocks)) {
        const blockLines = blocks.map((b: any) => {
          if (typeof b === 'object' && b !== null) {
            return `- **${b.task_title || 'Task'}**: ${b.date} (${b.scheduled_start} - ${b.scheduled_end}) [Type: ${b.session_type || 'focus'}]`
          }
          return `- ${b}`
        }).join('\n')
        parts.push(`**Schedule Blocks:**\n${blockLines}`)
      }

      if (criticalPath && Array.isArray(criticalPath)) {
        parts.push(`**Critical Path Tasks:** ${criticalPath.join(', ')}`)
      }

      if (recommendations && Array.isArray(recommendations)) {
        parts.push(`**Recommendations:**\n${recommendations.map((r: unknown) => `- ${r}`).join('\n')}`)
      }
    }
  }

  if (parts.length === 0) {
    const status = response.execution_status
    return `✅ Orchestration completed (${status})\n\n**Intent:** ${response.intent}\n\n**Agents run:** ${response.selected_agents.run} | **Succeeded:** ${response.selected_agents.succeeded} | **Failed:** ${response.selected_agents.failed}`
  }

  if (response.warnings.length > 0) {
    parts.push(`\n⚠️ **Warnings:** ${response.warnings.join(', ')}`)
  }

  return parts.join('\n\n')
}

function formatAgentName(name: string): string {
  return name.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
