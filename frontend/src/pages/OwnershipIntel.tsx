import React, { useEffect, useState } from 'react';
import { GitBranch, Users } from 'lucide-react';
import { apiFetch } from '../api';
import { ModeBadge } from '../components/Badges';

export const OwnershipIntel: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [selectedApp, setSelectedApp] = useState<string>('');

  useEffect(() => {
    apiFetch('/ownership').then((res) => {
      setData(res);
      if (res.applications?.[0]) setSelectedApp(res.applications[0].slug);
    });
  }, []);

  if (!data) return <div className="py-12 text-center text-sm text-slate-400">Loading ownership registry...</div>;
  const active = data.applications.find((a: any) => a.slug === selectedApp) || data.applications[0];

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Ownership Intelligence</div>
        <h1 className="mt-1 text-2xl font-bold text-white">Applications, Repositories & CODEOWNERS</h1>
        <p className="text-xs text-slate-400">Evidence-based mapping from production components to verified resolver teams and developers.</p>
      </div>

      {/* App switcher */}
      <div className="flex flex-wrap gap-2">
        {data.applications.map((a: any) => (
          <button
            key={a.id}
            onClick={() => setSelectedApp(a.slug)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold border transition ${selectedApp === a.slug ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200' : 'border-slate-700 bg-slate-900/60 text-slate-300 hover:border-cyan-500/40'}`}
          >
            {a.name}
          </button>
        ))}
      </div>

      {active && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 ops-card rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-lg font-bold text-white">{active.name}</h2>
                <p className="text-xs text-slate-400">{active.description}</p>
                <div className="mt-1 mono text-[11px] text-cyan-300 flex items-center gap-1.5">
                  <GitBranch className="h-3.5 w-3.5" /> {active.repository_url}
                </div>
              </div>
              <ModeBadge mode={active.codeowners_mode} />
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Component</th>
                    <th className="py-2 pr-3">Path</th>
                    <th className="py-2 pr-3">Resolver Group</th>
                    <th className="py-2 pr-3">Primary Dev</th>
                    <th className="py-2">Confidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {active.components.map((c: any) => (
                    <tr key={c.id}>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-white">{c.name}</div>
                        <div className="text-[10px] text-slate-500">{c.domain} · {c.runtime}</div>
                      </td>
                      <td className="py-2.5 pr-3 mono text-[11px] text-cyan-300">{c.path_pattern}</td>
                      <td className="py-2.5 pr-3 text-slate-300">{c.ownership.resolver_group || <span className="text-amber-300">Unmapped</span>}</td>
                      <td className="py-2.5 pr-3 text-slate-300">{c.ownership.primary_developer || <span className="text-amber-300">Incomplete</span>}</td>
                      <td className="py-2.5 mono">
                        <span className={c.ownership.is_verified ? 'text-emerald-300' : 'text-amber-300'}>
                          {Math.round(c.ownership.confidence * 100)}% {c.ownership.is_verified ? '✓' : '⚠'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="space-y-4">
            <div className="ops-card rounded-xl p-5">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-sm font-bold text-white">CODEOWNERS File</h3>
                <span className="text-[10px] text-amber-300">{active.codeowners_is_simulated ? 'Synthetic demo' : 'Live GitHub'}</span>
              </div>
              <pre className="mono text-[10px] rounded-lg bg-slate-950 p-3 text-slate-300 overflow-x-auto whitespace-pre-wrap">{active.codeowners_raw}</pre>
            </div>
            <div className="ops-card rounded-xl p-5">
              <h3 className="text-sm font-bold text-white mb-2">Recent Commits</h3>
              <div className="space-y-2">
                {active.recent_commits.map((cm: any) => (
                  <div key={cm.sha} className="rounded bg-slate-950/60 p-2.5 text-xs">
                    <div className="text-slate-200">{cm.message}</div>
                    <div className="mono text-[10px] text-slate-500 mt-1">{cm.sha} · @{cm.author} {cm.pr || ''}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Teams */}
      <div className="ops-card rounded-xl p-5">
        <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2"><Users className="h-4 w-4 text-cyan-400" /> Engineering Resolver Teams ({data.teams.length})</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {data.teams.map((t: any) => (
            <div key={t.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="font-bold text-white">{t.name}</div>
              <div className="text-cyan-300 text-[11px]">{t.resolver_group}</div>
              <div className="mt-1.5 text-[10px] text-slate-400">{t.member_count} engineers · {t.slack_channel} · Rotation: {t.on_call_rotation}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
