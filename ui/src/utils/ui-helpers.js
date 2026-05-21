/** Shared UI helpers for Sonar-friendly JSX (no nested ternaries in render). */

export function normalizeIngestFileStatus(file) {
  if (typeof file.status === 'string') {
    return file.status
  }
  if (file.indexed) {
    return 'indexed'
  }
  return 'pending'
}

export function formatSizeKb(sizeKb) {
  if (sizeKb == null) {
    return null
  }
  if (sizeKb < 1024) {
    return `${sizeKb} KB`
  }
  return `${(sizeKb / 1024).toFixed(1)} MB`
}

export function ingestJobStatusLabel(job) {
  if (job.running) {
    return 'Running…'
  }
  if (job.status === 'done') {
    return 'Done'
  }
  if (job.status === 'error') {
    return 'Error'
  }
  return 'Log'
}

export function ingestJobStatusDotClass(job) {
  if (job.running) {
    return 'w-2 h-2 bg-green-400 rounded-full animate-pulse'
  }
  if (job.status === 'done') {
    return 'w-2 h-2 bg-green-500 rounded-full'
  }
  if (job.status === 'error') {
    return 'w-2 h-2 bg-red-500 rounded-full'
  }
  return 'w-2 h-2 bg-slate-500 rounded-full'
}

export function logLineClassName(line) {
  const lower = line.toLowerCase()
  if (lower.includes('error')) {
    return 'text-red-400'
  }
  if (lower.includes('done') || lower.includes('complete')) {
    return 'text-green-400'
  }
  if (lower.includes('warning') || lower.includes('skipping')) {
    return 'text-yellow-400'
  }
  return 'text-slate-300'
}

export function fileListSummaryText(indexedCount, pendingCount) {
  if (indexedCount > 0 && pendingCount > 0) {
    return { indexedPart: `${indexedCount} indexed`, pendingPart: `${pendingCount} pending`, empty: false }
  }
  if (indexedCount > 0) {
    return { indexedPart: `${indexedCount} indexed`, pendingPart: null, empty: false }
  }
  if (pendingCount > 0) {
    return { indexedPart: null, pendingPart: `${pendingCount} pending`, empty: false }
  }
  return { indexedPart: null, pendingPart: null, empty: true }
}

export function ingestFormatsPayload(selectedFormats) {
  if (selectedFormats.size > 0) {
    return [...selectedFormats]
  }
  return null
}

export function filterFilesBySelectedFormats(files, selectedFormats) {
  if (selectedFormats.size === 0) {
    return files
  }
  return files.filter((file) => selectedFormats.has(file.ext))
}

export function pendingIngestHint(pendingCount) {
  if (pendingCount > 0) {
    const suffix = pendingCount === 1 ? '' : 's'
    return `${pendingCount} file${suffix} ready to ingest`
  }
  return 'Upload files above to get started'
}

export function pluralSuffix(count) {
  return count === 1 ? '' : 's'
}

export function scoreBadgeColorClass(pct) {
  if (pct >= 70) {
    return 'bg-green-50 text-green-700'
  }
  if (pct >= 40) {
    return 'bg-amber-50 text-amber-700'
  }
  return 'bg-slate-50 text-slate-500'
}

export function searchResultsHeading(count, searchStatus) {
  if (count === 0) {
    if (searchStatus === 'no_match') {
      return 'No results above confidence threshold.'
    }
    return 'No results found.'
  }
  return `${count} result${pluralSuffix(count)} retrieved`
}

export function lowConfidenceCandidatesLabel(count) {
  return `${count} low-confidence candidate${pluralSuffix(count)} (below threshold)`
}

export function searchResultKey(result, index) {
  if (result.chunk_id) {
    return result.chunk_id
  }
  const source = result.source ?? 'unknown'
  const page = result.page ?? ''
  return `${source}-${page}-${index}`
}

export function logFilterActiveClass(level) {
  if (level === 'ERROR') {
    return 'bg-red-900 text-red-200 border-red-700'
  }
  if (level === 'WARN') {
    return 'bg-yellow-900 text-yellow-200 border-yellow-700'
  }
  if (level === 'DEBUG') {
    return 'bg-slate-700 text-slate-200 border-slate-500'
  }
  return 'bg-indigo-900 text-indigo-100 border-indigo-600'
}

