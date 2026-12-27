import React from 'react';

export const SeverityBadge: React.FC<{ severity?: string }> = ({ severity = 'Medium' }) => {
  const styles: Record<string, string> = {
    Critical: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    High: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    Medium: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
    Low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${styles[severity] || styles.Medium}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${severity === 'Critical' ? 'bg-rose-400 animate-pulse' : severity === 'High' ? 'bg-amber-400' : severity === 'Medium' ? 'bg-sky-400' : 'bg-emerald-400'}`} />
      {severity}
    </span>
  );
};

export const StatusBadge: React.FC<{ status?: string }> = ({ status = 'Open' }) => {
  const styles: Record<string, string> = {
    Completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    Healthy: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    Resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    Closed: 'bg-slate-500/20 text-slate-300 border-slate-500/35',
    Ticketed: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/35',
    Investigating: 'bg-blue-500/15 text-blue-300 border-blue-500/35',
    Running: 'bg-blue-500/15 text-blue-300 border-blue-500/35',
    'In Progress': 'bg-blue-500/15 text-blue-300 border-blue-500/35',
    'Pending Approval': 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    Awaiting_Approval: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    Pending: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
    Interrupted: 'bg-purple-500/15 text-purple-300 border-purple-500/40',
    Escalated: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    Degraded: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    Critical: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    Failed: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    Open: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
    Idle: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
  };
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${styles[status] || styles.Open}`}>
      {status.replace(/_/g, ' ')}
    </span>
  );
};

export const ModeBadge: React.FC<{ mode: string }> = ({ mode }) => {
  const isLive = mode === 'live' || mode === 'live_gemini' || mode.startsWith('live_');
  const isLocalVerifiable = mode === 'local_blackboard_verifiable';
  const isUntested = mode === 'not_configured_untested';
  const cls = isLive
    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
    : isLocalVerifiable
    ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
    : isUntested
    ? 'bg-slate-500/20 text-slate-400 border-slate-500/35'
    : 'bg-amber-500/15 text-amber-300 border-amber-500/35';
  const label = isLocalVerifiable
    ? 'LOCAL VERIFIABLE BLACKBOARD'
    : mode === 'live_gitlab_api'
    ? 'LIVE GITLAB API V4'
    : mode === 'cached_oss_snapshot'
    ? 'REAL OSS SNAPSHOT'
    : mode === 'demo_mode' || mode === 'demo_jira'
    ? 'SIMULATED · DEMO MODE'
    : mode === 'deterministic_engine' || mode === 'deterministic_fallback'
    ? 'DETERMINISTIC ENGINE'
    : isUntested
    ? 'INTERFACE ONLY · UNTESTED'
    : mode.toUpperCase();
  return <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold tracking-wider mono ${cls}`}>{label}</span>;
};
