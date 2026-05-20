import { Card } from './settings-ui'
import { applyCloudTestingPreset, applyLocalStackPreset } from './inference-presets'
import { LocalInferencePanel } from './LocalInferencePanel'
import { CloudInferencePanel } from './CloudInferencePanel'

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

function StackModeButton({ label, sublabel, selected, variant, onClick }) {
  const selectedLocal = selected && variant === 'local'
  const selectedCloud = selected && variant === 'cloud'
  const base = selectedLocal
    ? 'border-emerald-500 bg-emerald-50 ring-2 ring-emerald-400 ring-offset-1'
    : selectedCloud
      ? 'border-sky-500 bg-sky-50 ring-2 ring-sky-400 ring-offset-1'
      : 'border-slate-200 bg-white hover:border-slate-300'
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
