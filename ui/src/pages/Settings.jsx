import { useState, useEffect, useRef } from 'react'
import { useInferenceStack } from '../context/InferenceStackContext'
import { buildSavePayloadDirty } from './settings/settings-keys'
import { SETTINGS_NAV_EVENT } from './settings/settings-navigation'
import { applyLocalStackPreset } from './settings/inference-presets'
import {
  SettingsEmptyConfig,
  SettingsFormView,
  SettingsLoadError,
  SettingsLoadingState,
} from './settings/settings-views'
import {
  buildLlmProviderOptions,
  parseConfigFlag,
  resolveLlmModelForProvider,
  resolveSettingsSaveToastMessage,
  validateSettingsBeforeSave,
  hasLoadedSettings,
} from '../utils/ui-helpers'

const PROVIDER_HINTS = {
  openai:    { model: 'gpt-4o',                    baseUrl: '' },
  anthropic: { model: 'claude-opus-4-7',            baseUrl: '' },
  groq:      { model: 'llama-3.3-70b-versatile',   baseUrl: '' },
  gemini:    { model: 'gemini-1.5-flash',           baseUrl: '' },
  ollama:    { model: 'llama3.2',                   baseUrl: 'http://localhost:11434' },
}

function answerGenerationCardTitle(cloudOn) {
  if (cloudOn) {
    return 'Answer generation (cloud stack)'
  }
  return 'Answer generation (local stack)'
}

function answerGenerationCardDescription(cloudOn) {
  if (cloudOn) {
    return 'Cloud LLMs only — OpenAI, Anthropic, Groq, or Gemini. Ollama is not available in cloud mode.'
  }
  return 'Local LLM only — Ollama or disabled. Cloud LLMs require switching to the cloud stack above.'
}

function vectorIndexCardDescription(cloudOn) {
  if (cloudOn) {
    return 'Cloud mode uses vector_db_cloud / rfp_knowledge_cloud (configured in core/config.py).'
  }
  return 'Local mode uses vector_db and the collection name below.'
}

function llmApiKeyLabel(provider) {
  if (provider === 'ollama') {
    return 'API Key (not required)'
  }
  return 'API Key'
}

function llmApiKeyPlaceholder(provider) {
  if (provider === 'ollama') {
    return 'Leave empty for local Ollama'
  }
  return 'sk-…'
}

function restartSuccessMessage(scope) {
  if (scope === 'all') {
    return 'API + MCP restart requested and API is back.'
  }
  return 'API restarted with new settings.'
}

function settingsFooterHint(restartRequired) {
  if (restartRequired) {
    return 'Restart required — use buttons above.'
  }
  return 'Settings from this page are written to .env'
}

function saveButtonLabel(saving) {
  if (saving) {
    return 'Saving…'
  }
  return 'Save Settings'
}

async function loadGeminiModels(cfg, setters) {
  const cloudOn = parseConfigFlag(cfg.CLOUD_INFERENCE_ENABLED)
  const isDemoEnabled = parseConfigFlag(cfg.GEMINI_ENABLE_DEMO)
  const canFetchGemini = cloudOn && isDemoEnabled && cfg.GEMINI_API_KEY
  if (canFetchGemini) {
    setters.setLoadingGeminiModels(true)
    setters.setGeminiModelError('')
    try {
      const kinds = ['embedding', 'reranking', 'chat']
      const responses = await Promise.all(
        kinds.map((kind) => fetch('/api/providers/gemini-models', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ api_key: cfg.GEMINI_API_KEY, kind }),
        }).then((res) => res.json())),
      )
      const [embeddingData, rerankData, chatData] = responses
      setters.setGeminiEmbeddingModels(embeddingData.models || [])
      setters.setGeminiRerankModels(rerankData.models || [])
      setters.setGeminiChatModels(chatData.models || [])
      const firstError = [embeddingData.error, rerankData.error, chatData.error].find(Boolean)
      setters.setGeminiModelError(firstError || '')
    } catch (err) {
      setters.setGeminiModelError(String(err))
    }
    setters.setLoadingGeminiModels(false)
    return
  }
  setters.setGeminiEmbeddingModels([])
  setters.setGeminiRerankModels([])
  setters.setGeminiChatModels([])
  setters.setGeminiModelError('')
}

