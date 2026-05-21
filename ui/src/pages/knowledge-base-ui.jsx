import PropTypes from 'prop-types'
import {
  acceptAttributeList,
  acceptExtensionsDisplay,
  formatFilterChipClass,
  formatSizeKb,
  ingestButtonPendingBadge,
  ingestFileKey,
  ingestFileStatusClass,
  ingestFileStatusLabel,
  ingestJobStatusDotClass,
  ingestJobStatusLabel,
  ingestLogLineKey,
  kbFileListShowsEmpty,
  kbFileListShowsRows,
  kbFileListShowsSummary,
  kbUploadLabelClass,
  logLineClassName,
  pendingIngestHint,
  fileListSummaryText,
  toastBannerClass,
  toastIcon,
  uploadDropzoneClass,
} from '../utils/ui-helpers'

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

export const KB_ACCEPT_EXTENSIONS = Object.keys(FORMAT_META).join(',')

export function isKbFileExtensionOk(name) {
  const dotIndex = name.lastIndexOf('.')
  if (dotIndex < 0) {
    return false
  }
  return Boolean(FORMAT_META[name.slice(dotIndex + 1).toLowerCase()])
}

function FormatBadge({ ext }) {
  const meta = FORMAT_META[ext] || { label: ext.toUpperCase(), color: 'bg-slate-100 text-slate-500' }
  return (
    <span className={`inline-block text-xs font-medium px-1.5 py-0.5 rounded font-mono ${meta.color}`}>
      {meta.label}
    </span>
  )
}

export function ConfirmModal({ message, onConfirm, onCancel }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
      <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
        <p className="text-sm text-slate-700 mb-5">{message}</p>
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-sm text-slate-600 hover:text-slate-900 border border-slate-200 rounded-lg"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="px-4 py-2 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-lg"
          >
            Yes, delete it
          </button>
        </div>
      </div>
    </div>
  )
}

export function KbCloudBanner() {
  return (
    <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
      Ingest targets the <strong className="font-medium">cloud</strong> index only. Do not upload sensitive production documents while cloud mode is on.
    </p>
  )
}

export function KbToast({ toast }) {
  if (!toast) {
    return null
  }
  return (
    <div className={`fixed top-4 right-4 z-50 flex items-center gap-2 px-4 py-3 rounded-lg shadow-lg text-sm font-medium border ${toastBannerClass(toast.type)}`}>
      <span>{toastIcon(toast.type)}</span>
      <span>{toast.msg}</span>
    </div>
  )
}

export function KbUploadPanel({
  fileInputRef,
  dragOver,
  uploadBusy,
  isRunning,
  onDragOver,
  onDragLeave,
  onDrop,
  onFileInputChange,
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="px-5 py-4 border-b border-slate-100">
        <h2 className="text-sm font-semibold text-slate-900">Upload documents</h2>
        <p className="text-xs text-slate-400 mt-0.5">
          Files are staged temporarily. Click <strong>Ingest</strong> to index. Successful ingest removes staged files.
        </p>
      </div>
      <label
        htmlFor="kb-file-upload"
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        className={`mx-5 my-4 px-5 py-10 flex flex-col items-center justify-center gap-3 border-2 border-dashed rounded-lg transition-colors cursor-pointer ${uploadDropzoneClass(dragOver)} ${kbUploadLabelClass(uploadBusy, isRunning)}`}
      >
        <input
          id="kb-file-upload"
          ref={fileInputRef}
          type="file"
          multiple
          accept={acceptAttributeList(KB_ACCEPT_EXTENSIONS)}
          className="sr-only"
          onChange={onFileInputChange}
          disabled={uploadBusy || isRunning}
        />
        <p className="text-sm text-slate-600 text-center">
          <span>Drag and drop files here, or</span>
          {' '}
          <span className="text-indigo-600 font-medium hover:text-indigo-800">browse</span>
        </p>
        <p className="text-xs text-slate-400">{acceptExtensionsDisplay(KB_ACCEPT_EXTENSIONS)}</p>
        {uploadBusy && (
          <span className="text-xs text-indigo-600 flex items-center gap-2">
            <span className="w-3 h-3 border-2 border-indigo-300 border-t-indigo-600 rounded-full animate-spin" />
            {' '}
            <span>Uploading…</span>
          </span>
        )}
      </label>
    </div>
  )
}

