import { useState, useEffect, useCallback } from 'react'
import PropTypes from 'prop-types'
import { useInferenceStack } from '../context/InferenceStackContext'
import { cloudStackLabel, activeIndexHint } from './settings/inference-stack'
import { StatusPill } from '../components/StatusPill'
import {
  chunkCountDisplay,
  cloudLlmStatSub,
  cloudLlmStatValue,
  showApiOfflineBanner,
  showStatusPill,
  vectorDbStatusLabel,
} from '../utils/ui-helpers'

function StatCard({ label, value, sub, ok }) {
  return (
    <div className="bg-white border border-sky-200 rounded-xl p-5">
      <div className="flex items-start justify-between">
        <p className="text-xs text-slate-500 font-medium uppercase tracking-wide">{label}</p>
        {showStatusPill(ok) && <StatusPill ok={ok} />}
      </div>
      <p className="text-lg font-bold text-slate-900 mt-2">{value ?? '—'}</p>
      {sub && <p className="text-xs text-slate-400 mt-0.5">{sub}</p>}
    </div>
  )
}

StatCard.propTypes = {
  label: PropTypes.string.isRequired,
  value: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  sub: PropTypes.string,
  ok: PropTypes.bool,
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
  const chunkOk = dbOk && (status?.chunk_count ?? 0) > 0

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-sky-900">Cloud testing console</h2>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          aria-label="Refresh cloud testing status"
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
        <StatCard label="Cloud index" value={vectorDbStatusLabel(dbOk)} ok={dbOk} sub={indexHint} />
        <StatCard
          label="Chunks (active index)"
          value={chunkCountDisplay(status?.chunk_count)}
          sub="re-ingest after stack switch"
          ok={chunkOk}
        />
        <StatCard
          label="Answer generation"
          value={cloudLlmStatValue(llmSet, cfg?.LLM_PROVIDER, cfg?.LLM_MODEL)}
          sub={cloudLlmStatSub(llmSet)}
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

      {showApiOfflineBanner(loading, apiOk) && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-sm text-amber-800">
          <p className="font-semibold mb-1">API server is not running</p>
          <p className="text-xs">
            Run <code className="font-mono bg-amber-100 px-1 rounded">python app.py start</code>
            {' '}
            from the project root.
          </p>
        </div>
      )}
    </div>
  )
}

CloudTestingDashboard.propTypes = {
  onNavigate: PropTypes.func.isRequired,
}
