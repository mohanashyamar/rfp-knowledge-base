import PropTypes from 'prop-types'
import { Card } from './settings-ui'
import { applyCloudTestingPreset, applyLocalStackPreset } from './inference-presets'
import { LocalInferencePanel } from './LocalInferencePanel'
import { CloudInferencePanel } from './CloudInferencePanel'
import { stackModeButtonClass } from '../../utils/ui-helpers'

const cfgPropType = PropTypes.object.isRequired
const setPropType = PropTypes.func.isRequired
const setCfgPropType = PropTypes.func.isRequired

const geminiStatePropType = PropTypes.shape({
  geminiDemoEnabled: PropTypes.bool.isRequired,
  geminiEmbeddingModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  geminiRerankModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  loadingGeminiModels: PropTypes.bool.isRequired,
  geminiModelError: PropTypes.string.isRequired,
})

export function InferenceBackendCard({ cfg, setCfg, set, geminiState, stackRef }) {
  const cloudOn = (cfg.CLOUD_INFERENCE_ENABLED || 'false').toLowerCase() === 'true'

  const handleStackModeChange = (useCloud) => {
    if (useCloud) {
      setCfg(prev => {
        const next = applyCloudTestingPreset(prev)
        if ((prev.LLM_PROVIDER || '').toLowerCase() === 'ollama') {
          next.LLM_PROVIDER = ''
          next.LLM_API_KEY = ''
          next.LLM_MODEL = ''
          next.LLM_BASE_URL = ''
        }
        return next
      })
      return
    }
    setCfg(prev => applyLocalStackPreset(prev))
  }

  return (
    <div ref={stackRef} id="inference-stack-card" className="scroll-mt-24">
    <Card
      title="Inference stack"
      description="Choose one stack. Local and cloud settings are fully separated — no shared controls."
    >
      <div className="mb-5">
        <p className="text-xs font-medium text-slate-700 mb-2">Active stack</p>
        <div className="flex flex-wrap gap-2">
          <StackModeButton
            label="Local (on-device)"
            sublabel="BGE embed + CrossEncoder · vector_db"
            selected={!cloudOn}
            variant="local"
            onClick={() => handleStackModeChange(false)}
          />
          <StackModeButton
            label="Cloud (testing)"
            sublabel="TIR or Gemini/Jina · vector_db_cloud"
            selected={cloudOn}
            variant="cloud"
            onClick={() => handleStackModeChange(true)}
          />
        </div>
      </div>
      {cloudOn ? (
        <CloudInferencePanel cfg={cfg} set={set} setCfg={setCfg} geminiState={geminiState} />
      ) : (
        <LocalInferencePanel cfg={cfg} setCfg={setCfg} set={set} />
      )}
      <p className="text-[11px] text-slate-500 leading-relaxed mt-4">
        Save settings and restart the API after switching stacks. Re-ingest into the active index.
      </p>
    </Card>
    </div>
  )
}

InferenceBackendCard.propTypes = {
  cfg: cfgPropType,
  setCfg: setCfgPropType,
  set: setPropType,
  geminiState: geminiStatePropType,
  stackRef: PropTypes.shape({ current: PropTypes.any }),
}

function StackModeButton({ label, sublabel, selected, variant, onClick }) {
  const selectedLocal = selected && variant === 'local'
  const selectedCloud = selected && variant === 'cloud'
  const base = stackModeButtonClass(selectedLocal, selectedCloud)
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex-1 min-w-[140px] px-3 py-2.5 rounded-lg border text-left ${base}`}
    >
      <span className="block text-xs font-semibold text-slate-900">{label}</span>
      <span className="block text-[11px] text-slate-500 mt-0.5">{sublabel}</span>
    </button>
  )
}

StackModeButton.propTypes = {
  label: PropTypes.string.isRequired,
  sublabel: PropTypes.string.isRequired,
  selected: PropTypes.bool.isRequired,
  variant: PropTypes.oneOf(['local', 'cloud']).isRequired,
  onClick: PropTypes.func.isRequired,
}
