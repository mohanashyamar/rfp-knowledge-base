/** Local BGE retrieval presets (mirrors core/inference/presets.py). */

export const PRESET_RECOMMENDED = 'recommended'
export const PRESET_HIGHER_ACCURACY = 'higher_accuracy'

const BGE_SMALL = 'BAAI/bge-small-en-v1.5'
const BGE_BASE = 'BAAI/bge-base-en-v1.5'
const BGE_RERANKER = 'BAAI/bge-reranker-base'

const SHARED_TUNING = {
  VECTOR_FETCH_PER_QUERY: '10',
  RERANK_POOL_MULTIPLIER: '4',
  INGEST_CHUNK_SIZE_TOKENS: '512',
  INGEST_CHUNK_OVERLAP_TOKENS: '50',
  QUERY_VARIANT_MODE: 'minimal',
  RETRIEVAL_ENABLE_RESCUE: 'false',
  RETRIEVAL_CONFIDENCE_THRESHOLD: '0.55',
  CROSS_ENCODER_LOGIT_BIAS: '0.5',
  CLOUD_INFERENCE_ENABLED: 'false',
  TIR_ENABLED: 'false',
  GEMINI_ENABLE_DEMO: 'false',
  EMBEDDING_PROVIDER: 'local',
  RERANK_PROVIDER: 'local',
  LOCAL_EMBEDDING_FAMILY: 'bge',
  LOCAL_RERANKER_BACKEND: 'cross_encoder',
}

export function applyRecommendedPreset(prev) {
  return {
    ...prev,
    ...SHARED_TUNING,
    RETRIEVAL_PRESET: PRESET_RECOMMENDED,
    EMBEDDING_MODEL: BGE_SMALL,
    RERANKER_MODEL: BGE_RERANKER,
  }
}

export function applyHigherAccuracyPreset(prev) {
  return {
    ...prev,
    ...SHARED_TUNING,
    RETRIEVAL_PRESET: PRESET_HIGHER_ACCURACY,
    QUERY_VARIANT_MODE: 'full',
    EMBEDDING_MODEL: BGE_BASE,
    RERANKER_MODEL: BGE_RERANKER,
  }
}

export function inferPresetLabel(cfg) {
  const preset = (cfg.RETRIEVAL_PRESET || '').toLowerCase()
  if (preset === PRESET_HIGHER_ACCURACY) return 'Higher-accuracy'
  if (preset === PRESET_RECOMMENDED) return 'Recommended'
  const model = (cfg.EMBEDDING_MODEL || '').toLowerCase()
  if (model.includes('bge-base')) return 'Higher-accuracy'
  if (model.includes('bge-small')) return 'Recommended'
  if ((cfg.QUERY_VARIANT_MODE || '').toLowerCase() === 'full') return 'Higher-accuracy'
  return 'Recommended'
}

export function queryVariantSummaryLabel(mode) {
  if ((mode || 'minimal').toLowerCase() === 'full') {
    return 'full variants'
  }
  return 'minimal variants'
}

export function activeStackSummary(cfg) {
  const variant = queryVariantSummaryLabel(cfg.QUERY_VARIANT_MODE)
  return `${cfg.EMBEDDING_MODEL || '—'} · ${cfg.RERANKER_MODEL || '—'} · ${variant}`
}

const CLOUD_LLM_PROVIDERS = ['openai', 'anthropic', 'groq', 'gemini']

function clearCloudLlmFields(cfg) {
  return {
    ...cfg,
    LLM_PROVIDER: '',
    LLM_API_KEY: '',
    LLM_MODEL: '',
    LLM_BASE_URL: '',
  }
}

/** Defaults when switching UI to local / production stack. */
export function applyLocalStackPreset(prev) {
  const next = applyRecommendedPreset({
    ...prev,
    CLOUD_INFERENCE_ENABLED: 'false',
  })
  if (CLOUD_LLM_PROVIDERS.includes((prev.LLM_PROVIDER || '').toLowerCase())) {
    return clearCloudLlmFields(next)
  }
  return next
}

/** Defaults when switching UI to cloud testing mode. */
export function applyCloudTestingPreset(prev) {
  return {
    ...prev,
    CLOUD_INFERENCE_ENABLED: 'true',
    TIR_ENABLED: 'false',
    GEMINI_ENABLE_DEMO: 'true',
    EMBEDDING_PROVIDER: 'gemini',
    RERANK_PROVIDER: 'gemini',
    GEMINI_EMBEDDING_MODEL: prev.GEMINI_EMBEDDING_MODEL || 'gemini-embedding-2',
    GEMINI_RERANK_MODEL: prev.GEMINI_RERANK_MODEL || 'gemini-1.5-flash',
    EMBEDDING_MODEL: prev.GEMINI_EMBEDDING_MODEL || 'gemini-embedding-2',
    RERANKER_MODEL: prev.GEMINI_RERANK_MODEL || 'gemini-1.5-flash',
    LLM_PROVIDER: CLOUD_LLM_PROVIDERS.includes((prev.LLM_PROVIDER || '').toLowerCase())
      ? prev.LLM_PROVIDER
      : '',
  }
}
