import { useState, useEffect, useCallback } from 'react'
import PropTypes from 'prop-types'
import { useInferenceStack } from '../context/InferenceStackContext'
import { InferenceStackBanner } from './settings/InferenceStackBanner'
import { StatusPill } from '../components/StatusPill'
import {
  chunkCountDisplay,
  localLlmStatSub,
  localLlmStatValue,
  refreshIconSpinClass,
  showApiOfflineBanner,
  showEmptyKnowledgeBanner,
  showStatusPill,
  sourceFileKey,
  vectorDbStatusLabel,
} from '../utils/ui-helpers'

function StatCard({ label, value, sub, ok }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5">
      <div className="flex items-start justify-between">
        <p className="text-xs text-slate-500 font-medium uppercase tracking-wide">{label}</p>
        {showStatusPill(ok) && <StatusPill ok={ok} />}
      </div>
      <p className="text-2xl font-bold text-slate-900 mt-2">{value ?? '—'}</p>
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

export default function Dashboard() {
  const { cfg: config } = useInferenceStack()
  const [health,  setHealth]  = useState(null)
  const [status,  setStatus]  = useState(null)
  const [loading, setLoading] = useState(true)
  const [error,   setError]   = useState(null)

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

  const apiOk  = health?.status === 'ok' || health?.status === 'degraded'
  const dbOk   = Boolean(health?.db_ready)
  const llmSet = Boolean(config?.LLM_PROVIDER && config?.LLM_MODEL)
  const chunkOk = dbOk && (status?.chunk_count ?? 0) > 0

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-800">System Status</h2>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          aria-label="Refresh system status"
          className="text-xs text-indigo-500 hover:text-indigo-700 disabled:opacity-40 flex items-center gap-1"
        >
          <svg className={`w-3.5 h-3.5 ${refreshIconSpinClass(loading)}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
          </svg>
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
        <StatCard label="Vector DB" value={vectorDbStatusLabel(health?.db_ready)} ok={dbOk} />
        <StatCard
          label="Knowledge Base"
          value={chunkCountDisplay(status?.chunk_count)}
          sub="chunks indexed"
          ok={chunkOk}
        />
        <StatCard
          label="Answer Generation"
          value={localLlmStatValue(llmSet, config?.LLM_PROVIDER, config?.LLM_MODEL)}
          sub={localLlmStatSub(llmSet)}
          ok={llmSet}
        />
      </div>

      {config && <InferenceStackBanner cfg={config} />}

      {status?.source_files?.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide mb-3">
            Indexed Documents ({status.source_files.length})
          </p>
          <ul className="space-y-1.5 max-h-64 overflow-y-auto">
            {status.source_files.map((src, index) => (
              <li key={sourceFileKey(src, index)} className="flex items-center gap-2 text-sm text-slate-700">
                <svg className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                {src}
              </li>
            ))}
          </ul>
        </div>
      )}

      {showApiOfflineBanner(loading, apiOk) && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-sm text-amber-800">
          <p className="font-semibold mb-1">API server is not running</p>
          <p className="text-xs">
            Run <code className="font-mono bg-amber-100 px-1 rounded">python app.py start</code>
            {' '}
            from the project root, then refresh.
          </p>
        </div>
      )}
      {showEmptyKnowledgeBanner(loading, apiOk, dbOk) && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 text-sm text-amber-800">
          <p className="font-semibold mb-1">Knowledge base is empty</p>
          <p className="text-xs">
            Open the <strong>Knowledge Base</strong>
            {' '}
            tab to upload files into staging, then click <strong>Ingest</strong>.
          </p>
        </div>
      )}
    </div>
  )
}
