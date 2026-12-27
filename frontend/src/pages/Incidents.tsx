import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, RefreshCw, Search } from 'lucide-react';
import { apiFetch } from '../api';
import type { IncidentSummary } from '../types';
import { SeverityBadge, StatusBadge } from '../components/Badges';
import { NewIncidentModal } from '../components/NewIncidentModal';

export const Incidents: React.FC = () => {
  const [items, setItems] = useState<IncidentSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [severity, setSeverity] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const navigate = useNavigate();

  const load = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set('search', search.trim());
      if (severity) qs.set('severity', severity);
      if (status) qs.set('status', status);
      const res = await apiFetch<{ total: number; items: IncidentSummary[] }>(`/incidents?${qs.toString()}`);
      setItems(res.items);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [severity, status]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Incident Management</div>
          <h1 className="mt-1 text-2xl font-bold text-white">Production Signals & Investigations</h1>
          <p className="text-xs text-slate-400">{total} total records returned from live database query.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-200 hover:border-cyan-400/40">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button onClick={() => setModalOpen(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950 hover:brightness-110">
            <Plus className="h-4 w-4" /> New Incident
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="ops-card rounded-xl p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
            placeholder="Search ID, title, error signature..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950/70 pl-9 pr-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
          />
        </div>
        <select value={severity} onChange={(e) => setSeverity(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-xs text-slate-200">
          <option value="">All Severities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-xs text-slate-200">
          <option value="">All Statuses</option>
          <option value="Open">Open</option>
          <option value="Investigating">Investigating</option>
          <option value="Interrupted">Interrupted</option>
          <option value="Pending Approval">Pending Approval</option>
          <option value="Ticketed">Ticketed</option>
          <option value="Resolved">Resolved</option>
        </select>
        <button onClick={load} className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25">
          Apply
        </button>
      </div>

      {/* Table */}
      <div className="ops-card rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/70 border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Key</th>
                <th className="px-4 py-3">Title & Category</th>
                <th className="px-4 py-3">App / Component</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Priority</th>
                <th className="px-4 py-3">Resolver Group</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading ? (
                <tr><td colSpan={8} className="px-4 py-10 text-center text-slate-400">Loading incidents...</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-10 text-center text-slate-500">No matching incidents found.</td></tr>
              ) : (
                items.map((inc) => (
                  <tr key={inc.id} onClick={() => navigate(`/incidents/${inc.id}`)} className="cursor-pointer hover:bg-cyan-500/5 transition">
                    <td className="px-4 py-3 mono text-cyan-300 font-semibold whitespace-nowrap">{inc.incident_key}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-100 max-w-[300px] truncate">{inc.title}</div>
                      <div className="text-[10px] text-slate-500">{inc.category || 'Unclassified'} · {inc.source}</div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="text-slate-200">{inc.application_name}</div>
                      <div className="text-[10px] text-slate-500">{inc.component_name || '—'}</div>
                    </td>
                    <td className="px-4 py-3"><SeverityBadge severity={inc.severity} /></td>
                    <td className="px-4 py-3 mono font-bold text-slate-200">{inc.priority}</td>
                    <td className="px-4 py-3 text-slate-300 whitespace-nowrap">
                      <div>{inc.resolver_group || 'Pending'}</div>
                      <div className="text-[10px] text-slate-500">{inc.assigned_developer_name || (inc.ownership_uncertain ? 'No arbitrary dev' : 'Team Queue')}</div>
                    </td>
                    <td className="px-4 py-3"><StatusBadge status={inc.status} /></td>
                    <td className="px-4 py-3 whitespace-nowrap space-x-1">
                      {inc.is_duplicate && <span className="rounded bg-purple-500/20 border border-purple-500/35 px-1.5 py-0.5 text-[10px] text-purple-300">CHILD</span>}
                      {inc.ownership_uncertain && <span className="rounded bg-amber-500/20 border border-amber-500/35 px-1.5 py-0.5 text-[10px] text-amber-300">UNCERTAIN</span>}
                      {inc.approval_status === 'Pending' && <span className="rounded bg-rose-500/20 border border-rose-500/35 px-1.5 py-0.5 text-[10px] text-rose-300">APPROVAL</span>}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <NewIncidentModal open={modalOpen} onClose={() => setModalOpen(false)} onCreated={(id) => navigate(`/incidents/${id}`)} />
    </div>
  );
};
