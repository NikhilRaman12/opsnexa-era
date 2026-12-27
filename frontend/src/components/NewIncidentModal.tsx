import React, { useState } from 'react';
import { X, Zap } from 'lucide-react';
import { apiFetch } from '../api';

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (incidentId: string) => void;
}

export const NewIncidentModal: React.FC<Props> = ({ open, onClose, onCreated }) => {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [rawLogs, setRawLogs] = useState('');
  const [environment, setEnvironment] = useState('production');
  const [interruptAfter, setInterruptAfter] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!open) return null;

  const fillSample = () => {
    setTitle('Yield Analytics dashboard returning HTTP 500');
    setDescription('The Yield Analytics dashboard is not loading. The application returns HTTP 500 when accessing /src/api/dashboard/summary.');
    setRawLogs('ERROR [yield-analytics] sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 20 reached HTTP 500');
    setEnvironment('production');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      const res = await apiFetch('/incidents', {
        method: 'POST',
        body: JSON.stringify({
          title,
          description,
          raw_logs: rawLogs,
          environment,
          source: 'manual',
          auto_investigate: true,
          interrupt_after: interruptAfter || null,
        }),
      });
      setTitle('');
      setDescription('');
      setRawLogs('');
      setInterruptAfter('');
      onCreated(res.incident.id);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to submit incident');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="ops-card w-full max-w-2xl rounded-xl p-6 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Zap className="h-5 w-5 text-cyan-400" />
            <h2 className="text-lg font-bold text-white">Submit Production Signal / Incident</h2>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white"><X className="h-5 w-5" /></button>
        </div>

        <button type="button" onClick={fillSample} className="mb-4 rounded border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-xs text-cyan-300 hover:bg-cyan-500/20">
          Load Yield Analytics HTTP 500 Sample
        </button>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Incident Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              minLength={3}
              placeholder="e.g., Yield Analytics dashboard returning HTTP 500"
              className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
              minLength={5}
              rows={3}
              placeholder="Describe symptoms, affected users, and endpoint path..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Supplied Logs / Stack Trace (optional — redacted before IRYS checkpointing)</label>
            <textarea
              value={rawLogs}
              onChange={(e) => setRawLogs(e.target.value)}
              rows={4}
              placeholder="Paste synthetic logs or error traces here..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-xs mono text-slate-200 focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Environment</label>
              <select value={environment} onChange={(e) => setEnvironment(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white">
                <option value="production">production</option>
                <option value="staging">staging</option>
                <option value="development">development</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Optional Recovery Demo Interrupt</label>
              <select value={interruptAfter} onChange={(e) => setInterruptAfter(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-white">
                <option value="">Run all 9 agents continuously</option>
                <option value="classification_intelligence">Pause after Agent 2 (Classification)</option>
                <option value="knowledge_intelligence">Pause after Agent 4 (Knowledge)</option>
                <option value="priority_intelligence">Pause after Agent 6 (Priority)</option>
              </select>
            </div>
          </div>

          {error && <div className="text-xs text-rose-400">{error}</div>}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-slate-700 px-4 py-2 text-xs text-slate-300 hover:bg-slate-800">Cancel</button>
            <button disabled={submitting} type="submit" className="rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 px-4 py-2 text-xs font-semibold text-slate-950 hover:brightness-110 disabled:opacity-50">
              {submitting ? 'Running 9-Agent Pipeline...' : 'Ingest & Investigate'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
