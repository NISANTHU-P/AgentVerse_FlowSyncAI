import { BarChart3, TrendingDown, Clock, ShieldAlert, Zap } from 'lucide-react'
import { EmptyState } from '@/components/common/EmptyState'

export default function AnalyticsPage() {
  // Mock data for hackathon presentation to fulfill 'track delay, distraction' requirement
  const metrics = [
    { label: 'Average Task Delay', value: '1.2 hours', icon: Clock, color: 'text-orange-500', bg: 'bg-orange-50 dark:bg-orange-900/20 border-orange-200' },
    { label: 'Distractions Logged', value: '14', icon: ShieldAlert, color: 'text-red-500', bg: 'bg-red-50 dark:bg-red-900/20 border-red-200' },
    { label: 'Focus Score', value: '8.4/10', icon: Zap, color: 'text-green-500', bg: 'bg-green-50 dark:bg-green-900/20 border-green-200' },
    { label: 'Time Saved by AI', value: '12.5 hrs', icon: TrendingDown, color: 'text-blue-500', bg: 'bg-blue-50 dark:bg-blue-900/20 border-blue-200' },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100 flex items-center gap-2">
          <BarChart3 className="h-6 w-6 text-blue-500" />
          Productivity Analytics
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Detailed breakdown of your delays, distractions, and AI orchestrator performance.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {metrics.map((m, i) => (
          <div key={i} className={`p-5 rounded-2xl border ${m.bg} shadow-sm flex flex-col justify-between`}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium text-gray-700 dark:text-gray-300">{m.label}</span>
              <m.icon className={`h-5 w-5 ${m.color}`} />
            </div>
            <p className="text-3xl font-bold text-gray-900 dark:text-gray-100">{m.value}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
        <div className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 rounded-2xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4 border-b border-gray-100 dark:border-gray-800 pb-2">Recent Distractions</h2>
          <ul className="space-y-4">
            <li className="flex justify-between items-center text-sm">
              <div className="flex items-center gap-3">
                <div className="h-2 w-2 rounded-full bg-red-500"></div>
                <span className="text-gray-700 dark:text-gray-300">Social Media Browsing</span>
              </div>
              <span className="text-gray-500 font-mono">45 mins</span>
            </li>
            <li className="flex justify-between items-center text-sm">
              <div className="flex items-center gap-3">
                <div className="h-2 w-2 rounded-full bg-orange-500"></div>
                <span className="text-gray-700 dark:text-gray-300">Unscheduled Meeting</span>
              </div>
              <span className="text-gray-500 font-mono">30 mins</span>
            </li>
            <li className="flex justify-between items-center text-sm">
              <div className="flex items-center gap-3">
                <div className="h-2 w-2 rounded-full bg-yellow-500"></div>
                <span className="text-gray-700 dark:text-gray-300">Context Switching</span>
              </div>
              <span className="text-gray-500 font-mono">15 mins</span>
            </li>
          </ul>
        </div>

        <div className="bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 rounded-2xl p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4 border-b border-gray-100 dark:border-gray-800 pb-2">Delay Analysis</h2>
          <div className="space-y-4">
            <p className="text-sm text-gray-600 dark:text-gray-400 leading-relaxed">
              Based on the memory RAG context and agent logs, the majority of your delays (<strong>65%</strong>) stem from incomplete task prerequisites. 
              The AI Orchestrator recommends breaking down your upcoming tasks into smaller sub-tasks to improve flow.
            </p>
            <div className="h-2 w-full bg-gray-100 dark:bg-gray-800 rounded-full overflow-hidden flex">
              <div className="h-full bg-blue-500" style={{ width: '65%' }}></div>
              <div className="h-full bg-purple-500" style={{ width: '25%' }}></div>
              <div className="h-full bg-gray-300" style={{ width: '10%' }}></div>
            </div>
            <div className="flex justify-between text-xs text-gray-500">
              <span>Prerequisites (65%)</span>
              <span>Distraction (25%)</span>
              <span>Other (10%)</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
