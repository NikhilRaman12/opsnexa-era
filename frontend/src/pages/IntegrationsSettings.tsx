import React, { useEffect, useState } from 'react';
import { Settings, Shield } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge } from '../components/Badges';

export const IntegrationsSettings: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [audit, setAudit] = useState<any[]>([]);

  useEffect(() => {
    apiFetch('/integrations').then(setData);
    apiFetch('/audit?limit=25').then((r) => setAudit(r.items || []));
  }, []);

  if (!data) return <div className="py-12 text-center text-sm text-slate-400">Loading integration status...</div>;

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Integrations & Governance</div>
        <h1 className="mt-1 text-2xl font-bold text-white">Connected Providers, SLA Policies & Audit Trail</h1>
        <p className="text-xs text-slate-400">Live adapters vs explicit demo_mode fallbacks — never conflated or misrepresented.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {data.integrations.map((intg: any) => (
          <div key={intg.provider} className="ops-card rounded-xl p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-bold text-white">{intg.display_name}</h3>
                <Settings className="h-4 w-4 text-slate-500 shrink-0" />
              </div>
              <div className="mt-2"><ModeBadge mode={intg.mode} /></div>
              <div className="mt-3 text-[11px] mono text-slate-400 break-all">{intg.endpoint_url || 'Not configured'}</div>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-800 text-[10px] text-slate-400 space-y-1">
              {Object.entries(intg.config_metadata || {}).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2">
                  <span className="text-slate-500">{k}</span>
                  <span className="text-slate-200 mono text-right truncate max-w-[160px]">{String(v)}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="ops-card rounded-xl p-5">
          <h3 className="text-sm font-bold text-white mb-3">SLA Policies</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Priority</th>
                  <th className="py-2 pr-3">Response</th>
                  <th className="py-2 pr-3">Resolution</th>
                  <th className="py-2">Escalation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 mono text-[11px]">
                {data.sla_policies.map((s: any) => (
                  <tr key={s.priority}>
                    <td className="py-2.5 pr-3 font-bold text-cyan-300">{s.priority} <span className="font-sans font-normal text-slate-400">{s.name}</span></td>
                    <td className="py-2.5 pr-3 text-slate-200">{s.response_minutes}m</td>
                    <td className="py-2.5 pr-3 text-slate-200">{s.resolution_minutes}m</td>
                    <td className="py-2.5 text-slate-300">{s.escalation_minutes}m {s.auto_escalate ? '(auto)' : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="ops-card rounded-xl p-5">
          <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2"><Shield className="h-4 w-4 text-cyan-400" /> Security Audit Log (Recent)</h3>
          <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
            {audit.length === 0 ? (
              <div className="text-xs text-slate-500">No audit records yet.</div>
            ) : (
              audit.map((a) => (
                <div key={a.id} className="rounded bg-slate-950/60 px-3 py-2 text-[11px] flex justify-between gap-2">
                  <div>
                    <span className="mono text-cyan-300 font-semibold">{a.action}</span>
                    <span className="text-slate-400"> · {a.actor_email} ({a.actor_role})</span>
                  </div>
                  <span className="mono text-[10px] text-slate-500 whitespace-nowrap">{new Date(a.created_at).toLocaleTimeString()}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
