import { useState, useEffect, useRef, useCallback } from 'react'
import { useInferenceStack } from '../context/InferenceStackContext'

const FORMAT_META = {
  pdf:  { label: 'PDF',   color: 'bg-red-100 text-red-700' },
  docx: { label: 'DOCX',  color: 'bg-blue-100 text-blue-700' },
  doc:  { label: 'DOC',   color: 'bg-blue-100 text-blue-700' },
  xlsx: { label: 'XLSX',  color: 'bg-green-100 text-green-700' },
  xls:  { label: 'XLS',   color: 'bg-green-100 text-green-700' },
  csv:  { label: 'CSV',   color: 'bg-green-100 text-green-700' },
  pptx: { label: 'PPTX',  color: 'bg-orange-100 text-orange-700' },
  ppt:  { label: 'PPT',   color: 'bg-orange-100 text-orange-700' },
  txt:  { label: 'TXT',   color: 'bg-slate-100 text-slate-600' },
  md:   { label: 'MD',    color: 'bg-slate-100 text-slate-600' },
  html: { label: 'HTML',  color: 'bg-purple-100 text-purple-700' },
  htm:  { label: 'HTM',   color: 'bg-purple-100 text-purple-700' },
  xml:  { label: 'XML',   color: 'bg-yellow-100 text-yellow-700' },
}

const ACCEPT_EXTENSIONS = Object.keys(FORMAT_META).join(',')

function FormatBadge({ ext }) {
  const meta = FORMAT_META[ext] || { label: ext.toUpperCase(), color: 'bg-slate-100 text-slate-500' }
  return (
    <span className={`inline-block text-xs font-medium px-1.5 py-0.5 rounded font-mono ${meta.color}`}>
      {meta.label}
    </span>
  )
}

function ConfirmModal({ message, onConfirm, onCancel }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
      <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
        <p className="text-sm text-slate-700 mb-5">{message}</p>
        <div className="flex justify-end gap-3">
          <button onClick={onCancel}
            className="px-4 py-2 text-sm text-slate-600 hover:text-slate-900 border border-slate-200 rounded-lg">
            Cancel
          </button>
          <button onClick={onConfirm}
            className="px-4 py-2 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-lg">
            Yes, delete it
          </button>
        </div>
      </div>
    </div>
  )
}

