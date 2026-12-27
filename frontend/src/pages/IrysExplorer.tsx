import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge, StatusBadge } from '../components/Badges';

export const IrysExplorer: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [verifyMsg, setVerifyMsg] = useState<any>(null);
  const navigate = useNavigate();

  const load = async () => {
    const res = await apiFetch('/irys/state');
    setData(res);
  };

  useEffect(() => { load(); }, []);

  const verifyIncident = async (incidentId: string) => {
    const res = await apiFetch(`/irys/verify/${incidentId}`);
    setVerifyMsg(res);
  };

  if (!data) return <div className="py-12 text-center text-sm text-slate-400">Loading IRYS Stateful Blackboard...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">IRYS State Explorer</div>
          <h1 className="mt-1 text-2xl font-bold text-white">Stateful Blackboard, Checkpoints & Provenance</h1>
          <p className="text-xs text-slate-400">Append-only, typed, SHA-256 hash-chained workflow state with secret-redaction gate.</p>
        </div>
        <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-200">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Honest adapter banner */}
      <div className="ops-card rounded-xl p-5 border-cyan-500/30">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 max-w-3xl">
            <div className="flex items-center gap-2 text-sm font-bold text-white">
              <ShieldCheck className="h-5 w-5 text-cyan-400" /> Adapter Transparency Status
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">{data.adapter_status?.note}</p>
          </div>
          <ModeBadge mode={data.adapter_status?.mode || 'local_blackboard_verifiable'} />
        </div>
        <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-3 mono text-xs">
          <div className="rounded-lg bg-slate-950/70 p-3 border border-slate-800"><div className="text-[10px] text-slate-500">BLACKBOARD ENTRIES</div><div className="text-xl font-bold text-cyan-300">{data.total_blackboard_entries}</div></div>
          <div className="rounded-lg bg-slate-950/70 p-3 border border-slate-800"><div className="text-[10px] text-slate-500">CHECKPOINTS</div><div className="text-xl font-bold text-white">{data.total_checkpoints}</div></div>
          <div className="rounded-lg bg-slate-950/70 p-3 border border-slate-800"><div className="text-[10px] text-slate-500">RECOVERY EVENTS</div><div className="text-xl font-bold text-purple-300">{data.total_recovery_events}</div></div>
          <div className="rounded-lg bg-slate-950/70 p-3 border border-slate-800"><div className="text-[10px] text-slate-500">LIVE ON-CHAIN TXS</div><div className="text-xl font-bold text-amber-300">{data.live_irys_anchored_checkpoints}</div></div>
        </div>
      </div>

      {verifyMsg && (() => {
        const isValid = Boolean(verifyMsg.blackboard_valid && verifyMsg.checkpoint_chain_valid);
        return (
          <div className={`rounded-lg border px-4 py-3 text-xs flex items-center gap-2 ${isValid ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/50 bg-rose-500/10 text-rose-200'}`}>
            {isValid ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}
            <span>
              Verified chain for incident: Blackboard <strong>{verifyMsg.blackboard_valid ? 'VALID' : 'TAMPERED / INVALID'}</strong> ({verifyMsg.blackboard_entries_checked} entries), Checkpoints <strong>{verifyMsg.checkpoint_chain_valid ? 'VALID' : 'TAMPERED / INVALID'}</strong> ({verifyMsg.checkpoints_checked} snapshots). Head <span className="mono">{verifyMsg.head_hash?.slice(0, 20)}...</span>
            </span>
          </div>
        );
      })()}

      {/* Checkpoints */}
      <div className="ops-card rounded-xl p-5">
        <h3 className="text-sm font-bold text-white mb-3">Workflow Checkpoints (Recent)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-3">Incident</th>
                <th className="py-2 pr-3">Seq</th>
                <th className="py-2 pr-3">Last Agent</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">SHA-256 Hash</th>
                <th className="py-2 pr-3">Restores</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 mono text-[11px]">
              {data.checkpoints.length === 0 ? (
                <tr><td colSpan={7} className="py-6 text-center text-slate-500 font-sans">No checkpoints yet.</td></tr>
              ) : (
                data.checkpoints.slice(0, 25).map((cp: any) => (
                  <tr key={cp.id}>
                    <td className="py-2 pr-3"><button onClick={() => navigate(`/incidents/${cp.incident_id}`)} className="text-cyan-300 hover:underline">{cp.incident_key}</button></td>
                    <td className="py-2 pr-3 text-slate-300">#{cp.sequence_num}</td>
                    <td className="py-2 pr-3 text-white">{cp.last_completed_agent}</td>
                    <td className="py-2 pr-3 font-sans"><StatusBadge status={cp.workflow_status} /></td>
                    <td className="py-2 pr-3 text-emerald-300">{cp.content_hash.slice(0, 16)}...</td>
                    <td className="py-2 pr-3 text-purple-300">{cp.restored_count}</td>
                    <td className="py-2"><button onClick={() => verifyIncident(cp.incident_id)} className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-sans text-cyan-200 hover:bg-cyan-500/20">Verify Chain</button></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Blackboard entries */}
      <div className="ops-card rounded-xl p-5">
        <h3 className="text-sm font-bold text-white mb-3">Blackboard Provenance Log (Recent)</h3>
        <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
          {data.blackboard_entries.slice(0, 30).map((e: any) => (
            <div key={e.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 mono">
                  <span className="text-cyan-300 font-bold">{e.incident_key}</span>
                  <span className="text-slate-500">seq #{e.sequence_num}</span>
                  <span className="rounded bg-blue-500/15 px-1.5 py-0.5 text-[10px] text-blue-200 uppercase">{e.entry_type}</span>
                  <span className="text-slate-300">{e.source_agent}</span>
                </div>
                <span className="mono text-[10px] text-emerald-300">{e.content_hash.slice(0, 18)}...</span>
              </div>
              {e.payload?.summary && <div className="mt-1 text-[11px] text-slate-400">{e.payload.summary}</div>}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