function FileListSummary({ indexedCount, pendingCount }) {
  const summary = fileListSummaryText(indexedCount, pendingCount)
  if (summary.empty) {
    return <p className="text-xs text-slate-400 mt-0.5">No files yet</p>
  }
  return (
    <p className="text-xs text-slate-400 mt-0.5">
      {summary.indexedPart && <span>{summary.indexedPart}</span>}
      {summary.indexedPart && summary.pendingPart && <span>{' · '}</span>}
      {summary.pendingPart && (
        <span className="text-amber-600 font-medium">{summary.pendingPart}</span>
      )}
    </p>
  )
}

function FileRow({ file, isRunning, onDelete }) {
  const sizeLabel = formatSizeKb(file.size_kb)
  const statusClass = ingestFileStatusClass(file.status)
  const statusLabel = ingestFileStatusLabel(file.status)
  return (
    <li className="flex items-center gap-3 px-5 py-2.5">
      <svg className="w-4 h-4 text-slate-300 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5} aria-hidden="true">
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      <span className="text-sm text-slate-700 flex-1 min-w-0 truncate">{file.name}</span>
      <FormatBadge ext={file.ext} />
      {sizeLabel != null && (
        <span className="text-xs text-slate-400 w-14 text-right flex-shrink-0">{sizeLabel}</span>
      )}
      {file.chunk_count != null && (
        <span className="text-xs text-slate-400 w-16 text-right flex-shrink-0">
          {file.chunk_count}
          {' '}
          chunks
        </span>
      )}
      <span className={`text-xs font-medium w-16 text-right flex-shrink-0 ${statusClass}`}>{statusLabel}</span>
      <button
        type="button"
        onClick={() => onDelete(file.name)}
        disabled={isRunning}
        className="text-slate-300 hover:text-red-400 disabled:opacity-30 transition-colors flex-shrink-0"
        title="Remove"
        aria-label={`Remove ${file.name}`}
      >
        <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </li>
  )
}

export function KbFileListPanel({
  loading,
  files,
  uniqueExts,
  selectedFmts,
  indexedCount,
  pendingCount,
  isRunning,
  onRefresh,
  onClearFilters,
  onToggleFmt,
  onDeleteFile,
}) {
  const allFormatsActive = selectedFmts.size === 0
  return (
    <div className="bg-white border border-slate-200 rounded-xl">
      <div className="px-5 py-4 flex items-center justify-between border-b border-slate-100">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Staged and indexed files</h2>
          {kbFileListShowsSummary(loading) && (
            <FileListSummary indexedCount={indexedCount} pendingCount={pendingCount} />
          )}
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="text-xs text-indigo-500 hover:text-indigo-700 disabled:opacity-40"
        >
          ↻ Refresh
        </button>
      </div>
      {uniqueExts.length > 0 && (
        <div className="px-5 py-3 flex items-center gap-2 flex-wrap border-b border-slate-100 bg-slate-50/50">
          <span className="text-xs text-slate-400 font-medium">Filter:</span>
          <button
            type="button"
            onClick={onClearFilters}
            className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${formatFilterChipClass(allFormatsActive)}`}
          >
            All
          </button>
          {uniqueExts.map(ext => {
            const active = selectedFmts.has(ext)
            const meta = FORMAT_META[ext] || { label: ext.toUpperCase() }
            return (
              <button
                key={ext}
                type="button"
                onClick={() => onToggleFmt(ext)}
                className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${formatFilterChipClass(active)}`}
              >
                {meta.label}
              </button>
            )
          })}
        </div>
      )}
      {loading && (
        <div className="px-5 py-8 text-center text-sm text-slate-400">Loading…</div>
      )}
      {kbFileListShowsEmpty(loading, files.length) && (
        <div className="px-5 py-8 text-center">
          <p className="text-sm text-slate-500">No files yet.</p>
          <p className="text-xs text-slate-400 mt-1">Upload documents above, then click Ingest.</p>
        </div>
      )}
      {kbFileListShowsRows(loading, files.length) && (
        <ul className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
          {files.map(file => (
            <FileRow
              key={ingestFileKey(file)}
              file={file}
              isRunning={isRunning}
              onDelete={onDeleteFile}
            />
          ))}
        </ul>
      )}
    </div>
  )
}

