import { useState, useEffect, useRef, useCallback } from 'react'
import PropTypes from 'prop-types'
import {
  formatConsoleArg,
  logConnectionDotClass,
  logConnectionPulseClass,
  logConnectionStatusLabel,
  logEntryKey,
  logErrorBadgeText,
  logFilterButtonClass,
  logFilterCountForLevel,
  logFilterCountLabel,
  logMatchesFilter,
  logPanelEmptyMessage,
  logPanelToggleLabel,
  logPanelToggleTitle,
  logPanelTransform,
  logPauseButtonClass,
  logPauseLabel,
  logPauseTitle,
  logScrollShouldDisableAutoScroll,
  logScrollShouldEnableAutoScroll,
  logToggleButtonClass,
} from '../utils/ui-helpers'

// ── Constants ──────────────────────────────────────────────────────────────────
const MAX_ENTRIES  = 500
const FILTERS      = ['ALL', 'ERROR', 'WARN', 'INFO', 'DEBUG']

const LEVEL_TEXT = {
  ERROR:   'text-red-400',
  WARNING: 'text-yellow-400',
  INFO:    'text-slate-200',
  DEBUG:   'text-slate-500',
}

const LEVEL_ROW_BG = {
  ERROR:   'bg-red-950/40',
  WARNING: 'bg-yellow-950/20',
}

const SOURCE_BADGE = {
  API: 'text-blue-400   bg-blue-900/50',
  UI:  'text-emerald-400 bg-emerald-900/50',
}

// ── Single log line ────────────────────────────────────────────────────────────
function LogLine({ entry }) {
  const levelColor = LEVEL_TEXT[entry.level]  ?? 'text-slate-300'
  const rowBg      = LEVEL_ROW_BG[entry.level] ?? ''
  const badge      = SOURCE_BADGE[entry.source] ?? 'text-slate-400 bg-slate-800'
  const levelLabel = (entry.level ?? 'INFO').slice(0, 4)

  return (
    <div className={`flex items-start gap-1.5 px-2 py-0.5 rounded text-xs font-mono leading-relaxed ${rowBg}`}>
      <span className="text-slate-600 flex-shrink-0 select-none">{entry.time}</span>
      <span className={`flex-shrink-0 px-1 rounded text-[10px] font-medium ${badge}`}>
        {entry.source}
      </span>
      <span className={`flex-shrink-0 w-9 font-semibold ${levelColor}`}>
        {levelLabel}
      </span>
      {entry.module && entry.source === 'API' && (
        <span className="flex-shrink-0 text-slate-600 max-w-[80px] truncate">{entry.module}</span>
      )}
      <span className={`break-all ${levelColor}`}>{entry.message}</span>
    </div>
  )
}

LogLine.propTypes = {
  entry: PropTypes.shape({
    time: PropTypes.string.isRequired,
    level: PropTypes.string,
    source: PropTypes.string.isRequired,
    module: PropTypes.string,
    message: PropTypes.string.isRequired,
  }).isRequired,
}

