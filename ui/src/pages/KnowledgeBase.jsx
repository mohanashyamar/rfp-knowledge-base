import { useState, useEffect, useRef, useCallback } from 'react'
import { useInferenceStack } from '../context/InferenceStackContext'
import {
  filterFilesBySelectedFormats,
  ingestFormatsPayload,
  normalizeIngestFileStatus,
} from '../utils/ui-helpers'
import {
  ConfirmModal,
  isKbFileExtensionOk,
  KbCloudBanner,
  KbFileListPanel,
  KbIngestActions,
  KbJobLog,
  KbToast,
  KbUploadPanel,
} from './knowledge-base-ui'

export default function KnowledgeBase() {
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedFmts, setSelectedFmts] = useState(new Set())
  const [job, setJob] = useState(null)
  const [confirmClean, setConfirmClean] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [toast, setToast] = useState(null)
  const [uploadBusy, setUploadBusy] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const { isCloudStack } = useInferenceStack()
  const logRef = useRef(null)
  const pollRef = useRef(null)
  const fileInputRef = useRef(null)

  const loadFiles = useCallback(async () => {
    try {
      const response = await fetch('/api/ingest/files')
      const data = await response.json()
      const normalized = (data.files || []).map(file => ({
        ...file,
        status: normalizeIngestFileStatus(file),
      }))
      setFiles(normalized)
    } catch {
      setFiles([])
    }
    setLoading(false)
  }, [])

  useEffect(() => { loadFiles() }, [loadFiles])

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight
    }
  }, [job?.logs])

  const showToast = (type, msg) => {
    setToast({ type, msg })
    setTimeout(() => setToast(null), 5000)
  }

  const startPoll = useCallback(() => {
    if (pollRef.current) {
      return
    }
    pollRef.current = setInterval(async () => {
      try {
        const response = await fetch('/api/ingest/job')
        const data = await response.json()
        setJob(data)
        if (data.running) {
          return
        }
        clearInterval(pollRef.current)
        pollRef.current = null
        loadFiles()
        if (data.status === 'done') {
          showToast('success', 'Ingestion complete — knowledge base updated.')
        }
        if (data.status === 'error') {
          showToast('error', 'Ingestion failed. See log for details.')
        }
      } catch {
        clearInterval(pollRef.current)
        pollRef.current = null
      }
    }, 1500)
  }, [loadFiles])

  useEffect(() => () => clearInterval(pollRef.current), [])

  const uploadFilesList = async (fileArray) => {
    const accepted = fileArray.filter(file => isKbFileExtensionOk(file.name))
    if (accepted.length === 0) {
      showToast('error', 'No supported documents selected (PDF, Office, CSV, TXT, HTML, MD, XML).')
      return
    }
    setUploadBusy(true)
    try {
      const formData = new FormData()
      accepted.forEach(file => formData.append('files', file))
      const response = await fetch('/api/ingest/upload', { method: 'POST', body: formData })
      const data = await response.json().catch(() => ({}))
      if (response.ok) {
        const names = (data.uploaded || []).map(item => item.saved_as || item.original_filename).join(', ')
        showToast('success', `Uploaded ${data.uploaded?.length || 0} file(s): ${names}`)
        await loadFiles()
      } else {
        showToast('error', data.detail || `Upload failed (${response.status}).`)
      }
    } catch {
      showToast('error', 'Cannot reach API. Is the server running?')
    } finally {
      setUploadBusy(false)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    }
  }

  const handleFileInputChange = (event) => {
    if (event.target.files?.length) {
      uploadFilesList(Array.from(event.target.files))
    }
  }
  const handleDragOver = (event) => { event.preventDefault(); event.stopPropagation(); setDragOver(true) }
  const handleDragLeave = (event) => { event.preventDefault(); event.stopPropagation(); setDragOver(false) }
  const handleDrop = (event) => {
    event.preventDefault()
    event.stopPropagation()
    setDragOver(false)
    if (event.dataTransfer?.files?.length) {
      uploadFilesList(Array.from(event.dataTransfer.files))
    }
  }

  const handleIngest = async () => {
    setJob({ running: true, status: 'running', logs: [], started_at: Date.now() / 1000 })
    try {
      const response = await fetch('/api/ingest/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          clean_first: false,
          formats: ingestFormatsPayload(selectedFmts),
        }),
      })
      if (response.ok) {
        startPoll()
        return
      }
      const err = await response.json().catch(() => ({}))
      showToast('error', err.detail || 'Failed to start ingestion.')
      setJob(null)
      return
    } catch {
      showToast('error', 'Cannot reach API. Is the server running?')
      setJob(null)
    }
  }

  const handleDeleteConfirmed = async () => {
    const filename = confirmDelete
    setConfirmDelete(null)
    try {
      const response = await fetch(`/api/ingest/files/${encodeURIComponent(filename)}`, { method: 'DELETE' })
      if (response.ok) {
        showToast('success', `Deleted "${filename}" from the index.`)
        loadFiles()
      } else {
        const err = await response.json().catch(() => ({}))
        showToast('error', err.detail || 'Delete failed.')
      }
    } catch {
      showToast('error', 'Cannot reach API.')
    }
  }

  const handleClean = async () => {
    setConfirmClean(false)
    try {
      const response = await fetch('/api/ingest/clean', { method: 'POST' })
      if (response.ok) {
        showToast('success', 'Database wiped. Upload files and ingest to rebuild.')
        setJob(null)
        loadFiles()
      } else {
        const err = await response.json().catch(() => ({}))
        showToast('error', err.detail || 'Clean failed.')
      }
    } catch {
      showToast('error', 'Cannot reach API.')
    }
  }

  const uniqueExts = [...new Set(files.map(file => file.ext))].sort((a, b) => a.localeCompare(b))
  const filteredFiles = filterFilesBySelectedFormats(files, selectedFmts)
  const pendingCount = filteredFiles.filter(file => file.status === 'pending').length
  const indexedCount = filteredFiles.filter(file => file.status === 'indexed').length
  const isRunning = Boolean(job?.running)

  const toggleFmt = (ext) => setSelectedFmts(prev => {
    const next = new Set(prev)
    if (next.has(ext)) {
      next.delete(ext)
    } else {
      next.add(ext)
    }
    return next
  })

  return (
    <div className="space-y-5">
      {isCloudStack && <KbCloudBanner />}
      <KbToast toast={toast} />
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
      <KbUploadPanel
        fileInputRef={fileInputRef}
        dragOver={dragOver}
        uploadBusy={uploadBusy}
        isRunning={isRunning}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onFileInputChange={handleFileInputChange}
      />
      <KbFileListPanel
        loading={loading}
        files={filteredFiles}
        uniqueExts={uniqueExts}
        selectedFmts={selectedFmts}
        indexedCount={indexedCount}
        pendingCount={pendingCount}
        isRunning={isRunning}
        onRefresh={loadFiles}
        onClearFilters={() => setSelectedFmts(new Set())}
        onToggleFmt={toggleFmt}
        onDeleteFile={setConfirmDelete}
      />
      <KbIngestActions
        isRunning={isRunning}
        pendingCount={pendingCount}
        onIngest={handleIngest}
        onWipe={() => setConfirmClean(true)}
      />
      {job ? (
        <KbJobLog job={job} logRef={logRef} onDismiss={() => setJob(null)} />
      ) : null}
    </div>
  )
}
