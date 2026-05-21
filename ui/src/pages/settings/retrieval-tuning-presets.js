/** Retrieval output tuning presets (mirrors core/inference/presets.py TUNING_*). */

export const TUNING_STRICT = 'strict'
export const TUNING_BALANCED = 'balanced'
export const TUNING_PERMISSIVE = 'permissive'

export const TUNING_PRESET_OPTIONS = [
  {
    id: TUNING_STRICT,
    label: 'Strict',
    description: 'Fewer results — only very confident matches',
    updates: {
      RETRIEVAL_CONFIDENCE_THRESHOLD: '0.65',
      CROSS_ENCODER_LOGIT_BIAS: '1.0',
      RERANK_POOL_MULTIPLIER: '3',
      VECTOR_FETCH_PER_QUERY: '8',
      RETRIEVAL_ENABLE_RESCUE: 'false',
    },
  },
  {
    id: TUNING_BALANCED,
    label: 'Balanced',
    description: 'Default — good starting point for most queries',
    updates: {
      RETRIEVAL_CONFIDENCE_THRESHOLD: '0.55',
      CROSS_ENCODER_LOGIT_BIAS: '0.5',
      RERANK_POOL_MULTIPLIER: '4',
      VECTOR_FETCH_PER_QUERY: '10',
      RETRIEVAL_ENABLE_RESCUE: 'false',
    },
  },
  {
    id: TUNING_PERMISSIVE,
    label: 'Permissive',
    description: 'More results — may include weaker matches',
    updates: {
      RETRIEVAL_CONFIDENCE_THRESHOLD: '0.45',
      CROSS_ENCODER_LOGIT_BIAS: '0.25',
      RERANK_POOL_MULTIPLIER: '5',
      VECTOR_FETCH_PER_QUERY: '12',
      RETRIEVAL_ENABLE_RESCUE: 'true',
    },
  },
]

export function applyTuningPreset(prev, presetId) {
  const preset = TUNING_PRESET_OPTIONS.find(p => p.id === presetId)
  if (!preset) return prev
  return { ...prev, ...preset.updates }
}

export function inferTuningPresetLabel(cfg) {
  const id = (cfg.RETRIEVAL_TUNING_PRESET || '').toLowerCase()
  const found = TUNING_PRESET_OPTIONS.find(p => p.id === id)
  if (found) return found.label
  const thresh = Number.parseFloat(cfg.RETRIEVAL_CONFIDENCE_THRESHOLD || '0.55')
  if (thresh >= 0.6) return 'Strict'
  if (thresh <= 0.5) return 'Permissive'
  return 'Balanced'
}