function applyContextConfigSync(contextLoading, contextLoadError, contextCfg, setters) {
  if (contextLoading) {
    return
  }
  if (contextLoadError) {
    setters.setLoadError(contextLoadError)
    setters.setLoading(false)
    return
  }
  if (contextCfg && Object.keys(contextCfg).length > 0) {
    setters.setCfg(contextCfg)
    setters.setBaselineCfg(contextCfg)
    setters.setLoadError(null)
  }
  setters.setLoading(false)
}

async function saveSettingsConfig({ cfg, baselineCfg, refreshConfig, showToast, setSaving, setSaveInfo, setBaselineCfg, setRestartRequired }) {
  const validationError = validateSettingsBeforeSave(cfg)
  if (validationError) {
    showToast('error', validationError)
    return
  }
  setSaving(true)
  try {
    const response = await fetch('/api/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ updates: buildSavePayloadDirty(cfg, baselineCfg) }),
    })
    if (response.ok) {
      const data = await response.json()
      setSaveInfo(data)
      setBaselineCfg((prev) => ({ ...prev, ...cfg }))
      await refreshConfig()
      const toastMessage = resolveSettingsSaveToastMessage(data)
      if (data.restart_required) {
        setRestartRequired(true)
      }
      showToast(toastMessage.type, toastMessage.msg)
    } else {
      const err = await response.json().catch(() => ({}))
      showToast('error', err.detail || 'Save failed.')
    }
  } catch {
    showToast('error', 'Cannot reach API. Is the server running?')
  }
  setSaving(false)
}

async function restartSettingsServices(scope, { refreshConfig, showToast, setRestarting, setRestartRequired }) {
  setRestarting(true)
  const restartEndpoint = scope === 'all' ? '/api/config/restart-all' : '/api/config/restart'
  await fetch(restartEndpoint, { method: 'POST' }).catch(() => {})
  let attempts = 0
  const poll = setInterval(async () => {
    attempts += 1
    if (attempts > 30) {
      clearInterval(poll)
      setRestarting(false)
      showToast('error', 'Services did not come back in time — check app.py output.')
      return
    }
    try {
      const response = await fetch('/api/health')
      if (response.ok) {
        clearInterval(poll)
        setRestarting(false)
        setRestartRequired(false)
        await refreshConfig()
        showToast('success', restartSuccessMessage(scope))
      }
    } catch { /* still starting */ }
  }, 2000)
}

