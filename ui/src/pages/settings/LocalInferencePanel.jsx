import { useState } from 'react'
import { Label, Select } from './settings-ui'
import {
  applyRecommendedPreset,
  applyHigherAccuracyPreset,
  inferPresetLabel,
  activeStackSummary,
  PRESET_RECOMMENDED,
  PRESET_HIGHER_ACCURACY,
} from './inference-presets'
import { LOCAL_INDEX_NOTE } from './inference-stack'

export function LocalInferencePanel({ cfg, setCfg, set }) {
  const [showHardware, setShowHardware] = useState(false)
  const activePreset = inferPresetLabel(cfg)

  return (
    <div className="space-y-4">
      <p className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2 leading-relaxed">
        <strong className="font-medium">Local stack</strong> — {LOCAL_INDEX_NOTE}
      </p>
      <div className="rounded-lg border border-emerald-200 bg-emerald-50/80 px-3 py-3 space-y-3">
        <p className="text-xs font-semibold text-emerald-900">Retrieval preset</p>
        <p className="text-xs text-emerald-800 leading-relaxed">
          BAAI BGE embeddings + CrossEncoder rerank on this machine. Restart API after changes; re-ingest if you change the embedding model.
        </p>
        <div className="flex flex-wrap gap-2">
          <PresetButton
            title="Recommended"
            subtitle="BGE small + bge-reranker-base"
            primary
            selected={(cfg.RETRIEVAL_PRESET || '').toLowerCase() === PRESET_RECOMMENDED}
            onClick={() => setCfg(prev => applyRecommendedPreset(prev))}
          />
          <PresetButton
            title="Higher-accuracy"
            subtitle="BGE base + reranker-base · full variants"
            selected={(cfg.RETRIEVAL_PRESET || '').toLowerCase() === PRESET_HIGHER_ACCURACY}
            onClick={() => setCfg(prev => applyHigherAccuracyPreset(prev))}
          />
        </div>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs text-slate-700">
        <p className="font-medium text-slate-900">Active: {activePreset}</p>
        <p className="mt-1 font-mono text-[11px] text-slate-600">{activeStackSummary(cfg)}</p>
      </div>
      <button
        type="button"
        onClick={() => setShowHardware(v => !v)}
        className="text-xs text-indigo-600 hover:text-indigo-800 font-medium"
        aria-expanded={showHardware}
      >
        {showHardware ? 'Hide' : 'Show'} GPU / quantization options
      </button>
      {showHardware && (
        <div className="grid grid-cols-2 gap-4 pt-1">
          <div>
            <Label>Device map</Label>
            <Select value={cfg.RERANKER_DEVICE_MAP} onChange={v => set('RERANKER_DEVICE_MAP', v)}
              options={['auto', 'cpu', 'cuda:0', 'cuda:1']} />
          </div>
          <div>
            <Label>Quantization</Label>
            <Select
              value={cfg.RERANKER_LOAD_IN_4BIT === 'true' ? '4bit' : cfg.RERANKER_LOAD_IN_8BIT === 'true' ? '8bit' : 'none'}
              onChange={v => {
                set('RERANKER_LOAD_IN_4BIT', v === '4bit' ? 'true' : 'false')
                set('RERANKER_LOAD_IN_8BIT', v === '8bit' ? 'true' : 'false')
              }}
              options={[
                { value: 'none', label: 'None (full precision)' },
                { value: '4bit', label: '4-bit' },
                { value: '8bit', label: '8-bit' },
              ]}
            />
          </div>
        </div>
      )}
    </div>
  )
}

function PresetButton({ title, subtitle, primary, selected, onClick }) {
  const base = primary
    ? 'bg-emerald-600 text-white hover:bg-emerald-700'
    : 'bg-emerald-100 text-emerald-950 hover:bg-emerald-200'
  const ring = selected ? 'ring-2 ring-emerald-500 ring-offset-1' : ''
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 text-xs font-medium rounded-lg flex flex-col items-start gap-0.5 text-left max-w-full sm:max-w-sm ${base} ${ring}`}
    >
      <span className="font-semibold">{title}</span>
      <span className={`text-[11px] font-normal leading-snug ${primary ? 'opacity-95' : ''}`}>{subtitle}</span>
    </button>
  )
}