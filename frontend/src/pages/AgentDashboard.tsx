import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import { 
  Send, LogOut, Bot, Server, ShieldAlert, Calendar, 
  Clock, Activity, ListChecks, MessageSquare, UploadCloud, 
  LayoutDashboard, Zap, TrendingDown, RefreshCw, BarChart3,
  Sun, Moon
} from 'lucide-react';

interface AgentEvent {
  type: 'agent_event' | 'final_schedule';
  agent?: string;
  status?: string;
  data?: any;
  schedule?: any[];
}

export default function AgentDashboard() {
  const [activeTab, setActiveTab] = useState<'outputs' | 'assistant' | 'uploads' | 'analytics'>('assistant');
  const [isDarkMode, setIsDarkMode] = useState(() => {
    return localStorage.getItem('theme') !== 'light';
  });
  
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

  const fetchAnalytics = async () => {
    setIsLoadingAnalytics(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch('http://localhost:8000/api/assistant/analytics', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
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

    // Mock live logs trigger for UI demo purposes if no active WS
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
    if (!agentName) return <Bot size={16} />;
    if (agentName.includes('Priority')) return <Activity size={16} className="text-amber-500" />;
    if (agentName.includes('Risk')) return <ShieldAlert size={16} className="text-red-500" />;
    if (agentName.includes('Scheduler')) return <Calendar size={16} className="text-blue-500" />;
    if (agentName.includes('Time')) return <Clock size={16} className="text-emerald-500" />;
    if (agentName.includes('Task')) return <ListChecks size={16} className="text-purple-500" />;
    if (agentName.includes('Memory')) return <Server size={16} className="text-cyan-500" />;
    return <Bot size={16} className="text-text-muted" />;
  };

  return (
    <div className={`flex h-screen w-full bg-bg-app text-text-app font-sans overflow-hidden ${isDarkMode ? 'dark' : ''}`}>
      
      {/* Sidebar Navigation */}
      <div className="w-64 glass-panel m-4 flex flex-col p-6 shrink-0 animate-slide-up">
        <h2 className="text-xl font-bold flex items-center gap-2 mb-10 text-text-app tracking-tight">
          <div className="bg-gradient-to-br from-indigo-500 to-purple-600 p-2 rounded-xl shadow-lg shadow-indigo-500/30">
            <Bot size={24} className="text-white animate-float" />
          </div>
          FlowSync AI
        </h2>
        
        <div className="flex-1 flex flex-col gap-2">
          <div 
            onClick={() => setActiveTab('assistant')} 
            className={`flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all duration-300 ${activeTab === 'assistant' ? 'bg-indigo-500/10 text-indigo-500 dark:text-indigo-300 font-medium shadow-sm border border-indigo-500/20' : 'text-text-muted hover:text-text-app hover:bg-bg-item-hover'}`}
          >
            <MessageSquare size={18} className={activeTab === 'assistant' ? 'text-indigo-500 dark:text-indigo-400' : ''} /> AI Assistant
          </div>
          <div 
            onClick={() => setActiveTab('outputs')} 
            className={`flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all duration-300 ${activeTab === 'outputs' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-300 font-medium shadow-sm border border-emerald-500/20' : 'text-text-muted hover:text-text-app hover:bg-bg-item-hover'}`}
          >
            <LayoutDashboard size={18} className={activeTab === 'outputs' ? 'text-emerald-500 dark:text-emerald-400' : ''} /> Auto-Scheduler
          </div>
          <div 
            onClick={() => setActiveTab('uploads')} 
            className={`flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all duration-300 ${activeTab === 'uploads' ? 'bg-purple-500/10 text-purple-600 dark:text-purple-300 font-medium shadow-sm border border-purple-500/20' : 'text-text-muted hover:text-text-app hover:bg-bg-item-hover'}`}
          >
            <UploadCloud size={18} className={activeTab === 'uploads' ? 'text-purple-500 dark:text-purple-400' : ''} /> Knowledge Base
          </div>
          <div 
            onClick={() => setActiveTab('analytics')} 
            className={`flex items-center gap-3 p-3 rounded-xl cursor-pointer transition-all duration-300 ${activeTab === 'analytics' ? 'bg-orange-500/10 text-orange-600 dark:text-orange-300 font-medium shadow-sm border border-orange-500/20' : 'text-text-muted hover:text-text-app hover:bg-bg-item-hover'}`}
          >
            <BarChart3 size={18} className={activeTab === 'analytics' ? 'text-orange-500 dark:text-orange-400' : ''} /> Analytics
          </div>
        </div>

        <div className="flex flex-col gap-3 mt-auto">
          <button 
            onClick={() => setIsDarkMode(!isDarkMode)} 
            className="flex items-center justify-between w-full p-3 rounded-xl bg-bg-item hover:bg-bg-item-hover text-text-muted hover:text-text-app transition-colors font-medium border border-border-panel"
          >
            <span className="flex items-center gap-2">
              {isDarkMode ? <Moon size={18} /> : <Sun size={18} />} Theme
            </span>
            <span className="text-xs font-bold uppercase">{isDarkMode ? 'Dark' : 'Light'}</span>
          </button>
          
          <button 
            onClick={logout} 
            className="flex items-center justify-center gap-2 w-full p-3 rounded-xl bg-red-500/10 text-red-500 hover:bg-red-500/20 hover:text-red-600 dark:hover:text-red-400 transition-colors font-medium"
          >
            <LogOut size={18} /> Logout
          </button>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 flex p-4 pl-0 gap-4 overflow-hidden">
        
        {/* Left Dynamic Pane (Tabs) */}
        <div className="flex flex-col flex-1 max-w-4xl glass-panel relative overflow-hidden shadow-2xl animate-slide-up delay-100">
          
          {/* Tab Content: AI Assistant */}
          {activeTab === 'assistant' && (
            <div className="flex flex-col h-full absolute inset-0 animate-slide-up">
              <div className="p-5 border-b border-border-panel bg-bg-item flex items-center gap-3 z-10">
                <div className="bg-gradient-to-br from-indigo-500 to-purple-600 p-2 rounded-lg shadow-[0_0_15px_rgba(99,102,241,0.3)]">
                  <Zap size={18} className="text-white animate-pulse" />
                </div>
                <div>
                  <h3 className="font-semibold text-text-app tracking-wide">RAG AI Assistant</h3>
                  <p className="text-xs text-text-muted">Ask about your uploaded knowledge base</p>
                </div>
              </div>
              
              <div className="flex-1 overflow-y-auto p-6 flex flex-col gap-6 bg-bg-app/50">
                {assistantMessages.length === 0 && (
                  <div className="flex flex-col items-center justify-center h-full text-text-muted mt-10">
                    <Bot size={56} className="mb-4 opacity-50 text-indigo-500" />
                    <h3 className="text-lg font-medium text-text-app">How can I help you today?</h3>
                    <p className="text-sm mt-2 max-w-sm text-center">I have access to your uploaded projects and can orchestrate agents to answer your questions.</p>
                  </div>
                )}
                {assistantMessages.map((msg, idx) => (
                  <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'} animate-slide-up delay-100`}>
                    <div className={`max-w-[85%] p-4 rounded-2xl shadow-sm ${
                      msg.role === 'user' 
                        ? 'bg-indigo-600/90 text-white rounded-br-sm shadow-[0_0_20px_rgba(79,70,229,0.2)]' 
                        : 'bg-bg-panel border border-border-panel text-text-app rounded-bl-sm shadow-lg'
                    }`}>
                      <div className={`text-[10px] font-bold uppercase tracking-wider mb-1.5 ${msg.role === 'user' ? 'opacity-60 text-white' : 'text-text-muted'}`}>
                        {msg.role === 'user' ? 'You' : 'AI Assistant'}
                      </div>
                      {msg.isLoading ? (
                        <div className="flex items-center gap-2 text-indigo-500">
                          <RefreshCw className="h-4 w-4 animate-spin text-indigo-500" /> Connecting to Orchestrator...
                        </div>
                      ) : (
                        <div className={msg.role === 'ai' ? 'markdown-body' : 'whitespace-pre-wrap'}>
                          {msg.role === 'ai' ? <ReactMarkdown>{msg.content}</ReactMarkdown> : msg.content}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                <div ref={assistantEndRef} />
              </div>

              <div className="p-5 border-t border-border-panel bg-bg-panel">
                <form onSubmit={handleSendAssistant} className="flex gap-3 relative">
                  <input 
                    type="text" 
                    className="input-field shadow-inner" 
                    placeholder="Ask a question about your projects..." 
                    value={assistantInput} 
                    onChange={e => setAssistantInput(e.target.value)} 
                    disabled={isAssisting} 
                  />
                  <button 
                    type="submit" 
                    className="absolute right-2 top-2 bottom-2 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white px-5 rounded-lg flex items-center justify-center transition-all shadow-[0_0_15px_rgba(99,102,241,0.3)] disabled:opacity-50" 
                    disabled={!assistantInput.trim() || isAssisting}
                  >
                    <Send size={18} />
                  </button>
                </form>
              </div>
            </div>
          )}

          {/* Tab Content: Scheduler */}
          {activeTab === 'outputs' && (
            <div className="flex flex-col h-full absolute inset-0 animate-slide-up bg-bg-app/50">
              <div className="p-5 border-b border-border-panel bg-bg-item flex items-center gap-3 z-10">
                <div className="bg-gradient-to-br from-emerald-500 to-teal-600 p-2 rounded-lg shadow-lg">
                  <Calendar size={18} className="text-white" />
                </div>
                <div>
                  <h3 className="font-semibold text-text-app tracking-wide">Auto-Scheduler</h3>
                  <p className="text-xs text-text-muted">Multi-agent goal decomposition & scheduling</p>
                </div>
              </div>

              <div className="p-5 border-b border-border-panel bg-bg-item/50">
                <form onSubmit={handleSendNetwork} className="flex gap-3">
                  <input 
                    type="text" 
                    className="flex-1 input-field" 
                    placeholder="State your goals, deadlines, and constraints..." 
                    value={input} 
                    onChange={e => setInput(e.target.value)} 
                    disabled={isProcessing} 
                  />
                  <button 
                    type="submit" 
                    className="bg-emerald-600 hover:bg-emerald-500 text-white px-6 font-medium rounded-xl flex items-center justify-center gap-2 transition-colors shadow-lg shadow-emerald-900/20 disabled:opacity-50" 
                    disabled={!input.trim() || isProcessing}
                  >
                    {isProcessing ? <><RefreshCw size={18} className="animate-spin" /> Working...</> : <><Send size={18} /> Generate Schedule</>}
                  </button>
                </form>
              </div>
              
              <div className="flex-1 overflow-y-auto p-6">
                {!finalSchedule ? (
                  <div className="flex flex-col items-center justify-center h-full text-text-muted mt-10">
                    <Calendar size={56} className="mb-4 opacity-30 text-emerald-500" />
                    {isProcessing ? (
                      <h3 className="text-lg font-medium text-emerald-500 animate-pulse">Agents are actively negotiating your schedule...</h3>
                    ) : (
                      <h3 className="text-lg font-medium text-text-muted">Enter your goals above to generate a schedule.</h3>
                    )}
                  </div>
                ) : (
                  <div className="flex flex-col gap-3 max-w-3xl mx-auto">
                    {finalSchedule.map((item, idx) => (
                      <div key={idx} className="animate-slide-up bg-bg-panel border border-emerald-500/20 p-5 rounded-2xl flex justify-between items-center shadow-lg hover:border-emerald-500/40 transition-all hover:shadow-[0_0_20px_rgba(16,185,129,0.15)]" style={{animationDelay: `${idx * 100}ms`}}>
                        <div>
                          <div className="text-emerald-500 dark:text-emerald-400 text-xs font-bold uppercase tracking-wider mb-1">{item.time_block}</div>
                          <div className="font-semibold text-lg text-text-app">{item.task}</div>
                        </div>
                        <span className="bg-emerald-500/10 text-emerald-600 dark:text-emerald-300 border border-emerald-500/30 px-3 py-1 rounded-lg text-sm font-bold shadow-sm">
                          {item.duration || item.estimated_time}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Tab Content: Upload Projects */}
          {activeTab === 'uploads' && (
            <div className="flex flex-col h-full absolute inset-0 animate-slide-up bg-bg-app/50">
              <div className="p-5 border-b border-border-panel bg-bg-item flex items-center gap-3 z-10">
                <div className="bg-gradient-to-br from-purple-500 to-pink-600 p-2 rounded-lg shadow-lg">
                  <UploadCloud size={18} className="text-white" />
                </div>
                <div>
                  <h3 className="font-semibold text-text-app tracking-wide">Knowledge Base</h3>
                  <p className="text-xs text-text-muted">Upload context for the AI Assistant</p>
                </div>
              </div>
              
              <div className="flex-1 overflow-y-auto p-8 flex flex-col items-center">
                <div className="w-full max-w-2xl">
                  <div className="bg-bg-panel border border-border-panel rounded-2xl p-8 shadow-xl">
                    <p className="text-text-app opacity-80 mb-6 text-sm leading-relaxed">
                      Paste your project requirements, assignments, or codebase documentation here. The AI Assistant will read it, embed it into the vector database, and remember it for all your questions.
                    </p>
                    
                    <form onSubmit={handleUpload} className="flex flex-col gap-4">
                      <div>
                        <label className="block text-xs font-medium text-text-muted mb-1.5 uppercase tracking-wide">Project Name</label>
                        <input type="text" className="input-field" placeholder="e.g. AgentVerse Rules" value={projectName} onChange={e => setProjectName(e.target.value)} required />
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-text-muted mb-1.5 uppercase tracking-wide">Description (Optional)</label>
                        <input type="text" className="input-field" placeholder="Short summary..." value={projectDesc} onChange={e => setProjectDesc(e.target.value)} />
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-text-muted mb-1.5 uppercase tracking-wide">Raw Content</label>
                        <textarea className="input-field min-h-[250px] font-mono text-sm" placeholder="Paste all the text data here..." value={projectContent} onChange={e => setProjectContent(e.target.value)} required />
                      </div>
                      <button type="submit" className="mt-4 bg-purple-600 hover:bg-purple-500 text-white py-3 font-medium rounded-xl shadow-lg shadow-purple-900/20 transition-all flex justify-center items-center gap-2">
                        <UploadCloud size={18} /> Save to AI Memory
                      </button>
                    </form>
                    {uploadStatus && (
                      <div className={`mt-6 p-4 rounded-xl text-center text-sm font-medium border ${uploadStatus.includes('Error') ? 'bg-red-500/10 border-red-500/20 text-red-500 dark:text-red-400' : 'bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400'}`}>
                        {uploadStatus}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Tab Content: Analytics */}
          {activeTab === 'analytics' && (
            <div className="flex flex-col h-full absolute inset-0 animate-slide-up overflow-y-auto bg-bg-app/50">
              <div className="p-5 border-b border-border-panel bg-bg-item flex items-center gap-3 sticky top-0 z-10">
                <div className="bg-gradient-to-br from-orange-500 to-amber-600 p-2 rounded-lg shadow-lg">
                  <BarChart3 size={18} className="text-white" />
                </div>
                <div>
                  <h3 className="font-semibold text-text-app tracking-wide">Productivity Analytics</h3>
                  <p className="text-xs text-text-muted">Track delays, distractions, and focus</p>
                </div>
              </div>
              
              {isLoadingAnalytics || !analyticsData ? (
                <div className="flex flex-col items-center justify-center flex-1 mt-20 text-text-muted">
                  <RefreshCw size={40} className="animate-spin mb-4 text-orange-500 opacity-80" />
                  <p>Loading Agent Analytics...</p>
                </div>
              ) : (
                <div className="p-6 space-y-6">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    {analyticsData.metrics.map((m: any, i: number) => {
                      const IconMap: any = { 'Avg Task Delay': Clock, 'Distractions Logged': ShieldAlert, 'Focus Score': Zap, 'Time Saved by AI': TrendingDown };
                      const Icon = IconMap[m.label] || BarChart3;
                      return (
                        <div key={i} className={`p-5 rounded-2xl border ${m.border} ${m.bg} shadow-lg flex flex-col justify-between bg-bg-panel`}>
                          <div className="flex items-center justify-between mb-3">
                            <span className="text-sm font-medium text-text-app opacity-80">{m.label}</span>
                            <Icon className={`h-5 w-5 ${m.color}`} />
                          </div>
                          <p className="text-3xl font-bold text-text-app tracking-tight">{m.value}</p>
                        </div>
                      );
                    })}
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <div className="bg-bg-panel border border-border-panel rounded-2xl p-6 shadow-xl">
                      <h2 className="text-lg font-semibold text-text-app mb-4 border-b border-border-panel pb-3 flex items-center gap-2">
                        <ShieldAlert size={18} className="text-red-500" /> Recent Distractions
                      </h2>
                      <ul className="space-y-4">
                        {analyticsData.recentDistractions.map((item: any, i: number) => (
                          <li key={i} className="flex justify-between items-center text-sm p-3 rounded-xl bg-bg-item border border-border-panel">
                            <div className="flex items-center gap-3">
                              <div className={`h-2.5 w-2.5 rounded-full ${item.color} shadow-sm`}></div>
                              <span className="text-text-app font-medium">{item.title}</span>
                            </div>
                            <span className="text-text-muted font-mono bg-bg-app px-2 py-1 rounded-md border border-border-panel">{item.time}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="bg-bg-panel border border-border-panel rounded-2xl p-6 shadow-xl">
                      <h2 className="text-lg font-semibold text-text-app mb-4 border-b border-border-panel pb-3 flex items-center gap-2">
                        <Clock size={18} className="text-orange-500" /> Delay Analysis
                      </h2>
                      <div className="space-y-5">
                        <p className="text-sm text-text-app opacity-90 leading-relaxed bg-bg-item p-4 rounded-xl border border-blue-500/20 border-l-4 border-l-blue-500">
                          {analyticsData.delayAnalysis.description}
                        </p>
                        <div>
                          <div className="flex justify-between text-xs text-text-muted mb-2 font-medium">
                            <span>Prerequisites ({analyticsData.delayAnalysis.prerequisites}%)</span>
                            <span>Distraction ({analyticsData.delayAnalysis.distraction}%)</span>
                            <span>Other ({analyticsData.delayAnalysis.other}%)</span>
                          </div>
                          <div className="h-3 w-full bg-border-panel rounded-full overflow-hidden flex shadow-inner">
                            <div className="h-full bg-blue-500 relative" style={{ width: `${analyticsData.delayAnalysis.prerequisites}%` }}><div className="absolute inset-0 bg-white/20 animate-pulse"></div></div>
                            <div className="h-full bg-purple-500" style={{ width: `${analyticsData.delayAnalysis.distraction}%` }}></div>
                            <div className="h-full bg-slate-400" style={{ width: `${analyticsData.delayAnalysis.other}%` }}></div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

        </div>

        {/* Right Live Analytics Pane (Always visible to show Agent Activity) */}
        <div className="w-96 flex flex-col glass-panel overflow-hidden shadow-2xl relative animate-slide-up delay-200">
          <div className="bg-bg-panel border-b border-border-panel p-5 z-10 flex items-center justify-between">
            <div className="animate-pulse-glow p-1 rounded-lg">
              <h2 className="font-bold text-text-app text-sm flex items-center gap-2 tracking-wide">
                <Activity size={16} className="text-indigo-500" />
                Live Agent Stream
              </h2>
              <p className="text-xs text-text-muted mt-1 pl-6">Real-time orchestrator logs</p>
            </div>
            {isProcessing && <span className="flex h-3 w-3"><span className="animate-ping absolute inline-flex h-3 w-3 rounded-full bg-indigo-400 opacity-75"></span><span className="relative inline-flex rounded-full h-3 w-3 bg-indigo-500"></span></span>}
          </div>
          
          <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-bg-app/30">
            {events.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-full text-center opacity-60">
                <Server size={32} className="mb-2 text-text-muted animate-float" />
                <p className="text-xs text-text-muted">Waiting for agent execution...</p>
              </div>
            ) : (
              events.map((log, idx) => (
                <div key={idx} className="animate-slide-up text-xs bg-bg-panel p-4 rounded-xl border border-border-panel shadow-md relative overflow-hidden">
                  <div className={`absolute top-0 left-0 w-1 h-full ${
                    log.agent?.includes('Priority') ? 'bg-amber-500' :
                    log.agent?.includes('Scheduler') ? 'bg-blue-500' :
                    log.agent?.includes('Risk') ? 'bg-red-500' :
                    log.agent?.includes('Memory') ? 'bg-cyan-500' : 'bg-purple-500'
                  }`}></div>
                  
                  <div className="flex justify-between items-center mb-3 pl-1">
                    <span className="font-bold text-text-app uppercase tracking-wider flex items-center gap-1.5">
                      {getAgentIcon(log.agent)}
                      {log.agent || log.type}
                    </span>
                    {log.status && (
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                        log.status === 'success' ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20' : 
                        log.status === 'failed' ? 'bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20' : 
                        'bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20'
                      }`}>
                        {log.status}
                      </span>
                    )}
                  </div>
                  
                  {log.data && Object.keys(log.data).length > 0 && (
                    <div className="bg-bg-input rounded-lg p-3 overflow-x-auto border border-border-panel ml-1">
                      <pre className="text-[10px] text-text-muted font-mono leading-relaxed">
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
    </div>
  );
}
