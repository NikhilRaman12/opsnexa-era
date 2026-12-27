import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  GitMerge,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiFetch } from '../api';
import type { DashboardData, IncidentSummary } from '../types';
import { SeverityBadge, StatusBadge } from '../components/Badges';
import { NewIncidentModal } from '../components/NewIncidentModal';

const SEV_COLORS: Record<string, string> = {
  Critical: '#f43f5e',
  High: '#f59e0b',
  Medium: '#38bdf8',
  Low: '#10b981',
};

export const CommandCentre: React.FC = () => {
  const [data, setData] = useState<DashboardData | null>(null);
  const [recent, setRecent] = useState<IncidentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [busyScenario, setBusyScenario] = useState<string | null>(null);
  const navigate = useNavigate();

  const load = async () => {
    try {
      const [d, inc] = await Promise.all([
        apiFetch<DashboardData>('/dashboard'),
        apiFetch<{ items: IncidentSummary[] }>('/incidents?limit=6'),
      ]);
      setData(d);
      setRecent(inc.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runQuickScenario = async (id: string) => {
    setBusyScenario(id);
    try {
      const res = await apiFetch(`/scenarios/${id}`, { method: 'POST' });
      await load();
      if (res.incident_id) navigate(`/incidents/${res.incident_id}`);
    } finally {
      setBusyScenario(null);
    }
  };

  const k = data?.kpis;
  const kpiCards = [
    { label: 'Total Incidents', value: k?.total_incidents ?? 0, icon: Activity, accent: 'text-cyan-400', sub: `${k?.active_clusters ?? 0} active clusters` },
    { label: 'Open Incidents', value: k?.open_incidents ?? 0, icon: AlertTriangle, accent: 'text-sky-400', sub: `${k?.duplicate_suppressed ?? 0} duplicates correlated` },
    { label: 'Critical (Active)', value: k?.critical_incidents ?? 0, icon: ShieldAlert, accent: 'text-rose-400', sub: `${k?.sla_breaches ?? 0} SLA breaches` },
    { label: 'Auto-Routed', value: k?.auto_routed_incidents ?? 0, icon: CheckCircle2, accent: 'text-emerald-400', sub: `${k?.total_tickets ?? 0} tickets tracked` },
    { label: 'Pending Approvals', value: k?.pending_approvals ?? 0, icon: GitMerge, accent: 'text-amber-400', sub: 'Human governance gate' },
    { label: 'Avg Triage Time', value: k ? `${k.avg_triage_time_seconds}s` : '0s', icon: Clock, accent: 'text-blue-400', sub: `${k?.total_checkpoints ?? 0} IRYS checkpoints` },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Executive Command Centre</div>
          <h1 className="mt-1 text-2xl sm:text-3xl font-extrabold tracking-tight text-white">OpsNexa Era</h1>
          <p className="mt-1 text-xs text-slate-400">Every signal finds its resolution — live metrics aggregated directly from database & stateful agent checkpoints.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => runQuickScenario('a')}
            disabled={!!busyScenario}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/35 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
          >
            <Zap className="h-3.5 w-3.5" /> {busyScenario === 'a' ? 'Running...' : 'Run Scenario A'}
          </button>
          <button
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950 hover:brightness-110 shadow-lg shadow-cyan-500/20"
          >
            <Plus className="h-4 w-4" /> Submit Incident
          </button>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
        {kpiCards.map(({ label, value, icon: Icon, accent, sub }) => (
          <div key={label} className="ops-card rounded-xl p-4 transition-all">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium text-slate-400">{label}</span>
              <Icon className={`h-4 w-4 ${accent}`} />
            </div>
            <div className="mt-2 text-2xl font-extrabold tracking-tight text-white mono">
              {loading ? '—' : value}
            </div>
            <div className="mt-1 text-[10px] text-slate-500">{sub}</div>
          </div>
        ))}
      </div>

      {/* Empty State Onboarding Banner */}
      {!loading && (k?.total_incidents ?? 0) === 0 && (
        <div className="ops-card rounded-xl p-6 border-cyan-400/30 bg-gradient-to-r from-cyan-950/30 to-blue-950/30">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-cyan-400" /> Clean Slate Ready for Live Demonstration
              </h2>
              <p className="mt-1 text-xs text-slate-300">
                No incidents have been ingested yet — zero fake dashboard numbers. Trigger any demonstration scenario or submit a live signal to populate real agent traces, clusters, tickets, and SHA-256 checkpoints.
              </p>
            </div>
            <div className="flex flex-wrap gap-2 shrink-0">
              {[['a', 'A: API Failure'], ['b', 'B: 20-Alert Storm'], ['c', 'C: Recovery'], ['d', 'D: Uncertain Owner']].map(([id, lbl]) => (
                <button
                  key={id}
                  disabled={!!busyScenario}
                  onClick={() => runQuickScenario(id)}
                  className="rounded-lg border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  {busyScenario === id ? 'Executing...' : lbl}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="ops-card rounded-xl p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-bold text-white">7-Day Incident & Correlation Trend</h3>
              <p className="text-[11px] text-slate-400">Source: live SQL aggregation over incident timestamps</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.trend_7d || []}>
                <defs>
                  <linearGradient id="totGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#22d3ee" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="critGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#f43f5e" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="date" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0a162d', border: '1px solid rgba(34,211,238,0.3)', borderRadius: 8, fontSize: 12 }} />
                <Area type="monotone" dataKey="total" name="Total" stroke="#22d3ee" fill="url(#totGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="correlated" name="Correlated" stroke="#3b82f6" fillOpacity={0} strokeWidth={2} strokeDasharray="4 4" />
                <Area type="monotone" dataKey="critical" name="Critical" stroke="#f43f5e" fill="url(#critGrad)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="ops-card rounded-xl p-5">
          <h3 className="text-sm font-bold text-white mb-1">Severity Distribution</h3>
          <p className="text-[11px] text-slate-400 mb-4">Active + historical incidents</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.by_severity || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0a162d', border: '1px solid rgba(34,211,238,0.3)', borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                  {(data?.by_severity || []).map((entry) => (
                    <Cell key={entry.name} fill={SEV_COLORS[entry.name] || '#38bdf8'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Application Health & Recent Incidents */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="ops-card rounded-xl p-5">
          <h3 className="text-sm font-bold text-white mb-3">Application Health</h3>
          <div className="space-y-2.5">
            {(data?.application_health || []).map((app) => (
              <div key={app.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2.5">
                <div>
                  <div className="text-xs font-semibold text-white">{app.name}</div>
                  <div className="text-[10px] text-slate-400">{app.tier} · {app.open_incidents} open / {app.critical_incidents} critical</div>
                </div>
                <StatusBadge status={app.health_status} />
              </div>
            ))}
          </div>
        </div>

        <div className="ops-card rounded-xl p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-white">Recent Signals & Investigations</h3>
            <button onClick={() => navigate('/incidents')} className="text-xs text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-1">
              View all <ArrowUpRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {recent.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">No incidents ingested yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Title</th>
                    <th className="py-2 pr-3">Application</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Ticket</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {recent.map((inc) => (
                    <tr key={inc.id} onClick={() => navigate(`/incidents/${inc.id}`)} className="cursor-pointer hover:bg-cyan-500/5 transition">
                      <td className="py-2.5 pr-3 mono text-cyan-300 font-medium whitespace-nowrap">{inc.incident_key}</td>
                      <td className="py-2.5 pr-3 text-slate-200 max-w-[260px] truncate">{inc.title}</td>
                      <td className="py-2.5 pr-3 text-slate-400 whitespace-nowrap">{inc.application_name}</td>
                      <td className="py-2.5 pr-3"><SeverityBadge severity={inc.severity} /></td>
                      <td className="py-2.5 pr-3"><StatusBadge status={inc.status} /></td>
                      <td className="py-2.5 mono text-[11px] text-slate-300 whitespace-nowrap">{inc.primary_ticket_key || (inc.is_duplicate ? 'Linked' : '—')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <NewIncidentModal open={modalOpen} onClose={() => setModalOpen(false)} onCreated={(id) => navigate(`/incidents/${id}`)} />
    </div>
  );
};
