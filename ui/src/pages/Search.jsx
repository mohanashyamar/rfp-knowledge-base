import { useState } from 'react'
import PropTypes from 'prop-types'
import { openSettingsRetrieval } from './settings/settings-navigation'
import {
  hasSearchCompleted,
  lowConfidenceCandidatesLabel,
  scoreBadgeColorClass,
  searchDocumentPreview,
  searchExpandToggleLabel,
  searchResultKey,
  searchResultsHeading,
  showExpandEllipsis,
  showResultPage,
  sourceFileKey,
} from '../utils/ui-helpers'

const searchResultPropType = PropTypes.shape({
  document: PropTypes.string,
  source: PropTypes.string,
  page: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  rerank_score: PropTypes.number,
  doc_type: PropTypes.string,
})

function ScoreBadge({ score, label }) {
  if (score == null) return null
  const pct = Math.round(score * 1000) / 10
  const color = scoreBadgeColorClass(pct)
  return (
    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${color}`}>
      {label}{' '}{pct}%
    </span>
  )
}

ScoreBadge.propTypes = {
  score: PropTypes.number,
  label: PropTypes.string.isRequired,
}

function ResultCard({ result, index }) {
  const [expanded, setExpanded] = useState(false)
  const preview = result.document?.slice(0, 240)
  const hasMore = (result.document?.length ?? 0) > 240

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-xs font-medium text-slate-400 flex-shrink-0">#{index + 1}</span>
          <span className="text-sm font-medium text-slate-800 truncate">{result.source}</span>
          {showResultPage(result.page) && (
            <span className="text-xs text-slate-400 flex-shrink-0">
              {'p. '}
              {result.page}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5 flex-shrink-0">
          <ScoreBadge score={result.rerank_score} label="relevance" />
          {result.doc_type && (
            <span className="text-xs bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded font-mono uppercase">
              {result.doc_type}
            </span>
          )}
        </div>
      </div>
      <p className="text-sm text-slate-600 mt-2 leading-relaxed">
        {searchDocumentPreview(expanded, result.document, preview)}
        {showExpandEllipsis(expanded, hasMore) && '…'}
      </p>
      {hasMore && (
        <button
          type="button"
          onClick={() => setExpanded(value => !value)}
          className="text-xs text-indigo-500 hover:underline mt-1"
        >
          {searchExpandToggleLabel(expanded)}
        </button>
      )}
    </div>
  )
}

ResultCard.propTypes = {
  result: searchResultPropType.isRequired,
  index: PropTypes.number.isRequired,
}

export default function Search() {
  const [query,        setQuery]        = useState('')
  const [maxResults,   setMaxResults]   = useState(5)
  const [results,      setResults]      = useState(null)
  const [debugResults, setDebugResults] = useState([])
  const [searchStatus, setSearchStatus] = useState(null)
  const [answer,       setAnswer]       = useState(null)
  const [sources,      setSources]      = useState([])
  const [searching,    setSearching]    = useState(false)
  const [generating,   setGenerating]   = useState(false)
  const [error,        setError]        = useState(null)
  const [genError,     setGenError]     = useState(null)

  const isQueryEmpty = query.trim().length === 0

  const handleSearch = async () => {
    if (isQueryEmpty) return
    setSearching(true)
    setError(null)
    setResults(null)
    setDebugResults([])
    setSearchStatus(null)
    setAnswer(null)
    try {
      const r = await fetch('/api/search', {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ query: query.trim(), max_results: maxResults }),
      })
      if (r.ok) {
        const data = await r.json()
        setResults(data.results ?? [])
        setDebugResults(data.debug_results ?? [])
        setSearchStatus(data.status ?? null)
      } else {
        const e = await r.json().catch(() => ({}))
        setError(e.detail || `Search failed (${r.status})`)
      }
    } catch {
      setError('Cannot reach API. Is the server running?')
    }
    setSearching(false)
  }

  const handleGenerate = async () => {
    if (isQueryEmpty) return
    setGenerating(true)
    setGenError(null)
    setAnswer(null)
    try {
      const r = await fetch('/api/generate', {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ question: query.trim(), max_results: maxResults }),
      })
      if (r.ok) {
        const data = await r.json()
        setAnswer(data.answer)
        setSources(data.sources ?? [])
        if (data.results?.length) setResults(data.results)
      } else {
        const e = await r.json().catch(() => ({}))
        setGenError(e.detail || `Generation failed (${r.status})`)
      }
    } catch {
      setGenError('Cannot reach API. Is the server running?')
    }
    setGenerating(false)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) handleSearch()
  }

  return (
    <div className="space-y-5">
      {/* Query input */}
      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <label htmlFor="search-query" className="text-xs font-medium text-slate-700 block mb-2">
          Query
        </label>
        <textarea
          id="search-query"
          name="search-query"
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={3}
          placeholder="Ask a question about your RFP documents…"
          className="w-full px-3 py-2.5 text-sm border border-slate-200 rounded-lg bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:bg-white resize-none placeholder:text-slate-300"
        />
        <div className="flex items-center justify-between mt-3">
          <div className="flex items-center gap-2">
            <label htmlFor="search-max-results" className="text-xs text-slate-500">
              Results:
            </label>
            <select
              id="search-max-results"
              name="search-max-results"
              value={maxResults}
              onChange={e => setMaxResults(Number(e.target.value))}
              className="text-xs border border-slate-200 rounded px-2 py-1 bg-white focus:outline-none focus:ring-1 focus:ring-indigo-400"
            >
              {[3, 5, 8, 10, 15].map(n => <option key={n} value={n}>{n}</option>)}
            </select>
            <span className="text-xs text-slate-300">
              {' · '}
              Ctrl+Enter to search
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleSearch}
              disabled={searching || isQueryEmpty}
              aria-label="Search knowledge base"
              className="px-4 py-2 bg-slate-800 text-white text-xs font-medium rounded-lg hover:bg-slate-900 disabled:opacity-40 transition-colors"
            >
              {searching ? (
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Searching…</span>
                </span>
              ) : 'Search'}
            </button>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || isQueryEmpty}
              aria-label="Generate answer from search results"
              className="px-4 py-2 bg-indigo-600 text-white text-xs font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-40 transition-colors"
            >
              {generating ? (
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Generating…</span>
                </span>
              ) : 'Generate Answer'}
            </button>
          </div>
        </div>
      </div>

      {/* Error states */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-sm text-red-700">{error}</div>
      )}

      {/* Generated answer */}
      {genError && (
        <div className="bg-red-50 border border-red-200 rounded-lg px-4 py-3 text-sm text-red-700">
          <span className="font-medium">Generation failed:</span>{' '}
          {genError}
        </div>
      )}

      {answer && (
        <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-5">
          <div className="flex items-center justify-between mb-3">
            <p className="text-xs font-semibold text-indigo-700 uppercase tracking-wide">Generated Answer</p>
            {sources.length > 0 && (
              <div className="flex items-center gap-1 flex-wrap justify-end">
                {sources.map((sourceName, sourceIndex) => (
                  <span
                    key={sourceFileKey(sourceName, sourceIndex)}
                    className="text-xs bg-indigo-100 text-indigo-600 px-2 py-0.5 rounded font-medium max-w-[180px] truncate"
                  >
                    {sourceName}
                  </span>
                ))}
              </div>
            )}
          </div>
          <p className="text-sm text-slate-800 leading-relaxed whitespace-pre-wrap">{answer}</p>
        </div>
      )}

      {/* Search results */}
      {hasSearchCompleted(results) && (
        <div className="space-y-4">
          {/* Confident results */}
          <div>
            <p className="text-xs font-medium text-slate-500 mb-3">
              {searchResultsHeading(results.length, searchStatus)}
            </p>
            {results.length === 0 && searchStatus === 'no_match' && (
              <p className="text-xs text-indigo-700 bg-indigo-50 border border-indigo-100 rounded-lg px-3 py-2 mb-3">
                Try a more permissive tuning preset, or lower the confidence threshold.{' '}
                <button
                  type="button"
                  onClick={openSettingsRetrieval}
                  className="font-medium underline hover:text-indigo-900"
                >
                  Open Retrieval Settings
                </button>
              </p>
            )}
            {results.length > 0 && (
              <div className="space-y-3">
                {results.map((r, i) => (
                  <ResultCard key={searchResultKey(r, i)} result={r} index={i} />
                ))}
              </div>
            )}
          </div>

          {/* Low-confidence debug candidates */}
          {debugResults.length > 0 && (
            <details className="group">
              <summary className="cursor-pointer list-none">
                <div className="flex items-center gap-2 py-2">
                  <span className="text-xs font-medium text-amber-600 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded">
                    {lowConfidenceCandidatesLabel(debugResults.length)}
                  </span>
                  <span className="text-xs text-slate-400 group-open:hidden">▸ expand to inspect</span>
                  <span className="text-xs text-slate-400 hidden group-open:inline">▾ collapse</span>
                </div>
              </summary>
              <div className="space-y-3 mt-2 opacity-60">
                {debugResults.map((r, i) => (
                  <ResultCard key={searchResultKey(r, i)} result={r} index={i} />
                ))}
              </div>
              <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-2 mt-2">
                These chunks were retrieved but scored below the confidence threshold — they were NOT used for generation.
                If relevant content appears here, try the Permissive preset in{' '}
                <button type="button" onClick={openSettingsRetrieval} className="font-medium underline">
                  Retrieval Settings
                </button>
                {'.'}
              </p>
            </details>
          )}
        </div>
      )}
    </div>
  )
}