export function logEntryKey(entry, index) {
  return `${entry.time}-${entry.level}-${entry.source}-${index}`
}

export function logPanelEmptyMessage(connected) {
  if (connected) {
    return 'No logs yet — waiting…'
  }
  return 'Connecting to API…'
}

export function formatConsoleArg(value) {
  if (value instanceof Error) {
    return value.message
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}

export function logMatchesFilter(entry, filter) {
  if (filter === 'ALL') {
    return true
  }
  if (filter === 'WARN') {
    return entry.level === 'WARNING'
  }
  return entry.level === filter
}

export function logFilterCountLabel(count) {
  if (count > 999) {
    return '999+'
  }
  return String(count)
}

export function logConnectionDotClass(connected) {
  if (connected) {
    return 'bg-green-400 shadow-[0_0_4px_#4ade80]'
  }
  return 'bg-red-500'
}

export function logConnectionPulseClass(connected) {
  if (connected) {
    return 'bg-green-400 animate-pulse'
  }
  return 'bg-red-500'
}

export function logToggleButtonClass(isActive) {
  if (isActive) {
    return 'bg-slate-700 text-slate-200'
  }
  return 'text-slate-500 hover:text-slate-300'
}

export function logPauseButtonClass(isPaused) {
  if (isPaused) {
    return 'bg-amber-800 text-amber-200'
  }
  return 'text-slate-500 hover:text-slate-300'
}

export function toastBannerClass(type) {
  if (type === 'success') {
    return 'bg-green-50 text-green-800 border-green-200'
  }
  return 'bg-red-50 text-red-800 border-red-200'
}

export function toastIcon(type) {
  if (type === 'success') {
    return '✓'
  }
  return '✕'
}

export function uploadDropzoneClass(isDragOver) {
  if (isDragOver) {
    return 'border-indigo-400 bg-indigo-50/60'
  }
  return 'border-slate-200 bg-slate-50/40'
}

export function ingestFileStatusClass(status) {
  if (status === 'indexed') {
    return 'text-green-600'
  }
  return 'text-amber-600'
}

export function ingestFileStatusLabel(status) {
  if (status === 'indexed') {
    return '✓ indexed'
  }
  return '● pending'
}

export function parseConfigFlag(value) {
  return (value || 'false').toLowerCase() === 'true'
}

export function formatMs(value) {
  if (value == null || Number.isNaN(value)) {
    return '—'
  }
  return `${Number(value).toFixed(2)} ms`
}

export function downloadFile(filename, content, contentType) {
  const blob = new Blob([content], { type: contentType })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

function averageValues(values) {
  if (values.length === 0) {
    return 0
  }
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

function percentileValue(values, p) {
  if (values.length === 0) {
    return 0
  }
  const sorted = [...values].sort((a, b) => a - b)
  const idx = Math.min(sorted.length - 1, Math.ceil((p / 100) * sorted.length) - 1)
  return sorted[Math.max(0, idx)]
}

export function computeBenchmarkSummary(rows) {
  if (rows.length === 0) {
    return null
  }
  const totals = rows.map((row) => Number(row.totalMs || 0))
  const reranks = rows.map((row) => Number(row.rerankMs || 0))
  const topScores = rows.map((row) => Number(row.topScore || 0))
  const successCount = rows.filter((row) => row.status === 'ok').length
  const total = rows.length
  return {
    count: total,
    successCount,
    successRatio: total ? (successCount / total) * 100 : 0,
    avgTotalMs: averageValues(totals),
    p50TotalMs: percentileValue(totals, 50),
    p95TotalMs: percentileValue(totals, 95),
    avgRerankMs: averageValues(reranks),
    avgTopScore: averageValues(topScores),
  }
}

export function benchmarkStatusBadgeClass(status) {
  if (status === 'ok') {
    return 'bg-green-50 text-green-700'
  }
  return 'bg-amber-50 text-amber-700'
}

export function benchmarkProgressLabel(running, progress) {
  if (running) {
    return `Running ${progress.current}/${progress.total}...`
  }
  return 'Ready'
}

export function benchmarkRunButtonLabel(running) {
  if (running) {
    return 'Running...'
  }
  return 'Run Benchmark'
}

export function benchmarkEffectiveMaxResults(profile, customMaxResults, presetMaxResults) {
  if (profile === 'custom') {
    return customMaxResults
  }
  return presetMaxResults
}

export function benchmarkEffectiveVariants(profile, presetVariants) {
  if (profile === 'custom') {
    return []
  }
  return presetVariants
}

export function buildLlmProviderOptions(cloudOn) {
  if (cloudOn) {
    return [
      { value: '', label: 'Disabled (retrieval only)' },
      { value: 'openai', label: 'OpenAI' },
      { value: 'anthropic', label: 'Anthropic' },
      { value: 'groq', label: 'Groq' },
      { value: 'gemini', label: 'Google Gemini' },
    ]
  }
  return [
    { value: '', label: 'Disabled (search only)' },
    { value: 'ollama', label: 'Ollama (local)' },
  ]
}

export function resolveLlmModelForProvider(prev, provider, hint) {
  if (provider === 'gemini') {
    return prev.GEMINI_CHAT_MODEL || prev.LLM_MODEL || (hint?.model ?? '')
  }
  return prev.LLM_MODEL || (hint?.model ?? '')
}

export function buildGeminiChatModelOptions(geminiChatModels, fallbackModel) {
  const models = geminiChatModels.length
    ? geminiChatModels
    : [fallbackModel || 'gemini-1.5-flash']
  return models.map((modelName) => ({ value: modelName, label: modelName }))
}

function validateLlmProvider(cfg, cloudOn) {
  const llmProvider = (cfg.LLM_PROVIDER || '').toLowerCase()
  if (llmProvider === '') {
    return null
  }
  const cloudLlms = ['openai', 'anthropic', 'groq', 'gemini']
  if (cloudOn && llmProvider === 'ollama') {
    return 'Ollama is not allowed when cloud inference is enabled.'
  }
  if (cloudOn === false && cloudLlms.includes(llmProvider)) {
    return 'Cloud LLM providers require cloud inference to be enabled. Use Ollama or leave LLM disabled.'
  }
  return null
}

function validateCloudStack(cfg) {
  const tirOn = parseConfigFlag(cfg.TIR_ENABLED)
  const embed = (cfg.EMBEDDING_PROVIDER || '').toLowerCase()
  const rerank = (cfg.RERANK_PROVIDER || '').toLowerCase()
  if (tirOn === false && embed !== 'gemini') {
    return 'Cloud stack requires TIR or Gemini embedding.'
  }
  if (tirOn === false && rerank === 'local') {
    return 'Cloud stack requires Gemini or Jina reranking (not local).'
  }
  if (tirOn && Boolean(cfg.TIR_API_KEY) === false) {
    return 'TIR requires TIR_API_KEY.'
  }
  if (tirOn && Boolean(cfg.TIR_EMBED_URL) === false) {
    return 'TIR requires TIR_EMBED_URL.'
  }
  if ((embed === 'gemini' || rerank === 'gemini') && Boolean(cfg.GEMINI_API_KEY) === false) {
    return 'Gemini requires GEMINI_API_KEY.'
  }
  if (rerank === 'jina' && Boolean(cfg.JINA_API_KEY) === false) {
    return 'Jina rerank requires JINA_API_KEY.'
  }
  return null
}

export function validateSettingsBeforeSave(cfg) {
  const cloudOn = parseConfigFlag(cfg.CLOUD_INFERENCE_ENABLED)
  const llmError = validateLlmProvider(cfg, cloudOn)
  if (llmError) {
    return llmError
  }
  if (cloudOn) {
    return validateCloudStack(cfg)
  }
  return null
}

export function ingestFileKey(file) {
  return `${file.name}-${file.status}-${file.ext ?? ''}`
}

export function ingestLogLineKey(line, index) {
  return `${index}-${line}`
}

export function formatFilterChipClass(isActive) {
  if (isActive) {
    return 'bg-indigo-600 text-white border-indigo-600'
  }
  return 'bg-white text-slate-600 border-slate-200 hover:border-indigo-300'
}

export function acceptAttributeList(extensions) {
  return `.${extensions.replaceAll(',', ',.')}`
}

export function acceptExtensionsDisplay(extensions) {
  return extensions.replaceAll(',', ', ').toUpperCase()
}

export function ingestButtonPendingBadge(pendingCount) {
  if (pendingCount <= 0) {
    return null
  }
  return `${pendingCount} file${pluralSuffix(pendingCount)}`
}

export function showStatusPill(ok) {
  return typeof ok === 'boolean'
}

export function stripIndexPrefix(hint) {
  return hint.replaceAll('Index: ', '')
}

export function rerankerQuantizationValue(cfg) {
  if (cfg.RERANKER_LOAD_IN_4BIT === 'true') {
    return '4bit'
  }
  if (cfg.RERANKER_LOAD_IN_8BIT === 'true') {
    return '8bit'
  }
  return 'none'
}

export function tuningPresetToneClass(presetId) {
  if (presetId === 'balanced') {
    return 'bg-indigo-600 text-white hover:bg-indigo-700'
  }
  if (presetId === 'strict') {
    return 'bg-slate-100 text-slate-900 hover:bg-slate-200'
  }
  return 'bg-amber-50 text-amber-950 hover:bg-amber-100'
}

export function stackModeButtonClass(selectedLocal, selectedCloud) {
  if (selectedLocal) {
    return 'border-emerald-500 bg-emerald-50 ring-2 ring-emerald-400 ring-offset-1'
  }
  if (selectedCloud) {
    return 'border-sky-500 bg-sky-50 ring-2 ring-sky-400 ring-offset-1'
  }
  return 'border-slate-200 bg-white hover:border-slate-300'
}

export function showRestartRequiredBanner(restartRequired, restarting) {
  if (restarting) {
    return false
  }
  return restartRequired
}

export function retrievalCardDefaultExpanded(cloudOn, expandRetrieval) {
  if (cloudOn) {
    return false
  }
  return expandRetrieval
}

export function hasLoadedSettings(cfg) {
  return cfg && Object.keys(cfg).length > 0
}

export function showResultPage(page) {
  if (!page) {
    return false
  }
  return page !== '?'
}

export function selectOptionValue(option) {
  if (typeof option === 'string') {
    return option
  }
  return option.value
}

export function selectOptionLabel(option) {
  if (typeof option === 'string') {
    return option
  }
  return option.label
}

export function hasSearchCompleted(results) {
  return Array.isArray(results)
}

export function showExpandEllipsis(expanded, hasMore) {
  if (hasMore === false) {
    return false
  }
  if (expanded) {
    return false
  }
  return true
}

export function searchExpandToggleLabel(expanded) {
  if (expanded) {
    return 'Show less'
  }
  return 'Show more'
}

export function sourceFileKey(src, index) {
  return `${src}-${index}`
}

export function jobStatusBadgeText(status) {
  if (status === 'done') {
    return '✓ Done'
  }
  if (status === 'error') {
    return '✕ Error'
  }
  return ' Running'
}

export function resolveSettingsSaveToastMessage(data) {
  if (data.restart_required) {
    const keys = (data.restart_required_keys || []).join(', ') || 'model settings'
    return { type: 'success', msg: `Settings saved — restart required (${keys}).` }
  }
  if (data.reingest_recommended) {
    if (data.applied_live) {
      return {
        type: 'success',
        msg: 'Settings saved and applied live. Re-run ingest for chunk changes to take effect.',
      }
    }
    return { type: 'success', msg: 'Settings saved. Re-run ingest for chunk changes to take effect.' }
  }
  if (data.applied_live) {
    return { type: 'success', msg: 'Settings saved and applied live.' }
  }
  if ((data.changed_keys || []).length === 0) {
    return { type: 'success', msg: 'No changes to save.' }
  }
  return { type: 'success', msg: 'Settings saved.' }
}

export * from './ui-display-helpers.js'
