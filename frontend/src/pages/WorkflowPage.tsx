import { useQuery } from '@tanstack/react-query'
import { GitBranch, CheckCircle, XCircle, Clock, AlertCircle, Bot } from 'lucide-react'
import { aiApi } from '@/api'
import { PageLoader } from '@/components/common/LoadingSpinner'
import { ErrorState } from '@/components/common/ErrorState'
import { cn } from '@/utils'
import type { AgentInfo } from '@/types'

const TIER_COLORS: Record<string, string> = {
  planning: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  execution: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  intelligence: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  communication: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  unknown: 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400',
}

function AgentCard({ agent }: { agent: AgentInfo }) {
  return (
    <div className={cn(
      'bg-white dark:bg-gray-900 rounded-xl border p-4 transition-colors',
      agent.registered
        ? 'border-gray-200 dark:border-gray-800'
        : 'border-dashed border-gray-300 dark:border-gray-700 opacity-60'
    )}>
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="flex items-center gap-2">
          {agent.registered
            ? <CheckCircle className="h-4 w-4 text-green-500 flex-shrink-0" />
            : <XCircle className="h-4 w-4 text-gray-400 flex-shrink-0" />}
          <span className="text-sm font-medium text-gray-900 dark:text-gray-100 break-all">
            {agent.agent_type.replace(/_/g, ' ')}
          </span>
        </div>
        <span className={cn('text-xs px-2 py-0.5 rounded-full font-medium flex-shrink-0', TIER_COLORS[agent.tier] ?? TIER_COLORS.unknown)}>
          {agent.tier}
        </span>
      </div>
      <p className="text-xs text-gray-400 dark:text-gray-500 font-mono truncate">{agent.class_name}</p>
    </div>
  )
}

export default function WorkflowPage() {
  const { data: agentList, isLoading: loadingAgents, error: agentsError, refetch } = useQuery({
    queryKey: ['ai-agents'],
    queryFn: () => aiApi.listAgents(),
  })

  const { data: health } = useQuery({
    queryKey: ['ai-health'],
    queryFn: () => aiApi.health(),
  })

  if (loadingAgents) return <PageLoader />
  if (agentsError) return <ErrorState error={agentsError} onRetry={refetch} />

  const tiers = ['planning', 'execution', 'intelligence', 'communication']
  const byTier = tiers.reduce<Record<string, AgentInfo[]>>((acc, t) => {
    acc[t] = agentList?.agents.filter((a) => a.tier === t) ?? []
    return acc
  }, {})
  const otherAgents = agentList?.agents.filter((a) => !tiers.includes(a.tier)) ?? []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Workflow & Agent Registry</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          AI orchestration pipeline — registered agents and their tiers.
        </p>
      </div>

      {/* Health summary */}
      {health && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {[
            { label: 'Registry', value: health.registry_status, icon: GitBranch, color: 'text-blue-600' },
            { label: 'Registered', value: `${health.registered_agents}/${health.total_agent_types}`, icon: Bot, color: 'text-purple-600' },
            { label: 'Tools', value: health.registered_tools, icon: CheckCircle, color: 'text-green-600' },
            { label: 'Orchestrator', value: health.orchestrator_available ? 'Online' : 'Offline', icon: AlertCircle, color: health.orchestrator_available ? 'text-green-600' : 'text-red-500' },
          ].map(({ label, value, icon: Icon, color }) => (
            <div key={label} className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-4">
              <div className="flex items-center gap-2 mb-1">
                <Icon className={cn('h-4 w-4', color)} />
                <span className="text-xs text-gray-500 dark:text-gray-400">{label}</span>
              </div>
              <p className="font-bold text-gray-900 dark:text-gray-100 capitalize">{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Pipeline visualization */}
      <div className="bg-white dark:bg-gray-900 rounded-xl border border-gray-200 dark:border-gray-800 p-5">
        <h2 className="font-semibold text-gray-900 dark:text-gray-100 mb-4">Orchestration Pipeline</h2>
        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-2 overflow-x-auto pb-2">
          {tiers.map((tier, i) => (
            <div key={tier} className="flex items-center gap-2 flex-shrink-0">
              <div className={cn('px-4 py-2 rounded-lg text-sm font-medium capitalize', TIER_COLORS[tier] ?? TIER_COLORS.unknown)}>
                {tier}
                <span className="ml-2 text-xs opacity-70">
                  ({byTier[tier]?.filter((a) => a.registered).length}/{byTier[tier]?.length})
                </span>
              </div>
              {i < tiers.length - 1 && (
                <div className="hidden sm:flex items-center text-gray-300 dark:text-gray-600">
                  <div className="w-6 h-0.5 bg-current" />
                  <div className="w-0 h-0 border-t-4 border-b-4 border-l-4 border-transparent border-l-current" />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Agents by tier */}
      {tiers.map((tier) => (
        byTier[tier]?.length > 0 && (
          <div key={tier}>
            <h2 className="font-semibold text-gray-900 dark:text-gray-100 capitalize mb-3">
              {tier} Agents
              <span className="ml-2 text-sm font-normal text-gray-400">
                ({byTier[tier].filter((a) => a.registered).length} registered)
              </span>
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {byTier[tier].map((agent) => (
                <AgentCard key={agent.agent_type} agent={agent} />
              ))}
            </div>
          </div>
        )
      ))}

      {otherAgents.length > 0 && (
        <div>
          <h2 className="font-semibold text-gray-900 dark:text-gray-100 mb-3">Other Agents</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {otherAgents.map((agent) => <AgentCard key={agent.agent_type} agent={agent} />)}
          </div>
        </div>
      )}
    </div>
  )
}
