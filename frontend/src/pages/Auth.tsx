import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogIn, UserPlus, ArrowRight, Shield, Zap, BarChart3 } from 'lucide-react';

export default function Auth() {
  const [isLogin, setIsLogin] = useState(true);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    const endpoint = isLogin ? '/api/auth/login' : '/api/auth/register';
    
    try {
      const response = await fetch(`http://localhost:8000${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password })
      });
      
      const data = await response.json();
      if (response.ok) {
        localStorage.setItem('token', data.access_token);
        window.location.href = '/dashboard';
      } else {
        setError(data.detail || 'Authentication failed');
      }
    } catch (error) {
      console.error(error);
      setError('Unable to connect to the server');
    } finally {
      setIsLoading(false);
    }
  };

  const features = [
    { icon: Zap, title: '18 AI Agents', desc: 'Orchestrated multi-agent pipeline' },
    { icon: BarChart3, title: 'Smart Scheduling', desc: 'Precision time-blocked execution plans' },
    { icon: Shield, title: 'Risk Mitigation', desc: 'Automated risk detection & negotiation' },
  ];

  return (
    <div className="flex min-h-screen bg-bg-app">
      
      {/* Left Panel — Branding & Features */}
      <div className="hidden lg:flex flex-col justify-between w-[480px] xl:w-[560px] bg-gradient-to-b from-indigo-600 via-indigo-700 to-violet-800 p-12 text-white relative overflow-hidden">
        {/* Decorative Elements */}
        <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-white/5 rounded-full -mr-64 -mt-64" />
        <div className="absolute bottom-0 left-0 w-[400px] h-[400px] bg-white/5 rounded-full -ml-48 -mb-48" />
        <div className="absolute top-1/2 right-0 w-[200px] h-[200px] bg-white/3 rounded-full -mr-24" />
        
        <div className="relative z-10">
          <div className="flex items-center gap-3 mb-2">
            <div className="h-10 w-10 bg-white/15 backdrop-blur-sm rounded-xl flex items-center justify-center border border-white/20">
              <Zap size={22} className="text-white" />
            </div>
            <span className="text-2xl font-bold tracking-tight">FlowSync AI</span>
          </div>
          <p className="text-indigo-200/80 text-sm mt-1 ml-[52px]">Multi-Agent Orchestration Platform</p>
        </div>
        
        <div className="relative z-10 space-y-6">
          <h2 className="text-3xl xl:text-4xl font-bold leading-tight tracking-tight">
            Intelligent scheduling<br />
            powered by <span className="text-indigo-200">AI agents</span>
          </h2>
          <p className="text-indigo-200/70 text-sm leading-relaxed max-w-[360px]">
            Transform complex goals into precision-scheduled execution plans with real-time risk analysis and adaptive rescheduling.
          </p>
          
          <div className="space-y-4 pt-4">
            {features.map((f, i) => (
              <div key={i} className="flex items-center gap-4 group">
                <div className="h-10 w-10 bg-white/10 rounded-lg flex items-center justify-center border border-white/10 group-hover:bg-white/15 transition-colors shrink-0">
                  <f.icon size={18} className="text-indigo-200" />
                </div>
                <div>
                  <div className="text-sm font-semibold text-white">{f.title}</div>
                  <div className="text-xs text-indigo-300/70">{f.desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
        
        <div className="relative z-10 text-xs text-indigo-300/50">
          © 2026 AgentVerse · Built with FastAPI, React & Groq
        </div>
      </div>

      {/* Right Panel — Auth Form */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-[400px] animate-fade-in">
          
          {/* Mobile Logo */}
          <div className="lg:hidden flex items-center gap-3 mb-10">
            <div className="h-10 w-10 bg-indigo-600 rounded-xl flex items-center justify-center">
              <Zap size={22} className="text-white" />
            </div>
            <span className="text-xl font-bold text-text-app tracking-tight">FlowSync AI</span>
          </div>
          
          <div className="mb-8">
            <h1 className="text-2xl font-bold text-text-app tracking-tight">
              {isLogin ? 'Welcome back' : 'Create your account'}
            </h1>
            <p className="text-text-muted text-sm mt-1.5">
              {isLogin 
                ? 'Enter your credentials to access the dashboard' 
                : 'Get started with your intelligent scheduling assistant'}
            </p>
          </div>

          {error && (
            <div className="mb-5 p-3.5 bg-red-500/8 border border-red-500/15 rounded-xl text-red-600 dark:text-red-400 text-sm font-medium animate-slide-up">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-text-app mb-1.5">Username</label>
              <input
                type="text"
                placeholder="Enter your username"
                className="input-field"
                value={username}
                onChange={e => setUsername(e.target.value)}
                required
                autoFocus
              />
            </div>
            
            <div>
              <label className="block text-sm font-medium text-text-app mb-1.5">Password</label>
              <input
                type="password"
                placeholder="Enter your password"
                className="input-field"
                value={password}
                onChange={e => setPassword(e.target.value)}
                required
              />
            </div>
            
            <button 
              type="submit" 
              className="mt-2 w-full btn-primary py-3 flex items-center justify-center gap-2 text-[0.9375rem] disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none"
              disabled={isLoading || !username || !password}
            >
              {isLoading ? (
                <div className="h-5 w-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              ) : (
                <>
                  {isLogin ? 'Sign in' : 'Create account'}
                  <ArrowRight size={16} />
                </>
              )}
            </button>
          </form>

          <div className="mt-8 text-center">
            <span className="text-sm text-text-muted">
              {isLogin ? "Don't have an account? " : "Already have an account? "}
            </span>
            <button 
              type="button"
              className="text-sm text-indigo-600 dark:text-indigo-400 font-semibold hover:text-indigo-500 transition-colors"
              onClick={() => { setIsLogin(!isLogin); setError(''); }}
            >
              {isLogin ? 'Create one' : 'Sign in'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
