/** Settings save validation (extracted from ui-helpers for lower complexity). */

function parseConfigFlag(value) {
  return value === true || value === 'true'
}

function hasConfigValue(cfg, key) {
  return Boolean(cfg[key])
}

function validateLlmProvider(cfg, cloudOn) {
  const llmProvider = (cfg.LLM_PROVIDER || '').toLowerCase()
  if (llmProvider === '') {
    return null
  }
  const cloudLlms = ['openai', 'anthropic', 'groq', 'gemini']
  if (cloudOn && llmProvider === 'ollama') {
    return 'Ollama is not allowed when cloud inference is enabled.'
  }
  if (cloudOn === false && cloudLlms.includes(llmProvider)) {
    return 'Cloud LLM providers require cloud inference to be enabled. Use Ollama or leave LLM disabled.'
  }
  return null
}

function validateCloudEmbeddingStack(cfg, tirOn) {
  const embed = (cfg.EMBEDDING_PROVIDER || '').toLowerCase()
  if (tirOn === false && embed !== 'gemini') {
    return 'Cloud stack requires TIR or Gemini embedding.'
  }
  return null
}

function validateCloudRerankStack(cfg, tirOn) {
  const rerank = (cfg.RERANK_PROVIDER || '').toLowerCase()
  if (tirOn === false && rerank === 'local') {
    return 'Cloud stack requires Gemini or Jina reranking (not local).'
  }
  return null
}

function requiresGeminiApiKey(embed, rerank) {
  return embed === 'gemini' || rerank === 'gemini'
}

function validateCloudProviderKeys(cfg, tirOn) {
  const embed = (cfg.EMBEDDING_PROVIDER || '').toLowerCase()
  const rerank = (cfg.RERANK_PROVIDER || '').toLowerCase()
  if (tirOn && hasConfigValue(cfg, 'TIR_API_KEY') === false) {
    return 'TIR requires TIR_API_KEY.'
  }
  if (tirOn && hasConfigValue(cfg, 'TIR_EMBED_URL') === false) {
    return 'TIR requires TIR_EMBED_URL.'
  }
  if (requiresGeminiApiKey(embed, rerank) && hasConfigValue(cfg, 'GEMINI_API_KEY') === false) {
    return 'Gemini requires GEMINI_API_KEY.'
  }
  if (rerank === 'jina' && hasConfigValue(cfg, 'JINA_API_KEY') === false) {
    return 'Jina rerank requires JINA_API_KEY.'
  }
  return null
}

function validateCloudStack(cfg) {
  const tirOn = parseConfigFlag(cfg.TIR_ENABLED)
  const embedError = validateCloudEmbeddingStack(cfg, tirOn)
  if (embedError) {
    return embedError
  }
  const rerankError = validateCloudRerankStack(cfg, tirOn)
  if (rerankError) {
    return rerankError
  }
  return validateCloudProviderKeys(cfg, tirOn)
}

export function validateSettingsBeforeSave(cfg) {
  const cloudOn = parseConfigFlag(cfg.CLOUD_INFERENCE_ENABLED)
  const llmError = validateLlmProvider(cfg, cloudOn)
  if (llmError) {
    return llmError
  }
  if (cloudOn) {
    return validateCloudStack(cfg)
  }
  return null
}
