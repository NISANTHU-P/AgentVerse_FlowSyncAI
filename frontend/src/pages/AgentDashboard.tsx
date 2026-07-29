import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import { 
  Send, LogOut, Bot, Server, ShieldAlert, Calendar, 
  Clock, Activity, ListChecks, MessageSquare, UploadCloud, 
  LayoutDashboard, Zap, TrendingDown, RefreshCw, BarChart3,
  Sun, Moon, FolderKanban, CheckCircle, AlertTriangle, Trash2,
  ChevronRight, Sparkles, ArrowLeft, ArrowUpRight
} from 'lucide-react';

interface AgentEvent {
  type: 'agent_event' | 'final_schedule';
  agent?: string;
  status?: string;
  data?: any;
  schedule?: any[];
}

export default function AgentDashboard() {
  const [activeTab, setActiveTab] = useState<'outputs' | 'assistant' | 'uploads' | 'analytics' | 'dashboard'>('dashboard');
  const [isDarkMode, setIsDarkMode] = useState(() => {
    return localStorage.getItem('theme') !== 'light';
  });
  
  const [activeDelay, setActiveDelay] = useState<{projectId: number, taskIndex: number, taskName: string} | null>(null);
  const [delayReason, setDelayReason] = useState("");
  const [isResolvingDelay, setIsResolvingDelay] = useState(false);
  
  // Network / Outputs state
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [finalSchedule, setFinalSchedule] = useState<any[] | null>(null);
  const [input, setInput] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const ws = useRef<WebSocket | null>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);

  // Assistant State
  const [assistantMessages, setAssistantMessages] = useState<{role: string, content: string, isLoading?: boolean}[]>([]);
  const [assistantInput, setAssistantInput] = useState('');
  const [isAssisting, setIsAssisting] = useState(false);
  const assistantEndRef = useRef<HTMLDivElement>(null);

  // Upload State
  const [projectName, setProjectName] = useState('');
  const [projectDesc, setProjectDesc] = useState('');
  const [projectContent, setProjectContent] = useState('');
  const [uploadStatus, setUploadStatus] = useState('');

  // Analytics State
  const [analyticsData, setAnalyticsData] = useState<any>(null);
  const [isLoadingAnalytics, setIsLoadingAnalytics] = useState(false);

  // Dashboard & Projects State
  const [dashboardStats, setDashboardStats] = useState<any>(null);
  const [projects, setProjects] = useState<any[]>([]);
  const [selectedProject, setSelectedProject] = useState<any>(null);

  const navigate = useNavigate();

  useEffect(() => {
    const token = localStorage.getItem('token');
    if (!token) navigate('/auth');
  }, [navigate]);

  useEffect(() => {
    localStorage.setItem('theme', isDarkMode ? 'dark' : 'light');
    if (isDarkMode) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [isDarkMode]);

  useEffect(() => {
    if (activeTab === 'analytics' && !analyticsData) {
      fetchAnalytics();
    }
  }, [activeTab]);

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      const token = localStorage.getItem('token');
      const statsRes = await fetch('http://localhost:8000/api/dashboard/stats', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (statsRes.status === 401) {
        localStorage.removeItem('token');
        window.location.href = '/auth';
        return;
      }
      if (statsRes.ok) setDashboardStats(await statsRes.json());
      
      const projRes = await fetch('http://localhost:8000/api/dashboard/projects', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (projRes.status === 401) {
        localStorage.removeItem('token');
        window.location.href = '/auth';
        return;
      }
      if (projRes.ok) {
        const pList = await projRes.json();
        setProjects(pList);
        
        // Check for active delays
        const foundDelay = pList.find((p: any) => p.active_delays && p.active_delays.length > 0);
        if (foundDelay && !activeDelay) {
          setActiveDelay({
            projectId: foundDelay.id,
            taskIndex: foundDelay.active_delays[0].task_index,
            taskName: foundDelay.active_delays[0].task_name
          });
        }
        
        if (pList.length > 0) {
            const latest = pList[0];
            if (latest.schedule_data) {
                try {
                    setFinalSchedule(prev => prev ? prev : JSON.parse(latest.schedule_data));
                    setEvents(prev => prev.length > 0 ? prev : [{ type: 'agent_event', agent: 'System', status: 'success', data: { message: `Loaded historical schedule for: ${latest.name}` } }]);
                } catch(e){}
            }
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  const deleteProject = async (projectId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('Are you sure you want to delete this project?')) return;
    
    const token = localStorage.getItem('token');
    try {
      const res = await fetch(`http://localhost:8000/api/dashboard/projects/${projectId}`, {
        method: 'DELETE',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        fetchDashboardData();
        if (selectedProject?.id === projectId) setSelectedProject(null);
      }
    } catch (err) {
      console.error('Failed to delete project:', err);
    }
  };

  const submitDelayReason = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDelay || !delayReason.trim()) return;
    
    setIsResolvingDelay(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`http://localhost:8000/api/dashboard/projects/${activeDelay.projectId}/resolve-delay`, {
        method: 'POST',
        headers: { 
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          delay_reason: delayReason,
          task_index: activeDelay.taskIndex
        })
      });
      
      if (res.status === 401) {
        logout();
        return;
      }
      
      if (res.ok) {
        const data = await res.json();
        setAssistantMessages(prev => [...prev, {
          role: 'ai',
          content: `**Rescheduled!** Here is my advice: *${data.advice}*\nYour schedule has been dynamically updated to push remaining tasks forward.`,
          isLoading: false
        }]);
        setDelayReason("");
        setActiveDelay(null);
        fetchDashboardData();
        if (activeTab !== 'dashboard') setActiveTab('dashboard');
      } else {
        const errData = await res.json().catch(() => ({ detail: 'Unknown error' }));
        setAssistantMessages(prev => [...prev, {
          role: 'ai',
          content: `Failed to resolve delay: ${errData.detail}`,
          isLoading: false
        }]);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsResolvingDelay(false);
    }
  };

  const markProjectCompleted = async (id: number) => {
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`http://localhost:8000/api/dashboard/projects/${id}/complete`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        fetchDashboardData();
        if (selectedProject && selectedProject.id === id) {
          setSelectedProject({ ...selectedProject, is_completed: true });
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  const markTaskCompleted = async (projectId: number, taskIndex: number) => {
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`http://localhost:8000/api/dashboard/projects/${projectId}/tasks/${taskIndex}/complete`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        fetchDashboardData();
        if (selectedProject && selectedProject.id === projectId) {
          const updatedSchedule = JSON.parse(selectedProject.schedule_data);
          updatedSchedule[taskIndex].is_completed = true;
          setSelectedProject({ 
            ...selectedProject, 
            schedule_data: JSON.stringify(updatedSchedule),
            is_completed: data.project_completed || selectedProject.is_completed
          });
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  const fetchAnalytics = async () => {
    setIsLoadingAnalytics(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch('http://localhost:8000/api/assistant/analytics', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.status === 401) {
        localStorage.removeItem('token');
        window.location.href = '/auth';
        return;
      }
      if (res.ok) {
        const data = await res.json();
        setAnalyticsData(data);
      }
    } catch (err) {
      console.error("Failed to fetch analytics", err);
    } finally {
      setIsLoadingAnalytics(false);
    }
  };

  useEffect(() => { logsEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [events]);
  useEffect(() => { assistantEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [assistantMessages]);

  const handleSendNetwork = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;

    setEvents([]);
    setFinalSchedule(null);
    setIsProcessing(true);

    const token = localStorage.getItem('token');
    ws.current = new WebSocket(`ws://localhost:8000/api/chat/ws/${token}`);

    ws.current.onopen = () => {
      ws.current?.send(input);
      setInput('');
    };

    ws.current.onmessage = (event) => {
      if (event.data === '[DONE]') {
        setIsProcessing(false);
        ws.current?.close();
      } else {
        try {
          const parsed: AgentEvent = JSON.parse(event.data);
          if (parsed.type === 'final_schedule') {
            setFinalSchedule(parsed.schedule || []);
          } else {
            setEvents(prev => [...prev, parsed]);
          }
        } catch (err) {
          console.error("Failed to parse event", err);
        }
      }
    };
  };

  const handleSendAssistant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assistantInput.trim()) return;

    const token = localStorage.getItem('token');
    const userMsg = { role: 'user', content: assistantInput };
    const loadingMsg = { role: 'ai', content: '', isLoading: true };
    
    setAssistantMessages(prev => [...prev, userMsg, loadingMsg]);
    setAssistantInput('');
    setIsAssisting(true);

    if (!isProcessing) {
      setEvents(prev => [...prev, { type: 'agent_event', agent: 'Memory Agent', status: 'started', data: { query: userMsg.content } }]);
      setTimeout(() => setEvents(prev => [...prev, { type: 'agent_event', agent: 'Memory Agent', status: 'success', data: { matches: 3 } }]), 800);
      setTimeout(() => setEvents(prev => [...prev, { type: 'agent_event', agent: 'Synthesis Agent', status: 'started' }]), 1000);
    }

    try {
      const res = await fetch('http://localhost:8000/api/assistant/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({ message: userMsg.content })
      });
      
      const data = await res.json();
      
      if (res.status === 401) {
        logout();
        return;
      }
      
      if (res.ok) {
        setAssistantMessages(prev => prev.map(m => m.isLoading ? { role: 'ai', content: data.response } : m));
        
        if (data.frontend_action === 'reload') {
            fetchDashboardData();
        } else if (data.frontend_action === 'start_auto_scheduler' && data.goal) {
            setInput(data.goal);
            setActiveTab('outputs');
            setTimeout(() => {
               handleSendNetwork({ preventDefault: () => {} } as React.FormEvent);
            }, 500);
        }

        if (!isProcessing) {
           setEvents(prev => [...prev, { type: 'agent_event', agent: 'Synthesis Agent', status: 'success' }]);
        }
      } else {
        setAssistantMessages(prev => prev.map(m => m.isLoading ? { role: 'ai', content: `Error: ${data.detail}` } : m));
      }
    } catch (err) {
      setAssistantMessages(prev => prev.map(m => m.isLoading ? { role: 'ai', content: 'Network Error.' } : m));
    } finally {
      setIsAssisting(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectName || !projectContent) return;
    
    setUploadStatus('Uploading and analyzing project...');
    const token = localStorage.getItem('token');

    try {
      const res = await fetch('http://localhost:8000/api/assistant/upload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({ name: projectName, description: projectDesc, content: projectContent })
      });
      if (res.status === 401) {
        logout();
        return;
      }
      if (res.ok) {
        setUploadStatus('Project successfully uploaded and embedded!');
        setProjectName(''); setProjectDesc(''); setProjectContent('');
      } else {
        const data = await res.json();
        setUploadStatus(`Error: ${data.detail}`);
      }
    } catch (err) {
      setUploadStatus('Network Error.');
    }
  };

  const logout = () => {
    localStorage.removeItem('token');
    window.location.href = '/auth';
  };

  const getAgentIcon = (agentName?: string) => {
    if (!agentName) return <Bot size={14} />;
    if (agentName.includes('Priority')) return <Activity size={14} className="text-amber-500" />;
    if (agentName.includes('Risk')) return <ShieldAlert size={14} className="text-red-500" />;
    if (agentName.includes('Scheduler')) return <Calendar size={14} className="text-blue-500" />;
    if (agentName.includes('Time')) return <Clock size={14} className="text-emerald-500" />;
    if (agentName.includes('Task')) return <ListChecks size={14} className="text-purple-500" />;
    if (agentName.includes('Memory')) return <Server size={14} className="text-cyan-500" />;
    return <Bot size={14} className="text-text-muted" />;
  };

  const navItems = [
    { key: 'dashboard', label: 'Projects', icon: FolderKanban, onClick: () => { setActiveTab('dashboard'); setSelectedProject(null); } },
    { key: 'assistant', label: 'AI Assistant', icon: MessageSquare },
    { key: 'outputs', label: 'Auto-Scheduler', icon: LayoutDashboard },
    { key: 'uploads', label: 'Knowledge Base', icon: UploadCloud },
    { key: 'analytics', label: 'Analytics', icon: BarChart3 },
  ];

  return (
    <div className={`flex h-screen w-full bg-bg-app text-text-app overflow-hidden ${isDarkMode ? 'dark' : ''}`}>
      
      {/* ─── Sidebar ─────────────────────────────────────────────────────── */}
      <div className="w-[240px] flex flex-col py-6 px-4 shrink-0 border-r border-border-panel bg-bg-panel/60 backdrop-blur-xl">
        
        {/* Logo */}
        <div className="flex items-center gap-2.5 px-3 mb-8">
          <div className="h-8 w-8 bg-indigo-600 rounded-lg flex items-center justify-center shadow-sm">
            <Zap size={16} className="text-white" />
          </div>
          <span className="text-[0.9375rem] font-bold text-text-app tracking-tight">FlowSync AI</span>
        </div>
        
        {/* Navigation */}
        <nav className="flex-1 flex flex-col gap-0.5">
          <span className="text-[0.6875rem] font-semibold text-text-muted uppercase tracking-wider px-3 mb-2">Workspace</span>
          {navItems.map(item => (
            <div 
              key={item.key}
              onClick={item.onClick || (() => setActiveTab(item.key as any))} 
              className={`nav-item ${activeTab === item.key ? 'active' : ''}`}
            >
              <item.icon size={16} />
              <span>{item.label}</span>
            </div>
          ))}
        </nav>

        {/* Bottom Controls */}
        <div className="flex flex-col gap-1.5 pt-4 border-t border-border-panel">
          <button 
            onClick={() => setIsDarkMode(!isDarkMode)} 
            className="nav-item justify-between"
          >
            <span className="flex items-center gap-2.5">
              {isDarkMode ? <Moon size={16} /> : <Sun size={16} />}
              <span>Theme</span>
            </span>
            <span className="text-[0.6875rem] font-semibold text-text-muted bg-bg-item px-2 py-0.5 rounded">{isDarkMode ? 'Dark' : 'Light'}</span>
          </button>
          
          <button 
            onClick={logout} 
            className="nav-item text-red-500 hover:text-red-600 hover:bg-red-500/8"
          >
            <LogOut size={16} />
            <span>Log out</span>
          </button>
        </div>
      </div>

      {/* ─── Main Content ────────────────────────────────────────────────── */}
      <div className="flex-1 flex overflow-hidden">
        
        {/* Primary Content Area */}
        <div className="flex-1 flex flex-col overflow-hidden relative">
          
          {/* ── Tab: Projects Dashboard ──────────────────────────────────── */}
          {activeTab === 'dashboard' && (
            <div className="flex flex-col h-full animate-fade-in overflow-y-auto">
              <div className="tab-header">
                <div className="tab-header-icon bg-blue-500/10">
                  <FolderKanban size={16} className="text-blue-600 dark:text-blue-400" />
                </div>
                <div className="flex-1">
                  <h3 className="text-sm font-semibold text-text-app">{selectedProject ? selectedProject.name : 'Projects'}</h3>
                  <p className="text-xs text-text-muted">{selectedProject ? 'Project details & schedule' : 'Overview of all your projects'}</p>
                </div>
                {selectedProject && (
                  <button onClick={() => setSelectedProject(null)} className="flex items-center gap-1.5 text-xs font-medium text-text-muted hover:text-text-app bg-bg-item hover:bg-bg-item-hover px-3 py-1.5 rounded-lg transition-colors border border-border-panel">
                    <ArrowLeft size={12} /> All projects
                  </button>
                )}
              </div>
              
              {!selectedProject ? (
                <div className="p-6 space-y-6">
                  {/* Stats Grid */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div className="stat-card">
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-medium text-text-muted">Total Projects</span>
                        <FolderKanban size={15} className="text-blue-500" />
                      </div>
                      <div className="text-2xl font-bold text-text-app">{dashboardStats?.totalProjects || 0}</div>
                    </div>
                    <div className="stat-card">
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-medium text-text-muted">Completed</span>
                        <CheckCircle size={15} className="text-emerald-500" />
                      </div>
                      <div className="text-2xl font-bold text-text-app">{dashboardStats?.completedProjects || 0}</div>
                    </div>
                    <div className="stat-card">
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-medium text-text-muted">AI Agents</span>
                        <Sparkles size={15} className="text-violet-500" />
                      </div>
                      <div className="text-2xl font-bold text-text-app">{dashboardStats?.aiAgentsCount || 18}</div>
                    </div>
                  </div>

                  {/* Projects List */}
                  <div>
                    <h2 className="text-sm font-semibold text-text-app mb-3 flex items-center gap-2">
                      <ListChecks size={15} className="text-text-muted" /> Recent Projects
                    </h2>
                    {projects.length === 0 ? (
                      <div className="text-center py-16 text-text-muted">
                        <FolderKanban size={40} className="mx-auto mb-3 opacity-20" />
                        <p className="text-sm">No projects yet</p>
                        <p className="text-xs mt-1 opacity-70">Use the Auto-Scheduler to create your first project</p>
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {projects.map((p: any, i: number) => (
                          <div key={i} onClick={() => setSelectedProject(p)} className="flex items-center justify-between p-3.5 rounded-xl bg-bg-item/60 border border-border-panel hover:border-indigo-500/20 hover:bg-bg-item-hover cursor-pointer transition-all group">
                            <div className="flex items-center gap-3">
                              <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${p.is_completed ? 'bg-emerald-500/10' : 'bg-blue-500/10'}`}>
                                {p.is_completed ? <CheckCircle size={14} className="text-emerald-500" /> : <Clock size={14} className="text-blue-500" />}
                              </div>
                              <div>
                                <div className="text-sm font-medium text-text-app">{p.name}</div>
                                <div className="text-xs text-text-muted">{p.deadline ? `Due ${new Date(p.deadline).toLocaleDateString()}` : 'No deadline set'}</div>
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className={`badge ${p.is_completed ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 'bg-blue-500/10 text-blue-600 dark:text-blue-400'}`}>
                                {p.is_completed ? 'Done' : 'Active'}
                              </span>
                              <button 
                                onClick={(e) => deleteProject(p.id, e)}
                                className="p-1.5 text-text-muted hover:text-red-500 hover:bg-red-500/8 rounded-lg transition-all opacity-0 group-hover:opacity-100"
                                title="Delete Project"
                              >
                                <Trash2 size={14} />
                              </button>
                              <ChevronRight size={14} className="text-text-muted opacity-0 group-hover:opacity-100 transition-opacity" />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="p-6 space-y-5">
                  {/* Project Header */}
                  <div className="flex justify-between items-start">
                    <div>
                      <h2 className="text-lg font-bold text-text-app">{selectedProject.name}</h2>
                      <p className="text-sm text-text-muted mt-1 max-w-lg">{selectedProject.description}</p>
                      <div className="flex gap-3 mt-3">
                        <span className="badge bg-orange-500/10 text-orange-600 dark:text-orange-400 flex items-center gap-1">
                          <Calendar size={11} /> {selectedProject.deadline ? new Date(selectedProject.deadline).toLocaleDateString() : 'No deadline'}
                        </span>
                        <span className={`badge flex items-center gap-1 ${selectedProject.is_completed ? 'bg-emerald-500/10 text-emerald-600' : 'bg-blue-500/10 text-blue-600'}`}>
                          {selectedProject.is_completed ? <><CheckCircle size={11}/> Completed</> : <><Clock size={11}/> In Progress</>}
                        </span>
                      </div>
                    </div>
                    {!selectedProject.is_completed && (
                      <button 
                        onClick={() => markProjectCompleted(selectedProject.id)}
                        className="btn-primary text-sm flex items-center gap-2 shrink-0"
                      >
                        <CheckCircle size={14} /> Mark Complete
                      </button>
                    )}
                  </div>

                  {/* Risks */}
                  {selectedProject.risk_data && (
                    <div className="bg-bg-item/50 border border-red-500/10 rounded-xl p-5">
                      <h3 className="text-sm font-semibold text-text-app mb-3 flex items-center gap-2">
                        <AlertTriangle size={14} className="text-red-500" /> Risk Analysis
                      </h3>
                      <div className="space-y-2.5">
                        {(() => {
                          try {
                            const r = JSON.parse(selectedProject.risk_data);
                            return (r.risks || []).map((risk: any, i: number) => (
                              <div key={i} className="bg-bg-panel border border-border-panel p-3.5 rounded-lg">
                                <div className="flex items-center justify-between mb-1">
                                  <span className="text-sm font-medium text-text-app">{risk.risk}</span>
                                  <span className={`badge ${risk.severity === 'High' ? 'bg-red-500/10 text-red-600' : 'bg-orange-500/10 text-orange-600'}`}>
                                    {risk.severity}
                                  </span>
                                </div>
                                <p className="text-xs text-text-muted mt-1">{risk.mitigation}</p>
                              </div>
                            ));
                          } catch (e) {
                            return <p className="text-sm text-text-muted">Unable to parse risk data.</p>;
                          }
                        })()}
                      </div>
                    </div>
                  )}

                  {/* Schedule */}
                  {selectedProject.schedule_data && (
                    <div>
                      <h3 className="text-sm font-semibold text-text-app mb-3 flex items-center gap-2">
                        <Calendar size={14} className="text-blue-500" /> Schedule
                      </h3>
                      <div className="space-y-2">
                        {(() => {
                          try {
                            const s = JSON.parse(selectedProject.schedule_data);
                            return s.map((item: any, i: number) => (
                              <div key={i} className={`flex items-center gap-3 p-3.5 rounded-xl border transition-all ${item.is_completed ? 'bg-emerald-500/3 border-emerald-500/15 opacity-70' : 'bg-bg-item/40 border-border-panel'}`}>
                                <button 
                                  onClick={() => !item.is_completed && markTaskCompleted(selectedProject.id, i)}
                                  className={`h-5 w-5 rounded-full border-2 flex items-center justify-center shrink-0 transition-all ${item.is_completed ? 'bg-emerald-500 border-emerald-500' : 'border-border-panel hover:border-emerald-500'}`}
                                  disabled={item.is_completed}
                                >
                                  {item.is_completed && <CheckCircle size={10} className="text-white" />}
                                </button>
                                <div className="flex-1 min-w-0">
                                  <div className="text-[0.6875rem] font-semibold text-indigo-500 dark:text-indigo-400 uppercase tracking-wider">{item.time_block}</div>
                                  <div className={`text-sm font-medium ${item.is_completed ? 'line-through text-text-muted' : 'text-text-app'}`}>{item.task}</div>
                                </div>
                                <span className="text-xs font-medium text-text-muted bg-bg-item px-2.5 py-1 rounded-md border border-border-panel shrink-0">
                                  {item.duration || item.estimated_time}
                                </span>
                              </div>
                            ));
                          } catch (e) {
                            return <p className="text-sm text-text-muted">Unable to parse schedule data.</p>;
                          }
                        })()}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ── Tab: AI Assistant ─────────────────────────────────────────── */}
          {activeTab === 'assistant' && (
            <div className="flex flex-col h-full animate-fade-in">
              <div className="tab-header">
                <div className="tab-header-icon bg-indigo-500/10">
                  <Sparkles size={16} className="text-indigo-600 dark:text-indigo-400" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-text-app">AI Assistant</h3>
                  <p className="text-xs text-text-muted">Chat with your intelligent project advisor</p>
                </div>
              </div>
              
              <div className="flex-1 overflow-y-auto px-6 py-5 flex flex-col gap-4">
                {assistantMessages.length === 0 && (
                  <div className="flex flex-col items-center justify-center flex-1 text-center">
                    <div className="h-14 w-14 bg-indigo-500/8 rounded-2xl flex items-center justify-center mb-4">
                      <Bot size={28} className="text-indigo-500 opacity-60" />
                    </div>
                    <h3 className="text-base font-semibold text-text-app">How can I help you?</h3>
                    <p className="text-sm text-text-muted mt-1.5 max-w-sm">Ask about your projects, schedules, or tell me to delete or reschedule anything.</p>
                    <div className="flex flex-wrap gap-2 mt-5 justify-center">
                      {['What are my projects?', 'Show my goals', 'Run auto-scheduler'].map((q, i) => (
                        <button key={i} onClick={() => { setAssistantInput(q); }} className="text-xs text-text-muted bg-bg-item hover:bg-bg-item-hover border border-border-panel px-3 py-1.5 rounded-lg transition-colors">
                          {q}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {assistantMessages.map((msg, idx) => (
                  <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'} animate-fade-in`}>
                    <div className={`max-w-[80%] px-4 py-3 shadow-sm ${
                      msg.role === 'user' 
                        ? 'chat-bubble-user' 
                        : 'chat-bubble-ai'
                    }`}>
                      {msg.isLoading ? (
                        <div className="flex items-center gap-2 text-indigo-500 text-sm">
                          <div className="h-4 w-4 border-2 border-indigo-500/30 border-t-indigo-500 rounded-full animate-spin" />
                          Thinking...
                        </div>
                      ) : (
                        <div className={`text-[0.8125rem] leading-relaxed ${msg.role === 'ai' ? 'markdown-body' : ''}`}>
                          {msg.role === 'ai' ? <ReactMarkdown>{msg.content}</ReactMarkdown> : msg.content}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                <div ref={assistantEndRef} />
              </div>

              <div className="p-4 border-t border-border-panel bg-bg-panel/80 backdrop-blur-sm">
                <form onSubmit={handleSendAssistant} className="flex gap-2.5 items-end">
                  <textarea 
                    className="input-field resize-none min-h-[44px] max-h-[120px] py-2.5 flex-1" 
                    placeholder="Ask a question or give a command..." 
                    rows={1}
                    value={assistantInput} 
                    onChange={e => setAssistantInput(e.target.value)} 
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        handleSendAssistant(e as any);
                      }
                    }}
                    disabled={isAssisting} 
                  />
                  <button 
                    type="submit" 
                    className="btn-primary h-[44px] px-4 flex items-center justify-center disabled:opacity-40" 
                    disabled={!assistantInput.trim() || isAssisting}
                  >
                    <Send size={16} />
                  </button>
                </form>
              </div>
            </div>
          )}

          {/* ── Tab: Auto-Scheduler ──────────────────────────────────────── */}
          {activeTab === 'outputs' && (
            <div className="flex flex-col h-full animate-fade-in">
              <div className="tab-header">
                <div className="tab-header-icon bg-emerald-500/10">
                  <Calendar size={16} className="text-emerald-600 dark:text-emerald-400" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-text-app">Auto-Scheduler</h3>
                  <p className="text-xs text-text-muted">Multi-agent goal decomposition & scheduling</p>
                </div>
              </div>

              <div className="p-4 border-b border-border-panel">
                <form onSubmit={handleSendNetwork} className="flex gap-2.5">
                  <input 
                    type="text" 
                    className="flex-1 input-field" 
                    placeholder="Describe your goals, deadlines, and constraints..." 
                    value={input} 
                    onChange={e => setInput(e.target.value)} 
                    disabled={isProcessing} 
                  />
                  <button 
                    type="submit" 
                    className="bg-emerald-600 hover:bg-emerald-500 text-white px-5 font-semibold rounded-xl flex items-center gap-2 transition-colors text-sm shadow-sm disabled:opacity-40 shrink-0" 
                    disabled={!input.trim() || isProcessing}
                  >
                    {isProcessing ? <><RefreshCw size={14} className="animate-spin" /> Running...</> : <><ArrowUpRight size={14} /> Generate</>}
                  </button>
                </form>
              </div>
              
              <div className="flex-1 overflow-y-auto p-6">
                {!finalSchedule ? (
                  <div className="flex flex-col items-center justify-center h-full text-center">
                    <Calendar size={44} className="text-emerald-500 opacity-20 mb-4" />
                    {isProcessing ? (
                      <p className="text-sm font-medium text-emerald-600 dark:text-emerald-400 animate-pulse">Agents are negotiating your schedule...</p>
                    ) : (
                      <>
                        <p className="text-sm font-medium text-text-muted">Enter a goal above to generate a schedule</p>
                        <p className="text-xs text-text-muted mt-1 opacity-60">18 AI agents will collaborate to build your plan</p>
                      </>
                    )}
                  </div>
                ) : (
                  <div className="space-y-2 max-w-3xl mx-auto">
                    {finalSchedule.map((item, idx) => (
                      <div key={idx} className="animate-slide-up flex items-center justify-between p-4 rounded-xl bg-bg-item/40 border border-border-panel hover:border-emerald-500/20 transition-all" style={{animationDelay: `${idx * 60}ms`}}>
                        <div>
                          <div className="text-[0.6875rem] font-semibold text-emerald-600 dark:text-emerald-400 uppercase tracking-wider mb-0.5">{item.time_block}</div>
                          <div className="text-sm font-medium text-text-app">{item.task}</div>
                        </div>
                        <span className="badge bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 shrink-0">
                          {item.duration || item.estimated_time}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ── Tab: Knowledge Base ───────────────────────────────────────── */}
          {activeTab === 'uploads' && (
            <div className="flex flex-col h-full animate-fade-in">
              <div className="tab-header">
                <div className="tab-header-icon bg-purple-500/10">
                  <UploadCloud size={16} className="text-purple-600 dark:text-purple-400" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-text-app">Knowledge Base</h3>
                  <p className="text-xs text-text-muted">Upload context for the AI to reference</p>
                </div>
              </div>
              
              <div className="flex-1 overflow-y-auto p-6 flex justify-center">
                <div className="w-full max-w-xl">
                  <p className="text-sm text-text-muted mb-5 leading-relaxed">
                    Paste your project documentation, assignments, or requirements. The AI will embed this into its vector memory and reference it when answering questions.
                  </p>
                  
                  <form onSubmit={handleUpload} className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-text-app mb-1.5">Project Name</label>
                      <input type="text" className="input-field" placeholder="e.g. CS301 Assignment" value={projectName} onChange={e => setProjectName(e.target.value)} required />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-text-app mb-1.5">Description <span className="text-text-muted font-normal">(optional)</span></label>
                      <input type="text" className="input-field" placeholder="Brief summary..." value={projectDesc} onChange={e => setProjectDesc(e.target.value)} />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-text-app mb-1.5">Content</label>
                      <textarea className="input-field min-h-[200px] font-mono text-[0.8125rem]" placeholder="Paste all text content here..." value={projectContent} onChange={e => setProjectContent(e.target.value)} required />
                    </div>
                    <button type="submit" className="w-full btn-primary py-3 flex items-center justify-center gap-2">
                      <UploadCloud size={16} /> Upload to AI Memory
                    </button>
                  </form>
                  {uploadStatus && (
                    <div className={`mt-5 p-3.5 rounded-xl text-center text-sm font-medium ${uploadStatus.includes('Error') ? 'bg-red-500/8 border border-red-500/15 text-red-600 dark:text-red-400' : 'bg-emerald-500/8 border border-emerald-500/15 text-emerald-600 dark:text-emerald-400'}`}>
                      {uploadStatus}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* ── Tab: Analytics ────────────────────────────────────────────── */}
          {activeTab === 'analytics' && (
            <div className="flex flex-col h-full animate-fade-in overflow-y-auto">
              <div className="tab-header">
                <div className="tab-header-icon bg-orange-500/10">
                  <BarChart3 size={16} className="text-orange-600 dark:text-orange-400" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-text-app">Productivity Analytics</h3>
                  <p className="text-xs text-text-muted">Track delays, distractions, and focus metrics</p>
                </div>
              </div>
              
              {isLoadingAnalytics || !analyticsData ? (
                <div className="flex flex-col items-center justify-center flex-1">
                  <div className="h-8 w-8 border-2 border-orange-500/30 border-t-orange-500 rounded-full animate-spin mb-3" />
                  <p className="text-sm text-text-muted">Loading analytics...</p>
                </div>
              ) : (
                <div className="p-6 space-y-6">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    {analyticsData.metrics.map((m: any, i: number) => {
                      const IconMap: any = { 'Avg Task Delay': Clock, 'Distractions Logged': ShieldAlert, 'Focus Score': Zap, 'Time Saved by AI': TrendingDown };
                      const Icon = IconMap[m.label] || BarChart3;
                      return (
                        <div key={i} className="stat-card">
                          <div className="flex items-center justify-between mb-3">
                            <span className="text-xs font-medium text-text-muted">{m.label}</span>
                            <Icon className={`h-4 w-4 ${m.color}`} />
                          </div>
                          <p className="text-2xl font-bold text-text-app">{m.value}</p>
                        </div>
                      );
                    })}
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                    <div className="bg-bg-item/40 border border-border-panel rounded-xl p-5">
                      <h2 className="text-sm font-semibold text-text-app mb-3 flex items-center gap-2">
                        <ShieldAlert size={14} className="text-red-500" /> Recent Distractions
                      </h2>
                      <div className="space-y-2">
                        {analyticsData.recentDistractions.map((item: any, i: number) => (
                          <div key={i} className="flex justify-between items-center text-sm p-3 rounded-lg bg-bg-panel border border-border-panel">
                            <div className="flex items-center gap-2.5">
                              <div className={`h-2 w-2 rounded-full ${item.color}`} />
                              <span className="text-sm text-text-app">{item.title}</span>
                            </div>
                            <span className="text-xs font-mono text-text-muted">{item.time}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="bg-bg-item/40 border border-border-panel rounded-xl p-5">
                      <h2 className="text-sm font-semibold text-text-app mb-3 flex items-center gap-2">
                        <Clock size={14} className="text-orange-500" /> Delay Analysis
                      </h2>
                      <p className="text-sm text-text-muted leading-relaxed bg-bg-panel p-3.5 rounded-lg border-l-2 border-l-indigo-500 mb-4">
                        {analyticsData.delayAnalysis.description}
                      </p>
                      <div>
                        <div className="flex justify-between text-xs text-text-muted mb-2 font-medium">
                          <span>Prerequisites ({analyticsData.delayAnalysis.prerequisites}%)</span>
                          <span>Distraction ({analyticsData.delayAnalysis.distraction}%)</span>
                          <span>Other ({analyticsData.delayAnalysis.other}%)</span>
                        </div>
                        <div className="h-2 w-full bg-bg-item rounded-full overflow-hidden flex">
                          <div className="h-full bg-indigo-500 rounded-l-full" style={{ width: `${analyticsData.delayAnalysis.prerequisites}%` }} />
                          <div className="h-full bg-purple-500" style={{ width: `${analyticsData.delayAnalysis.distraction}%` }} />
                          <div className="h-full bg-zinc-400 rounded-r-full" style={{ width: `${analyticsData.delayAnalysis.other}%` }} />
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* ─── Right Panel: Live Agent Stream ────────────────────────────── */}
        <div className="w-[340px] flex flex-col border-l border-border-panel bg-bg-panel/40 backdrop-blur-sm shrink-0">
          <div className="p-4 border-b border-border-panel flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-text-app flex items-center gap-2">
                <Activity size={14} className="text-indigo-500" />
                Agent Activity
              </h2>
              <p className="text-xs text-text-muted mt-0.5 ml-[22px]">Live orchestrator feed</p>
            </div>
            {isProcessing && (
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-indigo-500" />
              </span>
            )}
          </div>
          
          <div className="flex-1 overflow-y-auto p-3 space-y-2">
            {events.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-full text-center">
                <Server size={24} className="text-text-muted opacity-20 mb-2" />
                <p className="text-xs text-text-muted">Waiting for agent activity...</p>
              </div>
            ) : (
              events.map((log, idx) => (
                <div key={idx} className="animate-fade-in text-xs bg-bg-item/60 border border-border-panel p-3 rounded-lg relative overflow-hidden">
                  <div className={`absolute top-0 left-0 w-[2px] h-full ${
                    log.agent?.includes('Priority') ? 'bg-amber-500' :
                    log.agent?.includes('Scheduler') ? 'bg-blue-500' :
                    log.agent?.includes('Risk') ? 'bg-red-500' :
                    log.agent?.includes('Memory') ? 'bg-cyan-500' : 'bg-indigo-500'
                  }`} />
                  
                  <div className="flex justify-between items-center mb-1.5 pl-2">
                    <span className="font-semibold text-text-app flex items-center gap-1.5">
                      {getAgentIcon(log.agent)}
                      {log.agent || log.type}
                    </span>
                    {log.status && (
                      <span className={`badge text-[0.5625rem] ${
                        log.status === 'success' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400' : 
                        log.status === 'failed' ? 'bg-red-500/10 text-red-600 dark:text-red-400' : 
                        'bg-blue-500/10 text-blue-600 dark:text-blue-400'
                      }`}>
                        {log.status}
                      </span>
                    )}
                  </div>
                  
                  {log.data && Object.keys(log.data).length > 0 && (
                    <div className="bg-bg-input rounded-md p-2 overflow-x-auto border border-border-panel ml-2 mt-1">
                      <pre className="text-[0.625rem] text-text-muted font-mono leading-relaxed">
                        {JSON.stringify(log.data, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              ))
            )}
            <div ref={logsEndRef} />
          </div>
        </div>
      </div>
      
      {/* ─── Delay Resolution Modal ──────────────────────────────────────── */}
      {activeDelay && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-[100] flex items-center justify-center animate-fade-in p-4">
          <div className="bg-bg-panel border border-border-panel shadow-2xl rounded-2xl w-full max-w-md overflow-hidden animate-slide-up">
            <div className="bg-red-500/6 border-b border-red-500/10 p-5 flex items-center gap-3">
              <div className="h-10 w-10 bg-red-500/10 rounded-xl flex items-center justify-center shrink-0">
                <AlertTriangle className="text-red-500" size={20} />
              </div>
              <div>
                <h3 className="text-base font-bold text-text-app">Task Overdue</h3>
                <p className="text-xs text-text-muted">The scheduled time period has passed</p>
              </div>
            </div>
            <div className="p-5">
              <div className="mb-5">
                <p className="text-sm text-text-muted mb-2">You missed the deadline for:</p>
                <div className="bg-bg-item border border-border-panel p-3.5 rounded-xl">
                  <span className="text-[0.6875rem] font-semibold text-indigo-500 uppercase tracking-wider block mb-0.5">Task {activeDelay.taskIndex + 1}</span>
                  <span className="text-sm font-semibold text-text-app">{activeDelay.taskName}</span>
                </div>
              </div>
              <form onSubmit={submitDelayReason}>
                <label className="block text-sm font-medium text-text-app mb-1.5">
                  What caused this delay?
                </label>
                <textarea 
                  className="input-field min-h-[90px] mb-4" 
                  placeholder="e.g., Got distracted by social media, previous task took longer..."
                  value={delayReason}
                  onChange={e => setDelayReason(e.target.value)}
                  disabled={isResolvingDelay}
                  required
                />
                <button 
                  type="submit" 
                  className="w-full bg-gradient-to-r from-red-600 to-orange-600 hover:from-red-500 hover:to-orange-500 text-white py-2.5 rounded-xl font-semibold text-sm flex items-center justify-center gap-2 transition-all shadow-sm disabled:opacity-40"
                  disabled={!delayReason.trim() || isResolvingDelay}
                >
                  {isResolvingDelay ? (
                    <><div className="h-4 w-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Resolving...</>
                  ) : (
                    'Submit & Reschedule'
                  )}
                </button>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
