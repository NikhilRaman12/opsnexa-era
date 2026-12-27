import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge, StatusBadge } from '../components/Badges';

export const Tickets: React.FC = () => {
  const [items, setItems] = useState<any[]>([]);
  const [busyId, setBusyId] = useState('');
  const navigate = useNavigate();

  const load = async () => {
    const res = await apiFetch('/tickets');
    setItems(res.items);
  };

  useEffect(() => { load(); }, []);

  const updateStatus = async (id: string, status: string) => {
    setBusyId(id);
    try {
      await apiFetch(`/tickets/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status, comment: `Updated via OpsNexa Era console` }),
      });
      await load();
    } finally {
      setBusyId('');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Ticket Management</div>
          <h1 className="mt-1 text-2xl font-bold text-white">Actionable Tickets, SLA & Escalations</h1>
          <p className="text-xs text-slate-400">Deduplicated ticket execution with explicit live Jira vs simulated demo_mode labeling.</p>
        </div>
        <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-200">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      <div className="ops-card rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/70 border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Ticket ID</th>
                <th className="px-4 py-3">Incident</th>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Priority</th>
                <th className="px-4 py-3">Team / Dev</th>
                <th className="px-4 py-3">Provider</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {items.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-10 text-center text-slate-500">No tickets created yet. Run Scenario A or submit an incident.</td></tr>
              ) : (
                items.map((t) => (
                  <tr key={t.id} className="hover:bg-cyan-500/5">
                    <td className="px-4 py-3 mono font-bold text-cyan-300 whitespace-nowrap">{t.ticket_key}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <button onClick={() => navigate(`/incidents/${t.incident_id}`)} className="mono text-sky-400 hover:underline">{t.incident_key}</button>
                    </td>
                    <td className="px-4 py-3 text-slate-200 max-w-[260px] truncate">{t.title}</td>
                    <td className="px-4 py-3 mono font-bold text-white">{t.priority}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="text-slate-200">{t.resolver_group}</div>
                      <div className="text-[10px] text-slate-500">{t.assigned_developer_name || 'Team Queue'}</div>
                    </td>
                    <td className="px-4 py-3"><ModeBadge mode={t.provider} /></td>
                    <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <select
                        disabled={busyId === t.id}
                        value={t.status}
                        onChange={(e) => updateStatus(t.id, e.target.value)}
                        className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-200"
                      >
                        <option>Open</option>
                        <option>In Progress</option>
                        <option>Escalated</option>
                        <option>Resolved</option>
                        <option>Closed</option>
                      </select>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
