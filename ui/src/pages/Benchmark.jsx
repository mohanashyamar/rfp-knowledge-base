import { useMemo, useState } from 'react'
import {
  benchmarkEffectiveMaxResults,
  benchmarkEffectiveVariants,
  benchmarkProgressLabel,
  benchmarkRunButtonLabel,
  benchmarkStatusBadgeClass,
  computeBenchmarkSummary,
  downloadFile,
  formatMs,
} from '../utils/ui-helpers'

const PROFILE_PRESETS = {
  fast: {
    label: 'Fast',
    description: 'Lowest latency, minimal expansion',
    maxResults: 3,
    queryVariants: [],
  },
  balanced: {
    label: 'Balanced',
    description: 'Moderate expansion and result depth',
    maxResults: 5,
    queryVariants: ['policy details', 'compliance requirements'],
  },
  quality: {
    label: 'Quality',
    description: 'Highest recall oriented expansion',
    maxResults: 8,
    queryVariants: [
      'company policy details',
      'compliance certification requirement',
      'technical specification details',
      'previous rfp answer context',
    ],
  },
  custom: {
    label: 'Custom',
    description: 'Use manual settings below',
    maxResults: 5,
    queryVariants: [],
  },
}

function toCsv(rows) {
  const header = [
    'profile',
    'query',
    'run_index',
    'status',
    'total_ms',
    'retrieval_ms',
    'rerank_ms',
    'top_score',
    'used_rescue',
    'generate_enabled',
    'generate_elapsed_ms',
    'error',
  ]
  const lines = [header.join(',')]
  for (const row of rows) {
    const values = [
      row.profile,
      row.query,
      row.runIndex,
      row.status,
      row.totalMs,
      row.retrievalMs,
      row.rerankMs,
      row.topScore,
      row.usedRescue,
      row.generateEnabled,
      row.generateElapsedMs,
      row.error || '',
    ].map((value) => `"${String(value ?? '').replaceAll('"', '""')}"`)
    lines.push(values.join(','))
  }
  return lines.join('\n')
}

function createBenchmarkRow({ profile, query, runIndex, includeGenerate }) {
  return {
    profile,
    query,
    runIndex,
    status: 'error',
    totalMs: 0,
    retrievalMs: 0,
    rerankMs: 0,
    topScore: 0,
    usedRescue: false,
    generateEnabled: includeGenerate,
    generateElapsedMs: 0,
    error: '',
  }
}

async function fetchConfigSnapshot() {
  try {
    const configResp = await fetch('/api/config')
    if (configResp.ok) {
      return await configResp.json()
    }
  } catch {
    // Config snapshot is optional for benchmark.
  }
  return {}
}

function applySearchResponse(row, searchResp, searchBody) {
  if (searchResp.ok) {
    row.status = searchBody.status || 'unknown'
    row.totalMs = Number(searchBody?.metadata?.total_ms || 0)
    row.retrievalMs = Number(searchBody?.metadata?.retrieval_ms || 0)
    row.rerankMs = Number(searchBody?.metadata?.rerank_ms || 0)
    row.topScore = Number(searchBody?.metadata?.top_score || 0)
    row.usedRescue = Boolean(searchBody?.metadata?.used_rescue)
    return
  }
  row.error = searchBody.detail || `Search failed (${searchResp.status})`
}

async function runGenerateTiming(row, query, effectiveMaxResults) {
  const generateStart = performance.now()
  const generateResp = await fetch('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: query,
      max_results: effectiveMaxResults,
    }),
  })
  row.generateElapsedMs = performance.now() - generateStart
  if (generateResp.ok || row.error) {
    return
  }
  const generateBody = await generateResp.json().catch(() => ({}))
  row.error = generateBody.detail || `Generate failed (${generateResp.status})`
}

async function runSingleBenchmarkQuery({
  profile,
  query,
  runIndex,
  includeGenerate,
  effectiveMaxResults,
  effectiveVariants,
}) {
  const row = createBenchmarkRow({ profile, query, runIndex, includeGenerate })
  try {
    const searchResp = await fetch('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        max_results: effectiveMaxResults,
        query_variants: effectiveVariants,
      }),
    })
    const searchBody = await searchResp.json().catch(() => ({}))
    applySearchResponse(row, searchResp, searchBody)
    if (includeGenerate) {
      await runGenerateTiming(row, query, effectiveMaxResults)
    }
  } catch (err) {
    row.error = String(err)
  }
  return row
}

