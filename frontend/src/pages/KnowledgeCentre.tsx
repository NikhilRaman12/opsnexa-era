import React, { useEffect, useState } from 'react';
import { BookOpen, Search } from 'lucide-react';
import { apiFetch } from '../api';

export const KnowledgeCentre: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [query, setQuery] = useState('Yield Analytics HTTP 500 connection pool');
  const [searchResults, setSearchResults] = useState<any[] | null>(null);

  useEffect(() => { apiFetch('/knowledge').then(setData); }, []);

  const runSearch = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const res = await apiFetch('/knowledge/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: 6 }),
    });
    setSearchResults(res.results);
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-400">Knowledge Centre</div>
        <h1 className="mt-1 text-2xl font-bold text-white">Historical Incidents, Runbooks & Semantic Search</h1>
        <p className="text-xs text-slate-400">TF-IDF + cosine similarity retrieval powering Agent 4 (Knowledge Intelligence).</p>
      </div>

      <form onSubmit={runSearch} className="ops-card rounded-xl p-4 flex gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search historical errors, runbooks, stack traces..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950/70 pl-9 pr-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
          />
        </div>
        <button type="submit" className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-bold text-slate-950">
          Semantic Search
        </button>
      </form>

      {searchResults && (
        <div className="ops-card rounded-xl p-5">
          <h3 className="text-sm font-bold text-white mb-3">Search Matches ({searchResults.length}) · tfidf_cosine_similarity</h3>
          <div className="space-y-2.5">
            {searchResults.map((r) => (
              <div key={r.ref_code} className="rounded-lg border border-cyan-500/25 bg-slate-950/60 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <span className="mono text-cyan-300 font-bold">{r.ref_code}</span> · <span className="text-white font-semibold">{r.title}</span>
                  </div>
                  <span className="mono text-emerald-300 font-bold">score {r.similarity_score}</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-300">{r.resolution}</p>
                {r.matched_terms?.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {r.matched_terms.map((t: string) => <span key={t} className="rounded bg-slate-800 px-1.5 py-0.5 mono text-[10px] text-cyan-200">{t}</span>)}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {data && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="ops-card rounded-xl p-5 space-y-3">
            <h3 className="text-sm font-bold text-white flex items-center gap-2"><BookOpen className="h-4 w-4 text-cyan-400" /> Operational Runbooks ({data.runbooks.length})</h3>
            {data.runbooks.map((r: any) => (
              <div key={r.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="mono text-cyan-300 font-bold">{r.code}</span>
                  <span className="text-[10px] text-slate-400">{r.application_name}</span>
                </div>
                <div className="font-semibold text-white mt-0.5">{r.title}</div>
                <p className="text-[11px] text-slate-400 mt-1">{r.summary}</p>
                <ol className="mt-2 list-decimal pl-4 space-y-0.5 text-[11px] text-slate-300">
                  {r.steps.map((s: string, i: number) => <li key={i}>{s}</li>)}
                </ol>
              </div>
            ))}
          </div>

          <div className="ops-card rounded-xl p-5 space-y-3">
            <h3 className="text-sm font-bold text-white">Historical Incidents & Known Errors ({data.documents.length})</h3>
            <div className="space-y-2.5 max-h-[680px] overflow-y-auto pr-1">
              {data.documents.map((d: any) => (
                <div key={d.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="mono text-cyan-300 font-bold">{d.ref_code}</span>
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300 uppercase">{d.doc_type.replace('_', ' ')}</span>
                  </div>
                  <div className="font-semibold text-white mt-0.5">{d.title}</div>
                  <p className="text-[11px] text-slate-400 mt-1">{d.content}</p>
                  <div className="mt-1.5 text-[11px] text-emerald-300"><strong>Resolution:</strong> {d.resolution}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