export default function KnowledgeBase() {
  const [files,        setFiles]        = useState([])
  const [loading,      setLoading]      = useState(true)
  const [selectedFmts, setSelectedFmts] = useState(new Set())
  const [job,          setJob]          = useState(null)
  const [confirmClean, setConfirmClean] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)   // filename to delete
  const [toast,        setToast]        = useState(null)
  const [uploadBusy,   setUploadBusy]   = useState(false)
  const [dragOver,     setDragOver]     = useState(false)
  const { isCloudStack } = useInferenceStack()
  const logRef     = useRef(null)
  const pollRef    = useRef(null)
  const fileInputRef = useRef(null)

  // ── Data loading ─────────────────────────────────────────────────────────

  const loadFiles = useCallback(async () => {
    try {
      const r = await fetch('/api/ingest/files')
      const d = await r.json()
      const normalized = (d.files || []).map((f) => {
        const hasStatus = typeof f.status === 'string'
        const status = hasStatus ? f.status : (f.indexed ? 'indexed' : 'pending')
        return { ...f, status }
      })
      setFiles(normalized)
    } catch {
      setFiles([])
    }
    setLoading(false)
  }, [])

  useEffect(() => { loadFiles() }, [loadFiles])

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [job?.logs])

  // ── Job polling ──────────────────────────────────────────────────────────

  const startPoll = useCallback(() => {
    if (pollRef.current) return
    pollRef.current = setInterval(async () => {
      try {
        const r = await fetch('/api/ingest/job')
        const d = await r.json()
        setJob(d)
        if (!d.running) {
          clearInterval(pollRef.current)
          pollRef.current = null
          loadFiles()
          if (d.status === 'done')  showToast('success', 'Ingestion complete — knowledge base updated.')
          if (d.status === 'error') showToast('error',   'Ingestion failed. See log for details.')
        }
      } catch {
        clearInterval(pollRef.current)
        pollRef.current = null
      }
    }, 1500)
  }, [loadFiles])

  useEffect(() => () => clearInterval(pollRef.current), [])

  // ── Helpers ──────────────────────────────────────────────────────────────

  const showToast = (type, msg) => {
    setToast({ type, msg })
    setTimeout(() => setToast(null), 5000)
  }

  const fileExtOk = (name) => {
    const i = name.lastIndexOf('.')
    if (i < 0) return false
    return Boolean(FORMAT_META[name.slice(i + 1).toLowerCase()])
  }

  // ── Upload ───────────────────────────────────────────────────────────────

  const uploadFilesList = async (fileArray) => {
    const accepted = fileArray.filter(f => fileExtOk(f.name))
    if (!accepted.length) {
      showToast('error', 'No supported documents selected (PDF, Office, CSV, TXT, HTML, MD, XML).')
      return
    }
    setUploadBusy(true)
    try {
      const fd = new FormData()
      accepted.forEach(f => fd.append('files', f))
      const r = await fetch('/api/ingest/upload', { method: 'POST', body: fd })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        showToast('error', data.detail || `Upload failed (${r.status}).`)
        return
      }
      const names = (data.uploaded || []).map(u => u.saved_as || u.original_filename).join(', ')
      showToast('success', `Uploaded ${data.uploaded?.length || 0} file(s): ${names}`)
      await loadFiles()
    } catch {
      showToast('error', 'Cannot reach API. Is the server running?')
    } finally {
      setUploadBusy(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  const handlePickFilesClick  = () => fileInputRef.current?.click()
  const handleFileInputChange = e => { if (e.target.files?.length) uploadFilesList(Array.from(e.target.files)) }

  const handleDragOver  = e => { e.preventDefault(); e.stopPropagation(); setDragOver(true) }
  const handleDragLeave = e => { e.preventDefault(); e.stopPropagation(); setDragOver(false) }
  const handleDrop      = e => {
    e.preventDefault(); e.stopPropagation(); setDragOver(false)
    if (e.dataTransfer?.files?.length) uploadFilesList(Array.from(e.dataTransfer.files))
  }
  const handleDropZoneKeyDown = e => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handlePickFilesClick() }
  }

  // ── Ingest ───────────────────────────────────────────────────────────────

  const handleIngest = async (cleanFirst = false) => {
    setJob({ running: true, status: 'running', logs: [], started_at: Date.now() / 1000 })
    try {
      const r = await fetch('/api/ingest/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          clean_first: cleanFirst,
          formats: selectedFmts.size > 0 ? [...selectedFmts] : null,
        }),
      })
      if (!r.ok) {
        const e = await r.json().catch(() => ({}))
        showToast('error', e.detail || 'Failed to start ingestion.')
        setJob(null)
        return
      }
    } catch {
      showToast('error', 'Cannot reach API. Is the server running?')
      setJob(null)
      return
    }
    startPoll()
  }

  // ── Delete ───────────────────────────────────────────────────────────────

  const handleDeleteConfirmed = async () => {
    const filename = confirmDelete
    setConfirmDelete(null)
    try {
      const r = await fetch(`/api/ingest/files/${encodeURIComponent(filename)}`, { method: 'DELETE' })
      if (r.ok) {
        showToast('success', `Deleted "${filename}" from the index.`)
        loadFiles()
      } else {
        const e = await r.json().catch(() => ({}))
        showToast('error', e.detail || 'Delete failed.')
      }
    } catch {
      showToast('error', 'Cannot reach API.')
    }
  }

  // ── Clean ────────────────────────────────────────────────────────────────

  const handleClean = async () => {
    setConfirmClean(false)
    try {
      const r = await fetch('/api/ingest/clean', { method: 'POST' })
      if (r.ok) {
        showToast('success', 'Database wiped. Upload files and ingest to rebuild.')
        setJob(null)
        loadFiles()
      } else {
        const e = await r.json().catch(() => ({}))
        showToast('error', e.detail || 'Clean failed.')
      }
    } catch {
      showToast('error', 'Cannot reach API.')
    }
  }

  // ── Derived state ─────────────────────────────────────────────────────────

  const uniqueExts     = [...new Set(files.map(f => f.ext))].sort((a, b) => a.localeCompare(b))
  const filteredFiles  = selectedFmts.size === 0 ? files : files.filter(f => selectedFmts.has(f.ext))
  const pendingCount   = filteredFiles.filter(f => f.status === 'pending').length
  const indexedCount   = filteredFiles.filter(f => f.status === 'indexed').length
  const isRunning      = job?.running === true

  const toggleFmt = ext => setSelectedFmts(prev => {
    const next = new Set(prev)
    next.has(ext) ? next.delete(ext) : next.add(ext)
    return next
  })

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div className="space-y-5">
      {isCloudStack && (
        <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
          Ingest targets the <strong className="font-medium">cloud</strong> index only. Do not upload sensitive production documents while cloud mode is on.
        </p>
      )}

      {/* Toast */}
      {toast && (
        <div className={`fixed top-4 right-4 z-50 flex items-center gap-2 px-4 py-3 rounded-lg shadow-lg text-sm font-medium border ${
          toast.type === 'success' ? 'bg-green-50 text-green-800 border-green-200' : 'bg-red-50 text-red-800 border-red-200'
        }`}>
          <span>{toast.type === 'success' ? '✓' : '✕'}</span>
          {toast.msg}
        </div>
      )}

      {/* Confirm modals */}
      {confirmClean && (
        <ConfirmModal
          message="This will permanently delete all indexed chunks, the BM25 index, and any staged uploads. Continue?"
          onConfirm={handleClean}
          onCancel={() => setConfirmClean(false)}
        />
      )}
      {confirmDelete && (
        <ConfirmModal
          message={`Remove "${confirmDelete}" from the knowledge base? This deletes all its indexed chunks.`}
          onConfirm={handleDeleteConfirmed}
          onCancel={() => setConfirmDelete(null)}
        />
      )}

      {/* ── Upload ─────────────────────────────────────────────────────── */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100">
          <h2 className="text-sm font-semibold text-slate-900">Upload documents</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Files are staged temporarily. Click <strong>Ingest</strong> to index. Successful ingest removes staged files.
          </p>
        </div>

        <div
          role="button"
          tabIndex={0}
          aria-label="Drop files here or press Enter to choose files"
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onKeyDown={handleDropZoneKeyDown}
          className={`mx-5 my-4 px-5 py-10 flex flex-col items-center justify-center gap-3 border-2 border-dashed rounded-lg transition-colors outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
            dragOver ? 'border-indigo-400 bg-indigo-50/60' : 'border-slate-200 bg-slate-50/40'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={`.${ACCEPT_EXTENSIONS.replace(/,/g, ',.')}`}
            className="hidden"
            aria-hidden
            onChange={handleFileInputChange}
          />
          <p className="text-sm text-slate-600 text-center">
            Drag and drop files here, or{' '}
            <button
              type="button"
              onClick={handlePickFilesClick}
              disabled={uploadBusy || isRunning}
              className="text-indigo-600 font-medium hover:text-indigo-800 disabled:opacity-40"
            >
              browse
            </button>
          </p>
          <p className="text-xs text-slate-400">
            {ACCEPT_EXTENSIONS.replace(/,/g, ', ').toUpperCase()}
          </p>
          {uploadBusy && (
            <span className="text-xs text-indigo-600 flex items-center gap-2">
              <span className="w-3 h-3 border-2 border-indigo-300 border-t-indigo-600 rounded-full animate-spin" />
              Uploading…
            </span>
          )}
        </div>
      </div>

      {/* ── File list ──────────────────────────────────────────────────── */}
      <div className="bg-white border border-slate-200 rounded-xl">
        <div className="px-5 py-4 flex items-center justify-between border-b border-slate-100">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Staged and indexed files</h2>
            {!loading && (
              <p className="text-xs text-slate-400 mt-0.5">
                {indexedCount > 0 && <span>{indexedCount} indexed</span>}
                {indexedCount > 0 && pendingCount > 0 && ' · '}
                {pendingCount > 0 && <span className="text-amber-600 font-medium">{pendingCount} pending</span>}
                {indexedCount === 0 && pendingCount === 0 && 'No files yet'}
              </p>
            )}
          </div>
          <button onClick={loadFiles} disabled={loading}
            className="text-xs text-indigo-500 hover:text-indigo-700 disabled:opacity-40">
            ↻ Refresh
          </button>
        </div>

        {/* Format filter chips */}
        {uniqueExts.length > 0 && (
          <div className="px-5 py-3 flex items-center gap-2 flex-wrap border-b border-slate-100 bg-slate-50/50">
            <span className="text-xs text-slate-400 font-medium">Filter:</span>
            <button
              onClick={() => setSelectedFmts(new Set())}
              className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                selectedFmts.size === 0
                  ? 'bg-indigo-600 text-white border-indigo-600'
                  : 'bg-white text-slate-600 border-slate-200 hover:border-indigo-300'
              }`}
            >
              All
            </button>
            {uniqueExts.map(ext => {
              const active = selectedFmts.has(ext)
              const meta   = FORMAT_META[ext] || { label: ext.toUpperCase() }
              return (
                <button key={ext} onClick={() => toggleFmt(ext)}
                  className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                    active
                      ? 'bg-indigo-600 text-white border-indigo-600'
                      : 'bg-white text-slate-600 border-slate-200 hover:border-indigo-300'
                  }`}
                >
                  {meta.label}
                </button>
              )
            })}
          </div>
        )}

        {/* File rows */}
        {loading ? (
          <div className="px-5 py-8 text-center text-sm text-slate-400">Loading…</div>
        ) : filteredFiles.length === 0 ? (
          <div className="px-5 py-8 text-center">
            <p className="text-sm text-slate-500">No files yet.</p>
            <p className="text-xs text-slate-400 mt-1">Upload documents above, then click Ingest.</p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
            {filteredFiles.map(f => (
              <li key={f.name + f.status} className="flex items-center gap-3 px-5 py-2.5">
                <svg className="w-4 h-4 text-slate-300 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>

                <span className="text-sm text-slate-700 flex-1 min-w-0 truncate">{f.name}</span>

                <FormatBadge ext={f.ext} />

                {f.size_kb != null && (
                  <span className="text-xs text-slate-400 w-14 text-right flex-shrink-0">
                    {f.size_kb < 1024 ? `${f.size_kb} KB` : `${(f.size_kb / 1024).toFixed(1)} MB`}
                  </span>
                )}
                {f.chunk_count != null && (
                  <span className="text-xs text-slate-400 w-16 text-right flex-shrink-0">
                    {f.chunk_count} chunks
                  </span>
                )}

                <span className={`text-xs font-medium w-16 text-right flex-shrink-0 ${
                  f.status === 'indexed' ? 'text-green-600' : 'text-amber-600'
                }`}>
                  {f.status === 'indexed' ? '✓ indexed' : '● pending'}
                </span>

                <button
                  onClick={() => setConfirmDelete(f.name)}
                  disabled={isRunning}
                  className="text-slate-300 hover:text-red-400 disabled:opacity-30 transition-colors flex-shrink-0"
                  title="Remove"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* ── Actions ────────────────────────────────────────────────────── */}
      <div className="flex items-center gap-3">
        <button
          onClick={() => handleIngest(false)}
          disabled={isRunning || pendingCount === 0}
          className="px-5 py-2.5 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-40 transition-colors flex items-center gap-2"
        >
          {isRunning ? (
            <>
              <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              Ingesting…
            </>
          ) : (
            <>
              ↑ Ingest
              {pendingCount > 0 && (
                <span className="bg-white/20 text-xs px-1.5 py-0.5 rounded-full">
                  {pendingCount} file{pendingCount !== 1 ? 's' : ''}
                </span>
              )}
            </>
          )}
        </button>

        <button
          onClick={() => setConfirmClean(true)}
          disabled={isRunning}
          className="px-5 py-2.5 bg-white text-red-600 text-sm font-medium rounded-lg border border-red-200 hover:bg-red-50 disabled:opacity-40 transition-colors"
        >
          ✕ Wipe Index
        </button>

        <p className="text-xs text-slate-400 ml-1">
          {pendingCount > 0
            ? `${pendingCount} file${pendingCount !== 1 ? 's' : ''} ready to ingest`
            : 'Upload files above to get started'}
        </p>
      </div>

      {/* ── Job log ────────────────────────────────────────────────────── */}
      {job && (
        <div className="bg-slate-900 rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-700">
            <div className="flex items-center gap-2">
              {job.running              && <span className="w-2 h-2 bg-green-400 rounded-full animate-pulse" />}
              {job.status === 'done'    && <span className="w-2 h-2 bg-green-500 rounded-full" />}
              {job.status === 'error'   && <span className="w-2 h-2 bg-red-500 rounded-full" />}
              <span className="text-xs font-medium text-slate-300">
                {job.running ? 'Running…' : job.status === 'done' ? 'Done' : job.status === 'error' ? 'Error' : 'Log'}
              </span>
            </div>
            <button onClick={() => setJob(null)} className="text-xs text-slate-500 hover:text-slate-300">✕</button>
          </div>
          <div ref={logRef} className="p-4 h-56 overflow-y-auto font-mono text-xs text-slate-300 leading-relaxed space-y-0.5">
            {(job.logs || []).map((line, i) => (
              <div key={i} className={
                line.includes('ERROR') || line.includes('error')       ? 'text-red-400'    :
                line.includes('DONE')  || line.includes('complete')    ? 'text-green-400'  :
                line.includes('WARNING') || line.includes('Skipping')  ? 'text-yellow-400' :
                'text-slate-300'
              }>
                {line}
              </div>
            ))}
            {job.running && <div className="text-indigo-400 animate-pulse">▌</div>}
          </div>
        </div>
      )}
    </div>
  )
}
