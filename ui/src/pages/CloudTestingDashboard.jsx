import { useState, useEffect, useCallback } from 'react'
import { useInferenceStack } from '../context/InferenceStackContext'
import { cloudStackLabel, activeIndexHint } from './settings/inference-stack'

function StatusPill({ ok }) {
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${
      ok ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'
    }`}>
      <span className={`w-1.5 h-1.5 rounded-full ${ok ? 'bg-green-500' : 'bg-red-500'}`} />
      {ok ? 'Ready' : 'Not ready'}
    </span>
  )
}

function StatCard({ label, value, sub, ok }) {
  return (
    <div className="bg-white border border-sky-200 rounded-xl p-5">
      <div className="flex items-start justify-between">
        <p className="text-xs text-slate-500 font-medium uppercase tracking-wide">{label}</p>
        {ok !== undefined && <StatusPill ok={ok} />}
      </div>
      <p className="text-lg font-bold text-slate-900 mt-2">{value ?? '—'}</p>
      {sub && <p className="text-xs text-slate-400 mt-0.5">{sub}</p>}
    </div>
  )
}

export default function CloudTestingDashboard({ onNavigate }) {
  const { cfg } = useInferenceStack()
  const [health, setHealth] = useState(null)
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [h, s] = await Promise.all([
        fetch('/api/health').then(r => r.json()),
        fetch('/api/status').then(r => r.json()).catch(() => null),
      ])
      setHealth(h)
      setStatus(s)
    } catch {
      setError('Cannot reach API. Make sure the server is running: python app.py start')
    }
    setLoading(false)
  }, [])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    const id = setInterval(load, 30_000)
    return () => clearInterval(id)
  }, [load])

  const apiOk = health?.status === 'ok' || health?.status === 'degraded'
  const dbOk = Boolean(health?.db_ready)
  const llmSet = Boolean(cfg?.LLM_PROVIDER && cfg?.LLM_MODEL)
  const stackLabel = cloudStackLabel(cfg)
  const indexHint = activeIndexHint(cfg)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-sky-900">Cloud testing console</h2>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="text-xs text-sky-600 hover:text-sky-800 disabled:opacity-40 flex items-center gap-1"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 gap-4">
        <StatCard label="API Server" value={health?.status ?? 'offline'} ok={apiOk} />
        <StatCard label="Cloud index" value={dbOk ? 'ready' : 'not ready'} ok={dbOk} sub={indexHint} />
        <StatCard
          label="Chunks (active index)"
          value={status?.chunk_count != null ? status.chunk_count.toLocaleString() : '—'}
          sub="re-ingest after stack switch"
          ok={dbOk && (status?.chunk_count ?? 0) > 0}
        />
        <StatCard
          label="Answer generation"
          value={llmSet ? `${cfg.LLM_PROVIDER} / ${cfg.LLM_MODEL}` : 'Retrieval only'}
          sub={llmSet ? 'Cloud LLM configured' : 'Set provider in Settings'}
          ok={llmSet}
        />
      </div>

      <div className="bg-sky-50 border border-sky-200 rounded-xl px-5 py-4">
        <p className="text-xs font-medium text-sky-800 uppercase tracking-wide">Active stack</p>
        <p className="text-sm font-semibold text-sky-950 mt-1">{stackLabel}</p>
        <p className="text-[11px] font-mono text-sky-700 mt-2">{indexHint}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onNavigate('search')}
          className="px-4 py-2 bg-sky-600 text-white text-sm font-medium rounded-lg hover:bg-sky-700"
        >
          Run search test
        </button>
        <button
          type="button"
          onClick={() => onNavigate('benchmark')}
          className="px-4 py-2 bg-white border border-sky-300 text-sky-800 text-sm font-medium rounded-lg hover:bg-sky-50"
        >
          Open benchmark
        </button>
        <button
          type="button"
          onClick={() => onNavigate('settings')}
          className="px-4 py-2 bg-white border border-sky-300 text-sky-800 text-sm font-medium rounded-lg hover:bg-sky-50"
        >
          Cloud settings
        </button>
      </div>

      {!loading && !apiOk && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-sm text-amber-800">
          <p className="font-semibold mb-1">API server is not running</p>
          <p className="text-xs">
            Run <code className="font-mono bg-amber-100 px-1 rounded">python app.py start</code> from the project root.
          </p>
        </div>
      )}
    </div>
  )
}