export function KbIngestActions({ isRunning, pendingCount, onIngest, onWipe }) {
  const pendingBadge = ingestButtonPendingBadge(pendingCount)
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={onIngest}
        disabled={isRunning || pendingCount === 0}
        className="px-5 py-2.5 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-40 transition-colors flex items-center gap-2"
      >
        {isRunning ? (
          <>
            <span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            {' '}
            <span>Ingesting…</span>
          </>
        ) : (
          <>
            {'↑ Ingest'}
            {pendingBadge ? (
              <span className="bg-white/20 text-xs px-1.5 py-0.5 rounded-full">{pendingBadge}</span>
            ) : null}
          </>
        )}
      </button>
      <button
        type="button"
        onClick={onWipe}
        disabled={isRunning}
        className="px-5 py-2.5 bg-white text-red-600 text-sm font-medium rounded-lg border border-red-200 hover:bg-red-50 disabled:opacity-40 transition-colors"
      >
        ✕ Wipe Index
      </button>
      <p className="text-xs text-slate-400 ml-1">{pendingIngestHint(pendingCount)}</p>
    </div>
  )
}

export function KbJobLog({ job, logRef, onDismiss }) {
  if (!job) {
    return null
  }
  return (
    <div className="bg-slate-900 rounded-xl overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-700">
        <div className="flex items-center gap-2">
          <span className={ingestJobStatusDotClass(job)} />
          <span className="text-xs font-medium text-slate-300">{ingestJobStatusLabel(job)}</span>
        </div>
        <button type="button" onClick={onDismiss} className="text-xs text-slate-500 hover:text-slate-300">✕</button>
      </div>
      <div ref={logRef} className="p-4 h-56 overflow-y-auto font-mono text-xs text-slate-300 leading-relaxed space-y-0.5">
        {(job.logs || []).map((line, index) => (
          <div key={ingestLogLineKey(line, index)} className={logLineClassName(line)}>
            {line}
          </div>
        ))}
        {job.running && <div className="text-indigo-400 animate-pulse">▌</div>}
      </div>
    </div>
  )
}

const toastPropType = PropTypes.shape({
  type: PropTypes.string.isRequired,
  msg: PropTypes.string.isRequired,
})

const ingestFilePropType = PropTypes.shape({
  name: PropTypes.string.isRequired,
  ext: PropTypes.string,
  size_kb: PropTypes.number,
  status: PropTypes.string,
  chunk_count: PropTypes.number,
})

const ingestJobPropType = PropTypes.shape({
  running: PropTypes.bool,
  status: PropTypes.string,
  logs: PropTypes.arrayOf(PropTypes.string),
})

const reactRefPropType = PropTypes.shape({
  current: PropTypes.any,
})

FormatBadge.propTypes = {
  ext: PropTypes.string.isRequired,
}

ConfirmModal.propTypes = {
  message: PropTypes.string.isRequired,
  onConfirm: PropTypes.func.isRequired,
  onCancel: PropTypes.func.isRequired,
}

KbToast.propTypes = {
  toast: toastPropType,
}

KbUploadPanel.propTypes = {
  fileInputRef: reactRefPropType.isRequired,
  dragOver: PropTypes.bool.isRequired,
  uploadBusy: PropTypes.bool.isRequired,
  isRunning: PropTypes.bool.isRequired,
  onDragOver: PropTypes.func.isRequired,
  onDragLeave: PropTypes.func.isRequired,
  onDrop: PropTypes.func.isRequired,
  onFileInputChange: PropTypes.func.isRequired,
}

FileListSummary.propTypes = {
  indexedCount: PropTypes.number.isRequired,
  pendingCount: PropTypes.number.isRequired,
}

FileRow.propTypes = {
  file: ingestFilePropType.isRequired,
  isRunning: PropTypes.bool.isRequired,
  onDelete: PropTypes.func.isRequired,
}

KbFileListPanel.propTypes = {
  loading: PropTypes.bool.isRequired,
  files: PropTypes.arrayOf(ingestFilePropType).isRequired,
  uniqueExts: PropTypes.arrayOf(PropTypes.string).isRequired,
  selectedFmts: PropTypes.instanceOf(Set).isRequired,
  indexedCount: PropTypes.number.isRequired,
  pendingCount: PropTypes.number.isRequired,
  isRunning: PropTypes.bool.isRequired,
  onRefresh: PropTypes.func.isRequired,
  onClearFilters: PropTypes.func.isRequired,
  onToggleFmt: PropTypes.func.isRequired,
  onDeleteFile: PropTypes.func.isRequired,
}

KbIngestActions.propTypes = {
  isRunning: PropTypes.bool.isRequired,
  pendingCount: PropTypes.number.isRequired,
  onIngest: PropTypes.func.isRequired,
  onWipe: PropTypes.func.isRequired,
}

KbJobLog.propTypes = {
  job: ingestJobPropType.isRequired,
  logRef: reactRefPropType.isRequired,
  onDismiss: PropTypes.func.isRequired,
}
