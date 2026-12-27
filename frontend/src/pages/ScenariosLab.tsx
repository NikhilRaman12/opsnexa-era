import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BarChart3, ExternalLink, FlaskConical, GitPullRequest, Play, RefreshCw } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge } from '../components/Badges';

const SCENARIOS = [
  { id: 'a', title: 'Scenario A — Production API Failure', desc: 'Yield Analytics dashboard HTTP 500 with synthetic DB pool logs. Runs all 9 agents, creates demo Jira ticket, verifies ownership.' },
  { id: 'b', title: 'Scenario B — Incident Storm (20 Alerts)', desc: 'Generates 20 related API Gateway 502/503 alerts. Clusters under 1 parent incident and suppresses 19 duplicate tickets.' },
  { id: 'c', title: 'Scenario C — Stateful Recovery', desc: 'Interrupts pipeline after Agent 4, reloads persisted SHA-256 checkpoint, skips 4 completed agents, resumes 5–9.' },
  { id: 'd', title: 'Scenario D — Uncertain Ownership', desc: 'Incomplete CODEOWNERS metadata. Refuses arbitrary developer assignment, recommends resolver group, triggers human approval gate.' },
];

export const ScenariosLab: React.FC = () => {
  const [busy, setBusy] = useState('');
  const [lastResult, setLastResult] = useState<any>(null);
  const [benchmarks, setBenchmarks] = useState<any[]>([]);
  const [latestBm, setLatestBm] = useState<any>(null);
  const [gitlabData, setGitlabData] = useState<any>(null);
  const [gitlabIngest, setGitlabIngest] = useState<any>(null);
  const [gitlabErr, setGitlabErr] = useState('');
  const navigate = useNavigate();

  const loadBenchmarks = () => apiFetch('/benchmarks').then((r) => setBenchmarks(r.items || []));
  const loadGitlab = (preferLive = false) => {
    setGitlabErr('');
    return apiFetch(`/gitlab/issues?prefer_live=${preferLive}&limit=12`)
      .then(setGitlabData)
      .catch((e: any) => setGitlabErr(e.message));
  };
  useEffect(() => {
    loadBenchmarks();
    loadGitlab(false);
  }, []);

  const refreshGitlabLive = async () => {
    setBusy('gitlab-live');
    try {
      await loadGitlab(true);
    } finally {
      setBusy('');
    }
  };

  const ingestGitlab = async (selectedRef?: string) => {
    setBusy(selectedRef ? `gl:${selectedRef}` : 'gitlab-batch');
    setGitlabErr('');
    try {
      const res = await apiFetch('/gitlab/ingest', {
        method: 'POST',
        body: JSON.stringify(
          selectedRef
            ? { limit: 1, prefer_live: false, selected_refs: [selectedRef] }
            : { limit: 6, prefer_live: false }
        ),
      });
      setGitlabIngest(res);
    } catch (e: any) {
      setGitlabErr(e.message);
    } finally {
      setBusy('');
    }
  };

  const runScenario = async (id: string) => {
    setBusy(id);
    try {
      const res = await apiFetch(`/scenarios/${id}`, { method: 'POST' });
      setLastResult(res);
    } finally {
      setBusy('');
    }
  };

  const runBench = async () => {
    setBusy('benchmark');
    try {
      const res = await apiFetch('/benchmarks/run', { method: 'POST' });
      setLatestBm(res);
      await loadBenchmarks();
    } finally {
      setBusy('');
    }
  };

  const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Live Hackathon Demo Lab</div>
        <h1 className="mt-1 text-2xl font-bold text-white">Demonstration Scenarios & 60-Case Benchmark</h1>
        <p className="text-xs text-slate-400">Execute reproducible end-to-end flows and compute real accuracy metrics live — zero fabricated numbers.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {SCENARIOS.map((s) => (
          <div key={s.id} className="ops-card rounded-xl p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center gap-2 text-sm font-bold text-white">
                <FlaskConical className="h-4 w-4 text-cyan-400" /> {s.title}
              </div>
              <p className="mt-2 text-xs text-slate-400 leading-relaxed">{s.desc}</p>
            </div>
            <button
              onClick={() => runScenario(s.id)}
              disabled={!!busy}
              className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-500/15 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" /> {busy === s.id ? 'Executing live workflow...' : `Execute Scenario ${s.id.toUpperCase()}`}
            </button>
          </div>
        ))}
      </div>

      {lastResult && (
        <div className="ops-card rounded-xl p-5 border-emerald-500/35">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-bold text-emerald-300">Last Execution Result: {lastResult.scenario}</h3>
            {lastResult.incident_id && (
              <button onClick={() => navigate(`/incidents/${lastResult.incident_id}`)} className="rounded bg-cyan-500/20 border border-cyan-400/40 px-3 py-1 text-xs font-semibold text-cyan-200">
                Open Workspace →
              </button>
            )}
          </div>
          <pre className="mono text-[11px] bg-slate-950 rounded-lg p-3 text-slate-300 overflow-x-auto max-h-64">{JSON.stringify(lastResult, null, 2)}</pre>
        </div>
      )}

      {/* Real Open-Source GitLab Issues Section */}
      <div className="ops-card rounded-xl p-5 space-y-4 border-cyan-500/25">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <GitPullRequest className="h-5 w-5 text-cyan-400" /> Real-World Open-Source GitLab Issues
              </h2>
              {gitlabData?.mode && <ModeBadge mode={gitlabData.mode} />}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Authentic production bugs from public GitLab repos (<span className="mono">gitlab-runner</span>, <span className="mono">gitaly</span>, <span className="mono">gitlab-pages</span>, <span className="mono">fdroidserver</span>, <span className="mono">cli</span>) ingested idempotently as OpsNexa tickets for 9-agent triage.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            <button
              onClick={refreshGitlabLive}
              disabled={!!busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-cyan-500/40 disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" /> {busy === 'gitlab-live' ? 'Fetching live...' : 'Fetch Live GitLab.com'}
            </button>
            <button
              onClick={() => ingestGitlab()}
              disabled={!!busy || !gitlabData?.issues?.length}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950 hover:brightness-110 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" /> {busy === 'gitlab-batch' ? 'Triaging 6 issues...' : 'Import & Triage 6 Issues'}
            </button>
          </div>
        </div>

        {gitlabErr && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{gitlabErr}</div>}

        {gitlabIngest && (
          <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs space-y-2">
            <div className="font-semibold text-emerald-200">
              Processed {gitlabIngest.total_processed} real GitLab OSS issue(s) · {gitlabIngest.newly_ingested} newly triaged · {gitlabIngest.already_existed} deduplicated (idempotent)
            </div>
            <div className="flex flex-wrap gap-2">
              {(gitlabIngest.results || []).map((r: any) => (
                <button
                  key={r.incident_id}
                  onClick={() => navigate(`/incidents/${r.incident_id}`)}
                  className="rounded border border-cyan-400/40 bg-slate-950/70 px-2.5 py-1 text-[11px] mono text-cyan-200 hover:bg-cyan-500/20"
                >
                  {r.incident_key} ({r.gitlab_ref.split('/')[1]}) · {r.priority} →
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-3">GitLab Issue</th>
                <th className="py-2 pr-3">Title & Labels</th>
                <th className="py-2 pr-3">Mapped App</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(gitlabData?.issues || []).map((iss: any) => {
                const ref = `${iss.project}#${iss.iid}`;
                return (
                  <tr key={ref} className="align-top">
                    <td className="py-2.5 pr-3 mono text-[11px] whitespace-nowrap">
                      <a href={iss.web_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-cyan-300 hover:underline">
                        {iss.project.split('/')[1]}#{iss.iid} <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-white">{iss.title}</div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {(iss.labels || []).slice(0, 4).map((l: string) => (
                          <span key={l} className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] mono text-slate-300">{l}</span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3 text-[11px] text-slate-300 whitespace-nowrap">{iss.suggested_app}</td>
                    <td className="py-2.5 whitespace-nowrap">
                      <button
                        onClick={() => ingestGitlab(ref)}
                        disabled={!!busy}
                        className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
                      >
                        {busy === `gl:${ref}` ? 'Running...' : 'Import & Triage'}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Benchmark Section */}
      <div className="ops-card rounded-xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2"><BarChart3 className="h-5 w-5 text-cyan-400" /> 60-Case Automated Evaluation Suite</h2>
            <p className="text-xs text-slate-400">Runs 60 labeled synthetic incidents through the real LangGraph orchestrator (cleans temp rows afterward).</p>
          </div>
          <button
            onClick={runBench}
            disabled={!!busy}
            className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950 hover:brightness-110 disabled:opacity-50"
          >
            {busy === 'benchmark' ? 'Running 60 cases...' : 'Run 60-Case Benchmark Now'}
          </button>
        </div>

        {(latestBm || benchmarks[0]) && (() => {
          const b = latestBm || benchmarks[0];
          const metrics = [
            ['Classification Acc', pct(b.classification_accuracy)],
            ['Resolver Group Acc', pct(b.resolver_group_accuracy)],
            ['Duplicate Precision', pct(b.duplicate_precision)],
            ['Duplicate Recall', pct(b.duplicate_recall)],
            ['Priority Acc', pct(b.priority_accuracy)],
            ['Evidence Diag Rate', pct(b.evidence_diagnosis_rate)],
            ['Ticket Success Rate', pct(b.ticket_success_rate)],
            ['Recovery Success', pct(b.recovery_success_rate)],
            ['Human Review Rate', pct(b.human_review_rate)],
          ];
          return (
            <div>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                {metrics.map(([lbl, val]) => (
                  <div key={lbl} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                    <div className="text-[10px] text-slate-400">{lbl}</div>
                    <div className="mt-1 text-xl font-extrabold text-cyan-300 mono">{val}</div>
                  </div>
                ))}
              </div>
              <div className="mt-3 text-[11px] text-slate-400 mono">
                Run executed {b.total_cases} cases in {b.duration_ms}ms · engine: {b.engine_mode}
              </div>
            </div>
          );
        })()}
      </div>
    </div>
  );
};
