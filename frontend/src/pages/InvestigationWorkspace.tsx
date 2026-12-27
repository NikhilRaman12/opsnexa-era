import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  GitBranch,
  Play,
  ShieldCheck,
  Terminal,
  Ticket,
  XCircle,
} from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge, SeverityBadge, StatusBadge } from '../components/Badges';

export const InvestigationWorkspace: React.FC = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState<'overview' | 'agents' | 'blackboard' | 'timeline'>('overview');
  const [verifyResult, setVerifyResult] = useState<any>(null);
  const [busy, setBusy] = useState('');
  const [approvalNotes, setApprovalNotes] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const load = async () => {
    if (!id) return;
    const res = await apiFetch(`/incidents/${id}`);
    setData(res);
  };

  useEffect(() => { load(); }, [id]);

  const handleResume = async () => {
    setBusy('resume');
    setErr('');
    setMsg('');
    try {
      const res = await apiFetch(`/incidents/${id}/resume`, { method: 'POST', body: JSON.stringify({}) });
      setMsg(`Restored checkpoint #${res.restored_from_checkpoint_seq} · Skipped ${res.skipped_completed_agents?.length || 0} completed agents · Executed ${res.executed_remaining_agents?.length || 0} remaining.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy('');
    }
  };

  const handleApproval = async (decision: 'approve' | 'reject') => {
    setBusy(decision);
    setErr('');
    setMsg('');
    try {
      await apiFetch(`/incidents/${id}/approval`, {
        method: 'POST',
        body: JSON.stringify({ decision, notes: approvalNotes }),
      });
      setMsg(`Decision '${decision}' recorded and workflow updated.`);
      await load();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy('');
    }
  };

  const handleVerify = async () => {
    setBusy('verify');
    try {
      const res = await apiFetch(`/irys/verify/${id}`);
      setVerifyResult(res);
    } finally {
      setBusy('');
    }
  };

  if (!data) {
    return <div className="py-16 text-center text-sm text-slate-400">Loading investigation workspace...</div>;
  }

  const inc = data.incident;
  const own = data.ownership_evidence || {};
  const kb = data.knowledge || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div>
          <button onClick={() => navigate('/incidents')} className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-cyan-300 mb-2">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Incidents
          </button>
          <div className="flex flex-wrap items-center gap-2">
            <span className="mono text-sm font-bold text-cyan-400">{inc.incident_key}</span>
            <SeverityBadge severity={inc.severity} />
            <span className="mono rounded bg-slate-800 px-2 py-0.5 text-xs font-bold text-white">{inc.priority}</span>
            <StatusBadge status={inc.status} />
            <ModeBadge mode={inc.execution_mode} />
          </div>
          <h1 className="mt-2 text-xl sm:text-2xl font-bold text-white">{inc.title}</h1>
          <p className="text-xs text-slate-400 mt-1">
            {inc.application_name} · {inc.component_name || 'Unresolved component'} · {inc.environment} · Signature: <span className="mono text-cyan-300">{inc.error_signature || '—'}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-2 shrink-0">
          {inc.workflow_status === 'Interrupted' && (
            <button onClick={handleResume} disabled={!!busy} className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-purple-500 to-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 hover:brightness-110">
              <Play className="h-3.5 w-3.5" /> {busy === 'resume' ? 'Resuming...' : 'Restore Checkpoint & Resume'}
            </button>
          )}
          <button onClick={handleVerify} disabled={!!busy} className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20">
            <ShieldCheck className="h-3.5 w-3.5" /> Verify Hash Chain
          </button>
        </div>
      </div>

      {msg && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">{msg}</div>}
      {err && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">{err}</div>}
      {verifyResult && (
        <div className={`rounded-lg border px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-2 ${verifyResult.blackboard_valid && verifyResult.checkpoint_chain_valid ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/40 bg-rose-500/10 text-rose-200'}`}>
          <div>
            <strong>SHA-256 Chain Verification:</strong> Blackboard {verifyResult.blackboard_valid ? 'VALID' : 'BROKEN'} ({verifyResult.blackboard_entries_checked} entries) · Checkpoints {verifyResult.checkpoint_chain_valid ? 'VALID' : 'BROKEN'} ({verifyResult.checkpoints_checked} snapshots) · Head: <span className="mono">{verifyResult.head_hash?.slice(0, 16)}...</span>
          </div>
          <ModeBadge mode={verifyResult.persistence_mode} />
        </div>
      )}

      {/* Human Approval Gate Banner */}
      {inc.approval_status === 'Pending' && (
        <div className="ops-card rounded-xl p-5 border-amber-400/50 bg-amber-950/20">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-sm font-bold text-amber-300">
                <AlertTriangle className="h-5 w-5" /> Human Approval Gate Active
              </div>
              <p className="mt-1 text-xs text-amber-100/90">{inc.approval_reason}</p>
              <p className="mt-1 text-[11px] text-slate-400">
                Recommended resolver group: <strong className="text-white">{inc.resolver_group || 'Triage Queue'}</strong> · Individual developer: <strong className="text-amber-300">Unassigned (evidence insufficient)</strong>
              </p>
            </div>
            <div className="flex flex-col gap-2 min-w-[260px]">
              <input
                value={approvalNotes}
                onChange={(e) => setApprovalNotes(e.target.value)}
                placeholder="Review notes (optional)"
                className="rounded-lg border border-amber-500/30 bg-slate-950/70 px-3 py-1.5 text-xs text-white"
              />
              <div className="flex gap-2">
                <button disabled={!!busy} onClick={() => handleApproval('approve')} className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-emerald-500 py-1.5 text-xs font-bold text-slate-950 hover:bg-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Create Ticket
                </button>
                <button disabled={!!busy} onClick={() => handleApproval('reject')} className="inline-flex items-center justify-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/25">
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-slate-800">
        {[
          ['overview', 'Investigation Overview'],
          ['agents', `9-Agent Trace (${data.executions.length})`],
          ['blackboard', `IRYS Blackboard (${data.blackboard_entries.length})`],
          ['timeline', `Audit Timeline (${data.events.length})`],
        ].map(([k, lbl]) => (
          <button
            key={k}
            onClick={() => setTab(k as any)}
            className={`px-4 py-2.5 text-xs font-semibold border-b-2 transition ${tab === k ? 'border-cyan-400 text-cyan-300' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-5">
            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-2">Original Signal & Supplied Logs</h3>
              <p className="text-xs text-slate-300 leading-relaxed">{inc.description}</p>
              <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950 p-3">
                <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-slate-400 mb-1.5">
                  <Terminal className="h-3.5 w-3.5 text-cyan-400" /> Supplied Logs {inc.logs_supplied ? '(analyzed verbatim)' : '(NONE SUPPLIED — no external infra claimed)'}
                </div>
                <pre className="mono text-[11px] text-slate-300 whitespace-pre-wrap overflow-x-auto">{inc.raw_logs || 'No raw log payload was attached to this incident report.'}</pre>
              </div>
            </div>

            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-2">Evidence-Backed Diagnosis</h3>
              <p className="text-xs text-cyan-100 leading-relaxed mb-3">{inc.diagnosis_summary || 'Pending diagnosis.'}</p>
              {(inc.root_cause_hypotheses || []).map((h: any, i: number) => (
                <div key={i} className="mb-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white">{h.hypothesis}</span>
                    <span className="mono text-[11px] text-cyan-300">{Math.round((h.confidence || 0) * 100)}% conf</span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{h.rationale}</p>
                  <div className="mt-1.5 text-[10px] mono text-slate-500">source: {h.evidence_source}</div>
                </div>
              ))}
              {(inc.recommended_steps || []).length > 0 && (
                <div className="mt-3">
                  <div className="text-[11px] font-semibold text-slate-300 mb-1.5">Recommended Investigation Steps</div>
                  <ul className="space-y-1 text-xs text-slate-300 list-disc pl-5">
                    {inc.recommended_steps.map((s: string, i: number) => <li key={i}>{s}</li>)}
                  </ul>
                </div>
              )}
            </div>

            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-3">Historical Knowledge & Runbook Matches</h3>
              <div className="space-y-2">
                {(kb.historical_matches || []).length === 0 ? (
                  <div className="text-xs text-slate-500">No historical matches recorded.</div>
                ) : (
                  (kb.historical_matches || []).map((m: any) => (
                    <div key={m.ref_code} className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-cyan-300 mono">{m.ref_code} · <span className="text-white font-sans">{m.title}</span></span>
                        <span className="mono text-[11px] text-emerald-300">sim {m.similarity_score}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400">{m.resolution}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          <div className="space-y-5">
            {/* Ownership Evidence */}
            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2"><GitBranch className="h-4 w-4 text-cyan-400" /> Ownership Evidence</h3>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between"><span className="text-slate-400">Resolver Group</span><span className="font-semibold text-white">{inc.resolver_group || 'Pending'}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Assigned Dev</span><span className={inc.assigned_developer_name ? 'text-emerald-300 font-semibold' : 'text-amber-300'}>{inc.assigned_developer_name || (inc.ownership_uncertain ? 'Unassigned (Uncertain)' : 'Team Queue')}</span></div>
                <div className="flex justify-between"><span className="text-slate-400">Confidence</span><span className="mono text-cyan-300">{inc.ownership_confidence != null ? `${Math.round(inc.ownership_confidence * 100)}%` : '—'}</span></div>
                {own.repository_url && (
                  <div className="pt-2 border-t border-slate-800 text-[11px]">
                    <div className="text-slate-400 mb-1">Repository</div>
                    <div className="mono text-cyan-300 break-all">{own.repository_url}</div>
                  </div>
                )}
                {(own.codeowners_evidence || []).length > 0 && (
                  <div className="pt-2 border-t border-slate-800">
                    <div className="text-[10px] text-slate-400 uppercase mb-1">CODEOWNERS Rule</div>
                    {own.codeowners_evidence.map((r: any, i: number) => (
                      <div key={i} className="mono text-[10px] bg-slate-950 p-2 rounded border border-slate-800 text-slate-300">{r.raw}</div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Ticket Card */}
            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2"><Ticket className="h-4 w-4 text-cyan-400" /> Linked Tickets</h3>
              {data.tickets.length === 0 ? (
                <div className="text-xs text-slate-400">
                  {inc.is_duplicate && data.parent_incident
                    ? `Duplicate suppressed — linked to parent ${data.parent_incident.incident_key}.`
                    : 'No ticket created yet (awaiting approval or execution).'}
                </div>
              ) : (
                data.tickets.map((t: any) => (
                  <div key={t.id} className="rounded-lg border border-cyan-500/25 bg-slate-950/60 p-3 space-y-1.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="mono font-bold text-cyan-300">{t.ticket_key}</span>
                      <StatusBadge status={t.status} />
                    </div>
                    <div className="text-slate-300">{t.resolver_group}</div>
                    <ModeBadge mode={t.provider} />
                  </div>
                ))
              )}
            </div>

            {/* Cluster Card */}
            {(data.cluster || data.parent_incident || data.child_incidents.length > 0) && (
              <div className="ops-card rounded-xl p-5">
                <h3 className="text-sm font-bold text-white mb-2">Correlation Cluster</h3>
                {data.cluster && (
                  <div className="text-xs space-y-1 mb-2">
                    <div className="mono text-purple-300 font-bold">{data.cluster.cluster_key}</div>
                    <div className="text-slate-400">{data.cluster.member_count} correlated incidents</div>
                  </div>
                )}
                {data.parent_incident && (
                  <button onClick={() => navigate(`/incidents/${data.parent_incident.id}`)} className="text-xs text-cyan-300 hover:underline">
                    Parent: {data.parent_incident.incident_key}
                  </button>
                )}
                {data.child_incidents.length > 0 && (
                  <div className="mt-2 space-y-1">
                    <div className="text-[10px] text-slate-400 uppercase">Child Incidents ({data.child_incidents.length})</div>
                    <div className="max-h-36 overflow-y-auto space-y-1">
                      {data.child_incidents.map((c: any) => (
                        <button key={c.id} onClick={() => navigate(`/incidents/${c.id}`)} className="block w-full text-left rounded bg-slate-950/60 px-2 py-1 text-[11px] mono text-slate-300 hover:text-cyan-300">
                          {c.incident_key}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'agents' && (
        <div className="space-y-3">
          {data.executions.map((e: any) => (
            <div key={e.id} className="ops-card rounded-xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <span className="mono text-xs font-bold text-cyan-400">#{e.agent_order}</span>
                  <span className="text-sm font-bold text-white">{e.agent_name}</span>
                  <StatusBadge status={e.status} />
                  <ModeBadge mode={e.engine_mode} />
                </div>
                <div className="flex items-center gap-4 mono text-[11px] text-slate-400">
                  <span>conf: <strong className="text-cyan-300">{e.confidence != null ? `${Math.round(e.confidence * 100)}%` : '—'}</strong></span>
                  <span>dur: {e.duration_ms}ms</span>
                  <span>retries: {e.retries}</span>
                </div>
              </div>
              <pre className="mt-3 rounded-lg bg-slate-950 p-3 mono text-[11px] text-slate-300 overflow-x-auto max-h-48">
                {JSON.stringify(e.output_snapshot, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}

      {tab === 'blackboard' && (
        <div className="space-y-3">
          {data.blackboard_entries.map((b: any) => (
            <div key={b.id} className="ops-card rounded-xl p-4 border-l-4 border-l-cyan-500/60">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="mono text-xs font-bold text-cyan-400">SEQ #{b.sequence_num}</span>
                  <span className="rounded bg-blue-500/15 border border-blue-400/30 px-2 py-0.5 text-[10px] font-semibold text-blue-200 uppercase">{b.entry_type}</span>
                  <span className="text-xs text-slate-300">{b.source_agent}</span>
                </div>
                <ModeBadge mode={b.persistence_mode} />
              </div>
              <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-2 mono text-[10px] text-slate-400">
                <div>hash: <span className="text-emerald-300">{b.content_hash.slice(0, 28)}...</span></div>
                <div>prev: <span className="text-slate-300">{b.prev_hash.slice(0, 28)}...</span></div>
              </div>
              {b.sanitization_applied?.length > 0 && (
                <div className="mt-1.5 text-[10px] text-amber-300">Redaction gate applied: {b.sanitization_applied.join(', ')}</div>
              )}
              <pre className="mt-2 rounded bg-slate-950 p-2.5 mono text-[10px] text-slate-300 overflow-x-auto max-h-40">
                {JSON.stringify(b.payload, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}

      {tab === 'timeline' && (
        <div className="ops-card rounded-xl p-5 space-y-3">
          {data.events.map((ev: any) => (
            <div key={ev.id} className="flex items-start gap-3 border-b border-slate-800/70 pb-3 last:border-0">
              <div className="mt-1 h-2 w-2 rounded-full bg-cyan-400 shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{ev.event_type.replace(/_/g, ' ')}</span>
                  <span className="mono text-[10px] text-slate-500">{new Date(ev.created_at).toLocaleString()}</span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">{ev.summary}</p>
                <div className="text-[10px] text-cyan-400/80 mt-0.5">actor: {ev.actor}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
