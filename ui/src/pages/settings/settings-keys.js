/** Keys bound in Settings — only these are written on Save. */
export const SETTINGS_SAVE_KEYS = [
  'CLOUD_INFERENCE_ENABLED', 'RETRIEVAL_PRESET',
  'TIR_ENABLED', 'TIR_API_KEY', 'TIR_EMBED_URL', 'TIR_RERANKER_URL',
  'GEMINI_ENABLE_DEMO', 'GEMINI_API_KEY', 'GEMINI_EMBEDDING_MODEL', 'GEMINI_RERANK_MODEL', 'GEMINI_CHAT_MODEL',
  'JINA_API_KEY', 'JINA_RERANK_MODEL',
  'EMBEDDING_PROVIDER', 'RERANK_PROVIDER', 'EMBEDDING_MODEL', 'RERANKER_MODEL',
  'LOCAL_EMBEDDING_FAMILY', 'LOCAL_RERANKER_BACKEND',
  'RERANKER_LOAD_IN_4BIT', 'RERANKER_LOAD_IN_8BIT', 'RERANKER_QUANT_TYPE', 'RERANKER_DEVICE_MAP',
  'LLM_PROVIDER', 'LLM_API_KEY', 'LLM_MODEL', 'LLM_BASE_URL', 'LLM_MAX_OUTPUT_TOKENS',
  'INGEST_CHUNK_SIZE_TOKENS', 'INGEST_CHUNK_OVERLAP_TOKENS', 'INGEST_MIN_CHUNK_CHARS',
  'VECTOR_FETCH_PER_QUERY', 'RERANK_POOL_MULTIPLIER',
  'RRF_K', 'RRF_WEIGHT_DENSE', 'RRF_WEIGHT_SPARSE', 'QUERY_VARIANT_MODE',
  'RETRIEVAL_ENABLE_RESCUE', 'RETRIEVAL_CONFIDENCE_THRESHOLD',
  'RETRIEVAL_RESCUE_TOPN_MULTIPLIER', 'RETRIEVAL_RESCUE_VARIANT_MODE',
  'RETRIEVAL_LOG_NO_MATCH_CANDIDATES', 'RETRIEVAL_LOG_NO_MATCH_TOP_K',
  'RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS',
  'CROSS_ENCODER_LOGIT_BIAS', 'RERANK_INSTRUCTION',
  'COLLECTION_NAME',
]

function envValuesEqual(left, right) {
  return String(left ?? '').trim() === String(right ?? '').trim()
}

export function buildSavePayload(cfg) {
  const updates = {}
  for (const k of SETTINGS_SAVE_KEYS) {
    if (cfg[k] !== undefined && cfg[k] !== null) {
      updates[k] = String(cfg[k])
    }
  }
  return updates
}

/** Send only keys whose values differ from the last loaded snapshot. */
export function buildSavePayloadDirty(cfg, baselineCfg) {
  const updates = {}
  for (const k of SETTINGS_SAVE_KEYS) {
    if (cfg[k] === undefined || cfg[k] === null) continue
    const next = String(cfg[k])
    const prev = baselineCfg?.[k]
    if (!envValuesEqual(next, prev)) {
      updates[k] = next
    }
  }
  return updates
}