// ── Main component ─────────────────────────────────────────────────────────────
export default function LogPanel() {
  const [open,       setOpen]       = useState(() => localStorage.getItem('logpanel') === 'open')
  const [logs,       setLogs]       = useState([])
  const [filter,     setFilter]     = useState('ALL')
  const [connected,  setConnected]  = useState(false)
  const [autoScroll, setAutoScroll] = useState(true)
  const [paused,     setPaused]     = useState(false)

  const listRef   = useRef(null)
  const pausedRef = useRef(false)
  const esRef     = useRef(null)

  // ── Sync paused ref ──────────────────────────────────────────────────────────
  useEffect(() => { pausedRef.current = paused }, [paused])

  // ── Persist open / closed ────────────────────────────────────────────────────
  useEffect(() => {
    localStorage.setItem('logpanel', open ? 'open' : 'closed')
  }, [open])

  // ── Add entry ────────────────────────────────────────────────────────────────
  const addEntry = useCallback((entry) => {
    if (pausedRef.current) return
    setLogs(prev => {
      const next = [...prev, entry]
      return next.length > MAX_ENTRIES ? next.slice(-MAX_ENTRIES) : next
    })
  }, [])

  // ── SSE: backend logs ────────────────────────────────────────────────────────
  useEffect(() => {
    let es
    let retryTimer

    const connect = () => {
      es = new EventSource('/api/logs/stream')
      esRef.current = es

      es.onopen = () => setConnected(true)

      es.onmessage = (e) => {
        try {
          addEntry({ ...JSON.parse(e.data), source: 'API' })
        } catch { /* malformed event — ignore */ }
      }

      es.onerror = () => {
        setConnected(false)
        es.close()
        // EventSource would normally auto-reconnect, but Chrome throttles
        // reconnects on error; do it ourselves after a brief delay.
        retryTimer = setTimeout(connect, 3000)
      }
    }

    connect()
    return () => {
      clearTimeout(retryTimer)
      es?.close()
    }
  }, [addEntry])

  // ── Console intercept: frontend logs ────────────────────────────────────────
  useEffect(() => {
    const orig = { error: console.error, warn: console.warn }
    const ts   = () => new Date().toTimeString().slice(0, 8)
    const fmt = (args) => args.map(formatConsoleArg).join(' ')

    const enqueueUiLog = (entry) => {
      queueMicrotask(() => addEntry(entry))
    }
    console.error = (...args) => {
      orig.error(...args)
      enqueueUiLog({ time: ts(), level: 'ERROR', module: '', message: fmt(args), source: 'UI' })
    }
    console.warn = (...args) => {
      orig.warn(...args)
      enqueueUiLog({ time: ts(), level: 'WARNING', module: '', message: fmt(args), source: 'UI' })
    }

    return () => {
      console.error = orig.error
      console.warn  = orig.warn
    }
  }, [addEntry])

  // ── Auto-scroll ──────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!autoScroll || !listRef.current) return
    listRef.current.scrollTop = listRef.current.scrollHeight
  }, [logs, autoScroll])

  // ── Filtered view ────────────────────────────────────────────────────────────
  const filtered = logs.filter((entry) => logMatchesFilter(entry, filter))

  // ── Count badges per level ───────────────────────────────────────────────────
  const counts = logs.reduce((acc, e) => {
    const k = e.level === 'WARNING' ? 'WARN' : e.level
    acc[k] = (acc[k] ?? 0) + 1
    return acc
  }, {})

  // ── Render ───────────────────────────────────────────────────────────────────
  return (
    <div
      className="fixed top-0 right-0 h-screen z-50 flex transition-transform duration-300 ease-in-out"
      style={{ transform: logPanelTransform(open) }}
    >
      {/* ── Toggle tab ────────────────────────────────────────────────────────── */}
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        title={logPanelToggleTitle(open)}
        aria-label={logPanelToggleTitle(open)}
        className="w-8 self-center flex-shrink-0 bg-slate-800 hover:bg-slate-700
                   text-slate-300 py-10 rounded-l-lg shadow-xl
                   flex flex-col items-center justify-center gap-2
                   border-y border-l border-slate-600 transition-colors"
      >
        {/* Connection indicator */}
        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${logConnectionDotClass(connected)}`} />
        {/* Label */}
        <span
          className="text-[10px] font-semibold tracking-widest uppercase"
          style={{ writingMode: 'vertical-rl', textOrientation: 'mixed' }}
        >
          {logPanelToggleLabel(open)}
        </span>
        {/* Error count badge */}
        {(counts.ERROR ?? 0) > 0 && (
          <span className="text-[10px] font-bold text-red-400 tabular-nums">
            {logErrorBadgeText(counts.ERROR)}
          </span>
        )}
      </button>

      {/* ── Panel body ────────────────────────────────────────────────────────── */}
      <div className="w-[420px] h-full bg-slate-950 border-l border-slate-700
                      flex flex-col shadow-2xl overflow-hidden">

        {/* Header */}
        <div className="flex items-center justify-between px-3 py-2 border-b border-slate-800 flex-shrink-0 bg-slate-900">
          <div className="flex items-center gap-2">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${logConnectionPulseClass(connected)}`} />
            <span className="text-xs font-semibold text-slate-300">
              {logConnectionStatusLabel(connected)}
            </span>
            <span className="text-xs text-slate-600">{filtered.length} lines</span>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setAutoScroll(v => !v)}
              title="Toggle auto-scroll"
              aria-label="Toggle auto-scroll"
              className={`text-[11px] px-2 py-0.5 rounded transition-colors ${logToggleButtonClass(autoScroll)}`}
            >
              ↓ scroll
            </button>
            <button
              type="button"
              onClick={() => setPaused(v => !v)}
              title={logPauseTitle(paused)}
              aria-label={logPauseTitle(paused)}
              className={`text-[11px] px-2 py-0.5 rounded transition-colors ${logPauseButtonClass(paused)}`}
            >
              {logPauseLabel(paused)}
            </button>
            <button
              type="button"
              onClick={() => setLogs([])}
              title="Clear all logs"
              aria-label="Clear all logs"
              className="text-[11px] text-slate-500 hover:text-slate-300 px-1.5 transition-colors"
            >
              ✕ clear
            </button>
          </div>
        </div>

        {/* Filter pills */}
        <div className="flex items-center gap-1 px-3 py-1.5 border-b border-slate-800 flex-shrink-0 bg-slate-900/50">
          {FILTERS.map(lvl => {
            const count = logFilterCountForLevel(counts, lvl, logs.length)
            const active = filter === lvl
            return (
              <button
                key={lvl}
                type="button"
                onClick={() => setFilter(lvl)}
                className={`text-[11px] px-2 py-0.5 rounded border font-medium transition-colors ${logFilterButtonClass(active, lvl)}`}
              >
                {lvl}
                {count > 0 && (
                  <span className="ml-1 opacity-60">{logFilterCountLabel(count)}</span>
                )}
              </button>
            )
          })}
          {/* Source legend */}
          <div className="ml-auto flex items-center gap-2 text-[10px]">
            <span className="text-blue-400 bg-blue-900/50 px-1 rounded">API</span>
            <span className="text-emerald-400 bg-emerald-900/50 px-1 rounded">UI</span>
          </div>
        </div>

        {/* Log entries */}
        <div
          ref={listRef}
          onScroll={(e) => {
            const el   = e.currentTarget
            const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 30
            if (logScrollShouldDisableAutoScroll(atBottom, autoScroll)) setAutoScroll(false)
            if (logScrollShouldEnableAutoScroll(atBottom, autoScroll)) setAutoScroll(true)
          }}
          className="flex-1 overflow-y-auto py-1 space-y-px"
        >
          {filtered.length === 0 ? (
            <div className="text-slate-600 text-xs text-center pt-12 select-none">
              {logPanelEmptyMessage(connected)}
            </div>
          ) : (
            filtered.map((entry, i) => <LogLine key={logEntryKey(entry, i)} entry={entry} />)
          )}
        </div>

        {/* Footer */}
        <div className="px-3 py-1.5 border-t border-slate-800 flex-shrink-0 bg-slate-900/50">
          <p className="text-[10px] text-slate-600 text-center select-none">
            Showing last {MAX_ENTRIES} entries · <span className="text-blue-500">API</span> = backend · <span className="text-emerald-500">UI</span> = browser console
          </p>
        </div>
      </div>
    </div>
  )
}
