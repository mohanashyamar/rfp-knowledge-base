import PropTypes from 'prop-types'
import { CLOUD_INDEX_NOTE, activeIndexHint } from '../settings/inference-stack'
import { stripIndexPrefix } from '../../utils/ui-helpers'
import { openSettingsInferenceStack } from '../settings/settings-navigation'

export function TestingModeShell({ cfg, onExitToLocal, children }) {
  const indexHint = activeIndexHint(cfg)

  const handleExit = () => {
    onExitToLocal()
    globalThis.setTimeout(() => openSettingsInferenceStack({ switchToLocal: true }), 0)
  }

  return (
    <>
      <div className="max-w-4xl mx-auto px-6 flex items-center gap-2 flex-wrap pb-1">
        <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-500 text-white">
          Testing
        </span>
        <p className="text-xs text-sky-700">Cloud testing workspace</p>
        <button
          type="button"
          onClick={handleExit}
          className="ml-auto text-xs font-medium text-sky-800 hover:text-sky-950 underline underline-offset-2"
        >
          Switch to local stack
        </button>
      </div>
      <div className="max-w-4xl mx-auto px-6 pb-2">
        <div
          className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950 leading-relaxed"
          aria-live="polite"
        >
          <p className="font-semibold text-amber-900">
            Testing only — cloud stack · {stripIndexPrefix(indexHint)}
          </p>
          <ul className="mt-2 space-y-1 list-disc list-inside text-amber-900/90">
            <li>Do not upload production or sensitive documents.</li>
            <li>{CLOUD_INDEX_NOTE}</li>
            <li>Search and ingest use cloud embed/rerank only — no on-device fallback.</li>
          </ul>
        </div>
      </div>
      {children}
    </>
  )
}

TestingModeShell.propTypes = {
  cfg: PropTypes.object.isRequired,
  onExitToLocal: PropTypes.func.isRequired,
  children: PropTypes.node.isRequired,
}