export default function Benchmark() {
  const [profile, setProfile] = useState('balanced')
  const [queriesText, setQueriesText] = useState(
    'offshore operations partner capabilities\nsecurity and compliance certifications'
  )
  const [customMaxResults, setCustomMaxResults] = useState(5)
  const [runCount, setRunCount] = useState(1)
  const [includeGenerate, setIncludeGenerate] = useState(false)
  const [running, setRunning] = useState(false)
  const [progress, setProgress] = useState({ current: 0, total: 0 })
  const [rows, setRows] = useState([])
  const [meta, setMeta] = useState(null)
  const [error, setError] = useState('')

  const parsedQueries = useMemo(
    () => queriesText.split('\n').map((line) => line.trim()).filter(Boolean),
    [queriesText]
  )

  const activePreset = PROFILE_PRESETS[profile]
  const isCustomProfile = profile === 'custom'
  const effectiveMaxResults = benchmarkEffectiveMaxResults(
    profile,
    customMaxResults,
    activePreset.maxResults
  )
  const effectiveVariants = benchmarkEffectiveVariants(profile, activePreset.queryVariants)
  const summary = useMemo(() => computeBenchmarkSummary(rows), [rows])
  const hasResults = rows.length > 0
  const canExport = hasResults && running === false

  const runBenchmark = async () => {
    if (parsedQueries.length === 0) {
      setError('Enter at least one query (one per line).')
      return
    }
    setRunning(true)
    setError('')
    setRows([])
    const startedAt = new Date().toISOString()
    const totalRuns = parsedQueries.length * runCount
    setProgress({ current: 0, total: totalRuns })
    try {
      const configSnapshot = await fetchConfigSnapshot()
      const allRows = []
      let completed = 0
      for (let runIndex = 1; runIndex <= runCount; runIndex += 1) {
        for (const query of parsedQueries) {
          const row = await runSingleBenchmarkQuery({
            profile,
            query,
            runIndex,
            includeGenerate,
            effectiveMaxResults,
            effectiveVariants,
          })
          allRows.push(row)
          completed += 1
          setProgress({ current: completed, total: totalRuns })
          setRows([...allRows])
        }
      }
      setMeta({
        startedAt,
        completedAt: new Date().toISOString(),
        profile,
        runCount,
        maxResults: effectiveMaxResults,
        queryVariants: effectiveVariants,
        includeGenerate,
        configSnapshot,
      })
    } catch (err) {
      setError(String(err))
    }
    setRunning(false)
  }

  const exportJson = () => {
    const payload = {
      meta,
      summary,
      rows,
    }
    downloadFile(
      `benchmark-${Date.now()}.json`,
      JSON.stringify(payload, null, 2),
      'application/json'
    )
  }

  const exportCsv = () => {
    downloadFile(`benchmark-${Date.now()}.csv`, toCsv(rows), 'text/csv')
  }

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="benchmark-profile" className="text-xs font-medium text-slate-700 block mb-1">
              Profile
            </label>
            <select
              id="benchmark-profile"
              value={profile}
              onChange={(event) => setProfile(event.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {Object.entries(PROFILE_PRESETS).map(([value, preset]) => (
                <option key={value} value={value}>
                  {preset.label}
                </option>
              ))}
            </select>
            <p className="text-xs text-slate-400 mt-1">{activePreset.description}</p>
          </div>
          <div>
            <label htmlFor="benchmark-run-count" className="text-xs font-medium text-slate-700 block mb-1">
              Run Count
            </label>
            <input
              id="benchmark-run-count"
              type="number"
              min="1"
              max="10"
              value={runCount}
              onChange={(event) => setRunCount(Math.max(1, Number(event.target.value) || 1))}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="benchmark-max-results" className="text-xs font-medium text-slate-700 block mb-1">
              Max Results
            </label>
            <input
              id="benchmark-max-results"
              type="number"
              min="1"
              max="20"
              disabled={isCustomProfile === false}
              value={effectiveMaxResults}
              onChange={(event) => setCustomMaxResults(Math.max(1, Number(event.target.value) || 1))}
              className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-slate-100 disabled:text-slate-400"
            />
            {isCustomProfile ? null : (
              <p className="text-xs text-slate-400 mt-1">Preset-controlled for selected profile.</p>
            )}
          </div>
          <div className="flex items-end">
            <label htmlFor="benchmark-include-generate" className="inline-flex items-center gap-2 text-sm text-slate-700">
              <input
                id="benchmark-include-generate"
                type="checkbox"
                checked={includeGenerate}
                onChange={(event) => setIncludeGenerate(event.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span>Include generate timing</span>
            </label>
          </div>
        </div>

        <div>
          <label htmlFor="benchmark-queries" className="text-xs font-medium text-slate-700 block mb-1">
            Queries (one per line)
          </label>
          <textarea
            id="benchmark-queries"
            rows={5}
            value={queriesText}
            onChange={(event) => setQueriesText(event.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:bg-white"
          />
          <p className="text-xs text-slate-400 mt-1">{parsedQueries.length} query(ies) detected</p>
        </div>

        <div className="flex items-center justify-between">
          <div className="text-xs text-slate-500">
            {benchmarkProgressLabel(running, progress)}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={exportJson}
              disabled={canExport === false}
              aria-label="Export benchmark results as JSON"
              className="px-3 py-2 text-xs bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 disabled:opacity-40"
            >
              Export JSON
            </button>
            <button
              type="button"
              onClick={exportCsv}
              disabled={canExport === false}
              aria-label="Export benchmark results as CSV"
              className="px-3 py-2 text-xs bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 disabled:opacity-40"
            >
              Export CSV
            </button>
            <button
              type="button"
              onClick={runBenchmark}
              disabled={running}
              aria-label="Run benchmark"
              className="px-4 py-2 text-xs bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-40"
            >
              {benchmarkRunButtonLabel(running)}
            </button>
          </div>
        </div>
      </div>

      {error ? (
        <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {summary ? (
        <div className="grid grid-cols-3 gap-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs text-slate-500">Success Ratio</p>
            <p className="text-xl font-semibold text-slate-900">
              {summary.successRatio.toFixed(1)}%
            </p>
            <p className="text-xs text-slate-400">
              {summary.successCount}
              {' / '}
              {summary.count}
              {' successful'}
            </p>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs text-slate-500">Latency</p>
            <p className="text-sm text-slate-900">Avg: {formatMs(summary.avgTotalMs)}</p>
            <p className="text-sm text-slate-900">P50: {formatMs(summary.p50TotalMs)}</p>
            <p className="text-sm text-slate-900">P95: {formatMs(summary.p95TotalMs)}</p>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs text-slate-500">Quality Signal</p>
            <p className="text-sm text-slate-900">Avg rerank: {formatMs(summary.avgRerankMs)}</p>
            <p className="text-sm text-slate-900">Avg top score: {summary.avgTopScore.toFixed(4)}</p>
          </div>
        </div>
      ) : null}

      {hasResults ? (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-100">
            <p className="text-sm font-semibold text-slate-800">Benchmark Results</p>
            {meta ? (
              <p className="text-xs text-slate-400">
                {'Started '}
                {meta.startedAt}
                {' · Profile '}
                {meta.profile}
                {' · Runs '}
                {meta.runCount}
              </p>
            ) : null}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-slate-500 text-xs uppercase">
                <tr>
                  <th className="text-left px-3 py-2">Profile</th>
                  <th className="text-left px-3 py-2">Run</th>
                  <th className="text-left px-3 py-2">Query</th>
                  <th className="text-left px-3 py-2">Status</th>
                  <th className="text-right px-3 py-2">Total</th>
                  <th className="text-right px-3 py-2">Retrieval</th>
                  <th className="text-right px-3 py-2">Rerank</th>
                  <th className="text-right px-3 py-2">Top Score</th>
                  <th className="text-right px-3 py-2">Generate</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr key={`${row.profile}-${row.runIndex}-${row.query}-${index}`} className="border-t border-slate-100">
                    <td className="px-3 py-2">{row.profile}</td>
                    <td className="px-3 py-2">{row.runIndex}</td>
                    <td className="px-3 py-2 max-w-[360px] truncate">{row.query}</td>
                    <td className="px-3 py-2">
                      <span className={`text-xs px-2 py-1 rounded ${benchmarkStatusBadgeClass(row.status)}`}>
                        {row.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">{formatMs(row.totalMs)}</td>
                    <td className="px-3 py-2 text-right">{formatMs(row.retrievalMs)}</td>
                    <td className="px-3 py-2 text-right">{formatMs(row.rerankMs)}</td>
                    <td className="px-3 py-2 text-right">{Number(row.topScore || 0).toFixed(4)}</td>
                    <td className="px-3 py-2 text-right">{formatMs(row.generateElapsedMs)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  )
}