function handleSettingsNavigation(event, { stackRef, setExpandRetrieval, setCfg }) {
  if (event.detail?.expandRetrieval) {
    setExpandRetrieval(true)
  }
  if (event.detail?.switchToLocal) {
    setCfg((prev) => applyLocalStackPreset(prev))
  }
  if (event.detail?.openInferenceStack) {
    stackRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

export default function Settings() {
  const {
    cfg: contextCfg,
    loading: contextLoading,
    loadError: contextLoadError,
    isCloudStack: shellCloudOn,
    refreshConfig,
  } = useInferenceStack()
  const stackRef = useRef(null)
  const [cfg, setCfg] = useState({})
  const [baselineCfg, setBaselineCfg] = useState({})
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState(null)
  const [expandRetrieval, setExpandRetrieval] = useState(false)
  const [restartRequired, setRestartRequired] = useState(false)
  const [restarting, setRestarting] = useState(false)
  const [geminiEmbeddingModels, setGeminiEmbeddingModels] = useState([])
  const [geminiRerankModels, setGeminiRerankModels] = useState([])
  const [geminiChatModels, setGeminiChatModels] = useState([])
  const [loadingGeminiModels, setLoadingGeminiModels] = useState(false)
  const [geminiModelError, setGeminiModelError] = useState('')
  const [saveInfo, setSaveInfo] = useState(null)

  useEffect(() => {
    const onSettingsNav = (event) => {
      handleSettingsNavigation(event, { stackRef, setExpandRetrieval, setCfg })
    }
    globalThis.addEventListener(SETTINGS_NAV_EVENT, onSettingsNav)
    return () => globalThis.removeEventListener(SETTINGS_NAV_EVENT, onSettingsNav)
  }, [])

  useEffect(() => {
    applyContextConfigSync(contextLoading, contextLoadError, contextCfg, {
      setLoadError,
      setLoading,
      setCfg,
      setBaselineCfg,
    })
  }, [contextLoading, contextLoadError, contextCfg])

  const fetchGeminiModels = async () => {
    await loadGeminiModels(cfg, {
      setGeminiEmbeddingModels,
      setGeminiRerankModels,
      setGeminiChatModels,
      setLoadingGeminiModels,
      setGeminiModelError,
    })
  }

  useEffect(() => {
    fetchGeminiModels()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cfg.CLOUD_INFERENCE_ENABLED, cfg.GEMINI_ENABLE_DEMO, cfg.GEMINI_API_KEY])

  const set = (key, val) => setCfg((prev) => ({ ...prev, [key]: val }))

  const handleProviderChange = (provider) => {
    const hint = PROVIDER_HINTS[provider]
    setCfg((prev) => ({
      ...prev,
      LLM_PROVIDER: provider,
      LLM_MODEL: resolveLlmModelForProvider(prev, provider, hint),
      LLM_BASE_URL: prev.LLM_BASE_URL || (hint?.baseUrl ?? ''),
    }))
  }

  const showToast = (type, msg) => {
    setToast({ type, msg })
    setTimeout(() => setToast(null), 5000)
  }

  const handleSave = () => saveSettingsConfig({
    cfg,
    baselineCfg,
    refreshConfig,
    showToast,
    setSaving,
    setSaveInfo,
    setBaselineCfg,
    setRestartRequired,
  })

  const handleRestart = (scope = 'api') => restartSettingsServices(scope, {
    refreshConfig,
    showToast,
    setRestarting,
    setRestartRequired,
  })

  if (loading) {
    return <SettingsLoadingState />
  }

  if (loadError) {
    return <SettingsLoadError message={loadError} />
  }

  if (hasLoadedSettings(cfg)) {
    const cloudOn = parseConfigFlag(cfg.CLOUD_INFERENCE_ENABLED)
    const provider = cfg.LLM_PROVIDER || ''
    const llmProviderOptions = buildLlmProviderOptions(cloudOn)
    const showBaseUrl = provider === 'ollama' || Boolean(cfg.LLM_BASE_URL)
    const geminiState = {
      geminiDemoEnabled: parseConfigFlag(cfg.GEMINI_ENABLE_DEMO),
      geminiEmbeddingModels,
      geminiRerankModels,
      loadingGeminiModels,
      geminiModelError,
    }

    return (
      <SettingsFormView
        toast={toast}
        restartRequired={restartRequired}
        restarting={restarting}
        saveInfo={saveInfo}
        shellCloudOn={shellCloudOn}
        cfg={cfg}
        setCfg={setCfg}
        set={set}
        geminiState={geminiState}
        stackRef={stackRef}
        cloudOn={cloudOn}
        provider={provider}
        llmProviderOptions={llmProviderOptions}
        showBaseUrl={showBaseUrl}
        geminiChatModels={geminiChatModels}
        expandRetrieval={expandRetrieval}
        providerHints={PROVIDER_HINTS}
        answerTitle={answerGenerationCardTitle(cloudOn)}
        answerDescription={answerGenerationCardDescription(cloudOn)}
        vectorDescription={vectorIndexCardDescription(cloudOn)}
        apiKeyLabel={llmApiKeyLabel(provider)}
        apiKeyPlaceholder={llmApiKeyPlaceholder(provider)}
        footerHint={settingsFooterHint(restartRequired)}
        saveLabel={saveButtonLabel(saving)}
        onProviderChange={handleProviderChange}
        onRestart={handleRestart}
        onSave={handleSave}
        saving={saving}
      />
    )
  }

  return <SettingsEmptyConfig />
}
