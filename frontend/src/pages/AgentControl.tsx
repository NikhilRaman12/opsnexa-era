import React, { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle2, Cpu, RefreshCw } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge, StatusBadge } from '../components/Badges';

export const AgentControl: React.FC = () => {
  const [agents, setAgents] = useState<any[]>([]);
  const [recent, setRecent] = useState<any[]>([]);

  const load = async () => {
    const res = await apiFetch('/agents');
    setAgents(res.agents);
    setRecent(res.recent_executions);
  };

  useEffect(() => { load(); }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Agent Control Centre</div>
          <h1 className="mt-1 text-2xl font-bold text-white">9-Agent Stateful LangGraph Orchestrator</h1>
          <p className="text-xs text-slate-400">Every agent exchanges typed state and checkpoints verified outputs to the IRYS Stateful Blackboard.</p>
        </div>
        <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-200 hover:border-cyan-400/40">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Pipeline flow bar */}
      <div className="ops-card rounded-xl p-4 overflow-x-auto">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-3">Execution Dependency Graph</div>
        <div className="flex items-center gap-2 min-w-max">
          {agents.map((a, idx) => (
            <React.Fragment key={a.name}>
              <div className="rounded-lg border border-cyan-500/25 bg-slate-950/70 px-3 py-2 text-center min-w-[110px]">
                <div className="mono text-[10px] text-cyan-400">#{a.order}</div>
                <div className="text-[11px] font-semibold text-white truncate">{a.display_name.replace(' Intelligence', '')}</div>
              </div>
              {idx < agents.length - 1 && <ArrowRight className="h-3.5 w-3.5 text-slate-600 shrink-0" />}
            </React.Fragment>
          ))}
        </div>
      </div>

      {/* 9 Agent cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {agents.map((a) => (
          <div key={a.name} className="ops-card rounded-xl p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/15 border border-cyan-400/30 text-cyan-300">
                    <Cpu className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-[10px] mono text-cyan-400">AGENT {a.order}</div>
                    <h3 className="text-sm font-bold text-white leading-tight">{a.display_name}</h3>
                  </div>
                </div>
                <StatusBadge status={a.current_status} />
              </div>
              <p className="mt-3 text-xs text-slate-400">{a.short_role}</p>
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800/80 space-y-2">
              <div className="grid grid-cols-3 gap-2 text-center mono text-[11px]">
                <div className="rounded bg-slate-950/60 p-1.5">
                  <div className="text-[9px] text-slate-500">DONE</div>
                  <div className="font-bold text-emerald-300">{a.completed_count}</div>
                </div>
                <div className="rounded bg-slate-950/60 p-1.5">
                  <div className="text-[9px] text-slate-500">AVG CONF</div>
                  <div className="font-bold text-cyan-300">{a.avg_confidence != null ? `${Math.round(a.avg_confidence * 100)}%` : '—'}</div>
                </div>
                <div className="rounded bg-slate-950/60 p-1.5">
                  <div className="text-[9px] text-slate-500">RETRIES</div>
                  <div className="font-bold text-amber-300">{a.total_retries}</div>
                </div>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[10px] text-slate-500">Autonomy: <strong className="text-slate-300">{a.autonomy}</strong></span>
                <ModeBadge mode={a.last_engine_mode} />
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Recent execution timeline */}
      <div className="ops-card rounded-xl p-5">
        <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-cyan-400" /> Recent Agent Executions
        </h3>
        {recent.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">No executions recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Agent</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Confidence</th>
                  <th className="py-2 pr-3">Duration</th>
                  <th className="py-2 pr-3">Retries</th>
                  <th className="py-2">Engine Mode</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 mono text-[11px]">
                {recent.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 text-slate-200">{r.agent_name}</td>
                    <td className="py-2 pr-3"><StatusBadge status={r.status} /></td>
                    <td className="py-2 pr-3 text-cyan-300">{r.confidence != null ? `${Math.round(r.confidence * 100)}%` : '—'}</td>
                    <td className="py-2 pr-3 text-slate-400">{r.duration_ms != null ? `${r.duration_ms}ms` : '—'}</td>
                    <td className="py-2 pr-3 text-amber-300">{r.retries}</td>
                    <td className="py-2"><ModeBadge mode={r.engine_mode} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
