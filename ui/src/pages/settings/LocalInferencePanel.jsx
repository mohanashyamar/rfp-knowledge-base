import { useState } from 'react'
import PropTypes from 'prop-types'
import { FieldLabel, Select } from './settings-ui'

const cfgPropType = PropTypes.object.isRequired
const setPropType = PropTypes.func.isRequired
const setCfgPropType = PropTypes.func.isRequired
import {
  applyRecommendedPreset,
  applyHigherAccuracyPreset,
  inferPresetLabel,
  activeStackSummary,
  PRESET_RECOMMENDED,
  PRESET_HIGHER_ACCURACY,
} from './inference-presets'
import { LOCAL_INDEX_NOTE } from './inference-stack'
import {
  hardwareToggleLabel,
  localPresetButtonBase,
  localPresetRingClass,
  localPresetSubtitleClass,
  rerankerQuantFlagsFromValue,
  rerankerQuantizationValue,
} from '../../utils/ui-helpers'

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
        {hardwareToggleLabel(showHardware)}
        {' '}
        GPU / quantization options
      </button>
      {showHardware && (
        <div className="grid grid-cols-2 gap-4 pt-1">
          <div>
            <FieldLabel fieldKey="RERANKER_DEVICE_MAP">Device map</FieldLabel>
            <Select fieldKey="RERANKER_DEVICE_MAP" value={cfg.RERANKER_DEVICE_MAP} onChange={v => set('RERANKER_DEVICE_MAP', v)}
              options={['auto', 'cpu', 'cuda:0', 'cuda:1']} />
          </div>
          <div>
            <FieldLabel fieldKey="reranker-quantization">Quantization</FieldLabel>
            <Select
              fieldKey="reranker-quantization"
              value={rerankerQuantizationValue(cfg)}
              onChange={v => {
                const flags = rerankerQuantFlagsFromValue(v)
                set('RERANKER_LOAD_IN_4BIT', flags.load4bit)
                set('RERANKER_LOAD_IN_8BIT', flags.load8bit)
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

LocalInferencePanel.propTypes = {
  cfg: cfgPropType,
  setCfg: setCfgPropType,
  set: setPropType,
}

function PresetButton({ title, subtitle, primary, selected, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 text-xs font-medium rounded-lg flex flex-col items-start gap-0.5 text-left max-w-full sm:max-w-sm ${localPresetButtonBase(primary)} ${localPresetRingClass(selected)}`}
    >
      <span className="font-semibold">{title}</span>
      <span className={`text-[11px] font-normal leading-snug ${localPresetSubtitleClass(primary)}`}>{subtitle}</span>
    </button>
  )
}

PresetButton.propTypes = {
  title: PropTypes.string.isRequired,
  subtitle: PropTypes.string.isRequired,
  primary: PropTypes.bool,
  selected: PropTypes.bool.isRequired,
  onClick: PropTypes.func.isRequired,
}
