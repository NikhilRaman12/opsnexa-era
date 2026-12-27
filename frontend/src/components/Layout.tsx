import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Cpu,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  Ticket,
  X,
} from 'lucide-react';
import { apiFetch, setStoredAuth } from '../api';
import type { UserInfo } from '../types';

const NAV_ITEMS = [
  { to: '/', label: 'Command Centre', icon: LayoutDashboard },
  { to: '/incidents', label: 'Incidents', icon: AlertTriangle },
  { to: '/agents', label: 'Agent Control', icon: Cpu },
  { to: '/ownership', label: 'Ownership Intel', icon: GitBranch },
  { to: '/tickets', label: 'Tickets & SLA', icon: Ticket },
  { to: '/irys', label: 'IRYS State Explorer', icon: ShieldCheck },
  { to: '/knowledge', label: 'Knowledge Centre', icon: BookOpen },
  { to: '/lab', label: 'Scenarios & Eval', icon: FlaskConical },
  { to: '/settings', label: 'Integrations', icon: Settings },
];

interface Props {
  children: React.ReactNode;
  user: UserInfo | null;
  onAuthChange: (u: UserInfo | null) => void;
  health: any;
}

export const Layout: React.FC<Props> = ({ children, user, onAuthChange, health }) => {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [email, setEmail] = useState('admin@opsnexa.local');
  const [password, setPassword] = useState('Admin@1234');
  const [loginErr, setLoginErr] = useState('');
  const navigate = useNavigate();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginErr('');
    try {
      const res = await apiFetch('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      setStoredAuth(res.access_token, res.user);
      onAuthChange(res.user);
      setLoginOpen(false);
    } catch (err: any) {
      setLoginErr(err.message || 'Login failed');
    }
  };

  const handleLogout = () => {
    setStoredAuth(null, null);
    onAuthChange(null);
  };

  return (
    <div className="flex min-h-screen bg-[#050b18] text-slate-100">
      {/* Sidebar */}
      <aside className={`fixed inset-y-0 left-0 z-40 w-64 transform border-r border-cyan-500/15 bg-[#071022]/95 backdrop-blur-xl transition-transform duration-200 lg:static lg:translate-x-0 ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center justify-between border-b border-cyan-500/15 px-5">
          <button onClick={() => navigate('/')} className="flex items-center gap-2.5 text-left">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-400 to-blue-600 shadow-lg shadow-cyan-500/25">
              <Activity className="h-5 w-5 text-slate-950" strokeWidth={2.5} />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">OpsNexa Era</div>
              <div className="text-[10px] font-medium tracking-wider text-cyan-400/90 uppercase">Operations Intel</div>
            </div>
          </button>
          <button className="lg:hidden text-slate-400 hover:text-white" onClick={() => setSidebarOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1 p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium transition-all ${
                  isActive
                    ? 'bg-gradient-to-r from-cyan-500/20 to-blue-600/15 text-cyan-300 border border-cyan-400/30 shadow-sm'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100 border border-transparent'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto border-t border-cyan-500/15 p-4 text-[11px] text-slate-400">
          <div className="rounded-lg border border-cyan-500/15 bg-slate-900/60 p-3">
            <div className="flex items-center gap-2 font-semibold text-cyan-300">
              <span className={`h-2 w-2 rounded-full ${health?.status === 'healthy' ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              System Status
            </div>
            <div className="mt-2 space-y-1 mono text-[10px]">
              <div className="flex justify-between"><span>DB</span><span className="text-slate-200">{health?.database_dialect || '...'}</span></div>
              <div className="flex justify-between"><span>IRYS</span><span className="text-cyan-300">{health?.irys_mode?.startsWith('live') ? 'live' : 'local-chain'}</span></div>
              <div className="flex justify-between"><span>LLM</span><span className="text-amber-300">{health?.gemini_mode === 'live_gemini' ? 'gemini-live' : 'deterministic'}</span></div>
              <div className="flex justify-between"><span>Jira/GH</span><span className="text-amber-300">{health?.jira_mode === 'live' ? 'live' : 'demo_mode'}</span></div>
            </div>
          </div>
          <p className="mt-3 text-center text-[10px] text-slate-500 italic">Every signal finds its resolution.</p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-cyan-500/15 bg-[#060f20]/90 px-4 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-3">
            <button className="lg:hidden text-slate-300 hover:text-white" onClick={() => setSidebarOpen(true)}>
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
              <span className="rounded bg-cyan-500/10 border border-cyan-400/25 px-2 py-0.5 font-semibold text-cyan-300">IRYS Hackathon</span>
              <span className="text-slate-500">|</span>
              <span>Stateful 9-Agent Operations Platform</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {user ? (
              <div className="flex items-center gap-3">
                <div className="text-right hidden sm:block">
                  <div className="text-xs font-semibold text-slate-100">{user.full_name}</div>
                  <div className="text-[10px] text-cyan-400">{user.role}</div>
                </div>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-rose-500/40 hover:text-rose-300 transition"
                >
                  <LogOut className="h-3.5 w-3.5" /> Sign out
                </button>
              </div>
            ) : (
              <button
                onClick={() => setLoginOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 transition"
              >
                <LogIn className="h-3.5 w-3.5" /> Sign in (RBAC)
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>

      {/* Login Modal */}
      {loginOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="ops-card w-full max-w-md rounded-xl p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-bold text-white">Sign in to OpsNexa Era</h2>
              <button onClick={() => setLoginOpen(false)} className="text-slate-400 hover:text-white"><X className="h-5 w-5" /></button>
            </div>
            <p className="text-xs text-slate-400 mb-4">
              Authenticate to enforce RBAC for approvals & SLA configuration. Synthetic demo accounts:
            </p>
            <div className="mb-4 grid grid-cols-2 gap-1.5 text-[10px]">
              {[
                ['admin@opsnexa.local', 'Admin@1234', 'Administrator'],
                ['manager@opsnexa.local', 'Manager@1234', 'Ops Manager'],
                ['engineer@opsnexa.local', 'Engineer@1234', 'Ops Engineer'],
                ['reporter@opsnexa.local', 'Reporter@1234', 'Reporter'],
              ].map(([em, pw, lbl]) => (
                <button
                  key={em}
                  type="button"
                  onClick={() => { setEmail(em); setPassword(pw); }}
                  className="rounded border border-slate-700 bg-slate-900/70 px-2 py-1 text-left text-slate-300 hover:border-cyan-400/50 hover:text-cyan-200"
                >
                  {lbl}
                </button>
              ))}
            </div>
            <form onSubmit={handleLogin} className="space-y-3">
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="Email"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                placeholder="Password"
                className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
              />
              {loginErr && <div className="text-xs text-rose-400">{loginErr}</div>}
              <button type="submit" className="w-full rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 py-2 text-sm font-semibold text-slate-950 hover:brightness-110">
                Sign in
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
