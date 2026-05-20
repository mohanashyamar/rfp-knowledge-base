import { useState, useEffect, useRef } from 'react'
import { useInferenceStack } from '../context/InferenceStackContext'
import { buildSavePayloadDirty } from './settings/settings-keys'
import { Card, Label, Input, Select, Toast } from './settings/settings-ui'
import { InferenceBackendCard } from './settings/InferenceBackendCard'
import { InferenceStackBanner } from './settings/InferenceStackBanner'
import { RetrievalSettingsCard } from './settings/RetrievalSettingsCard'
import { SETTINGS_NAV_EVENT } from './settings/settings-navigation'
import { activeIndexHint } from './settings/inference-stack'
import { applyLocalStackPreset } from './settings/inference-presets'

const PROVIDER_HINTS = {
  openai:    { model: 'gpt-4o',                    baseUrl: '' },
  anthropic: { model: 'claude-opus-4-7',            baseUrl: '' },
  groq:      { model: 'llama-3.3-70b-versatile',   baseUrl: '' },
  gemini:    { model: 'gemini-1.5-flash',           baseUrl: '' },
  ollama:    { model: 'llama3.2',                   baseUrl: 'http://localhost:11434' },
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
  const [cfg, setCfg]                   = useState({})
  const [baselineCfg, setBaselineCfg]   = useState({})
  const [loading, setLoading]           = useState(true)
  const [loadError, setLoadError]       = useState(null)
  const [saving, setSaving]             = useState(false)
  const [toast, setToast]               = useState(null)
  const [expandRetrieval, setExpandRetrieval] = useState(false)
  const [restartRequired, setNeedRestart] = useState(false)
  const [restarting, setRestarting]     = useState(false)
  const [geminiEmbeddingModels, setGeminiEmbeddingModels] = useState([])
  const [geminiRerankModels, setGeminiRerankModels] = useState([])
  const [geminiChatModels, setGeminiChatModels] = useState([])
  const [loadingGeminiModels, setLoadingGeminiModels] = useState(false)
  const [geminiModelError, setGeminiModelError] = useState('')
  const [saveInfo, setSaveInfo] = useState(null)

  useEffect(() => {
    const onSettingsNav = (e) => {
      if (e.detail?.expandRetrieval) setExpandRetrieval(true)
      if (e.detail?.switchToLocal) {
        setCfg(prev => applyLocalStackPreset(prev))
      }
      if (e.detail?.openInferenceStack) {
        stackRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }
    }
    window.addEventListener(SETTINGS_NAV_EVENT, onSettingsNav)
    return () => window.removeEventListener(SETTINGS_NAV_EVENT, onSettingsNav)
  }, [])

  useEffect(() => {
    if (contextLoading) return
    if (contextLoadError) {
      setLoadError(contextLoadError)
      setLoading(false)
      return
    }
    if (contextCfg && Object.keys(contextCfg).length > 0) {
      setCfg(contextCfg)
      setBaselineCfg(contextCfg)
      setLoadError(null)
    }
    setLoading(false)
  }, [contextLoading, contextLoadError, contextCfg])

  const fetchGeminiModels = async () => {
    const cloudOn = (cfg.CLOUD_INFERENCE_ENABLED || 'false').toLowerCase() === 'true'
    const isDemoEnabled = (cfg.GEMINI_ENABLE_DEMO || 'false').toLowerCase() === 'true'
    if (!cloudOn || !isDemoEnabled || !cfg.GEMINI_API_KEY) {
      setGeminiEmbeddingModels([])
      setGeminiRerankModels([])
      setGeminiChatModels([])
      setGeminiModelError('')
      return
    }
    setLoadingGeminiModels(true)
    setGeminiModelError('')
    try {
      const kinds = ['embedding', 'reranking', 'chat']
      const responses = await Promise.all(
        kinds.map(kind => fetch('/api/providers/gemini-models', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ api_key: cfg.GEMINI_API_KEY, kind }),
        }).then(res => res.json()))
      )
      const [embeddingData, rerankData, chatData] = responses
      setGeminiEmbeddingModels(embeddingData.models || [])
      setGeminiRerankModels(rerankData.models || [])
      setGeminiChatModels(chatData.models || [])
      const errors = [embeddingData.error, rerankData.error, chatData.error].filter(Boolean)
      setGeminiModelError(errors[0] || '')
    } catch (err) {
      setGeminiModelError(String(err))
    }
    setLoadingGeminiModels(false)
  }

  useEffect(() => {
    fetchGeminiModels()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cfg.CLOUD_INFERENCE_ENABLED, cfg.GEMINI_ENABLE_DEMO, cfg.GEMINI_API_KEY])

  const set = (key, val) => setCfg(prev => ({ ...prev, [key]: val }))

  const handleProviderChange = (provider) => {
    const hint = PROVIDER_HINTS[provider]
    setCfg(prev => ({
      ...prev,
      LLM_PROVIDER: provider,
      LLM_MODEL: provider === 'gemini'
        ? (prev.GEMINI_CHAT_MODEL || prev.LLM_MODEL || (hint?.model ?? ''))
        : (prev.LLM_MODEL || (hint?.model ?? '')),
      LLM_BASE_URL: prev.LLM_BASE_URL || (hint?.baseUrl ?? ''),
    }))
  }

  const handleSave = async () => {
    const cloudOn = (cfg.CLOUD_INFERENCE_ENABLED || 'false').toLowerCase() === 'true'
    const llmProvider = (cfg.LLM_PROVIDER || '').toLowerCase()
    if (llmProvider) {
      const cloudLlms = ['openai', 'anthropic', 'groq', 'gemini']
      if (cloudOn && llmProvider === 'ollama') {
        showToast('error', 'Ollama is not allowed when cloud inference is enabled.')
        return
      }
      if (!cloudOn && cloudLlms.includes(llmProvider)) {
        showToast('error', 'Cloud LLM providers require cloud inference to be enabled. Use Ollama or leave LLM disabled.')
        return
      }
    }
    if (cloudOn) {
      const tirOn = (cfg.TIR_ENABLED || 'false').toLowerCase() === 'true'
      const embed = (cfg.EMBEDDING_PROVIDER || '').toLowerCase()
      const rerank = (cfg.RERANK_PROVIDER || '').toLowerCase()
      if (!tirOn && embed !== 'gemini') {
        showToast('error', 'Cloud stack requires TIR or Gemini embedding.')
        return
      }
      if (!tirOn && rerank === 'local') {
        showToast('error', 'Cloud stack requires Gemini or Jina reranking (not local).')
        return
      }
      if (tirOn && !cfg.TIR_API_KEY) {
        showToast('error', 'TIR requires TIR_API_KEY.')
        return
      }
      if (tirOn && !cfg.TIR_EMBED_URL) {
        showToast('error', 'TIR requires TIR_EMBED_URL.')
        return
      }
      if ((embed === 'gemini' || rerank === 'gemini') && !cfg.GEMINI_API_KEY) {
        showToast('error', 'Gemini requires GEMINI_API_KEY.')
        return
      }
      if (rerank === 'jina' && !cfg.JINA_API_KEY) {
        showToast('error', 'Jina rerank requires JINA_API_KEY.')
        return
      }
    }
    setSaving(true)
    try {
      const r = await fetch('/api/config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ updates: buildSavePayloadDirty(cfg, baselineCfg) }),
      })
      if (r.ok) {
        const data = await r.json()
        setSaveInfo(data)
        setBaselineCfg(prev => ({ ...prev, ...cfg }))
        await refreshConfig()
        if (data.restart_required) {
          setNeedRestart(true)
          showToast('success', `Settings saved — restart required (${(data.restart_required_keys || []).join(', ') || 'model settings'}).`)
        } else if (data.reingest_recommended) {
          showToast('success', data.applied_live
            ? 'Settings saved and applied live. Re-run ingest for chunk changes to take effect.'
            : 'Settings saved. Re-run ingest for chunk changes to take effect.')
        } else if (data.applied_live) {
          showToast('success', 'Settings saved and applied live.')
        } else if ((data.changed_keys || []).length === 0) {
          showToast('success', 'No changes to save.')
        } else {
          showToast('success', 'Settings saved.')
        }
      } else {
        const err = await r.json().catch(() => ({}))
        showToast('error', err.detail || 'Save failed.')
      }
    } catch {
      showToast('error', 'Cannot reach API. Is the server running?')
    }
    setSaving(false)
  }

  const handleRestart = async (scope = 'api') => {
    setRestarting(true)
    const restartEndpoint = scope === 'all' ? '/api/config/restart-all' : '/api/config/restart'
    await fetch(restartEndpoint, { method: 'POST' }).catch(() => {})
    let attempts = 0
    const poll = setInterval(async () => {
      attempts++
      if (attempts > 30) {
        clearInterval(poll)
        setRestarting(false)
        showToast('error', 'Services did not come back in time — check app.py output.')
        return
      }
      try {
        const r = await fetch('/api/health')
        if (r.ok) {
          clearInterval(poll)
          setRestarting(false)
          setNeedRestart(false)
          await refreshConfig()
          showToast('success', scope === 'all' ? 'API + MCP restart requested and API is back.' : 'API restarted with new settings.')
        }
      } catch { /* still starting */ }
    }, 2000)
  }

  const showToast = (type, msg) => {
    setToast({ type, msg })
    setTimeout(() => setToast(null), 5000)
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-slate-400 text-sm py-12 justify-center">
        <div className="w-4 h-4 border-2 border-slate-200 border-t-indigo-500 rounded-full animate-spin" />
        Loading settings…
      </div>
    )
  }

  if (loadError || !cfg || Object.keys(cfg).length === 0) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl px-5 py-4 text-sm text-red-800">
        {loadError || 'No configuration loaded.'}
      </div>
    )
  }

  const cloudOn = (cfg.CLOUD_INFERENCE_ENABLED || 'false').toLowerCase() === 'true'
  const provider = cfg.LLM_PROVIDER || ''
  const llmProviderOptions = cloudOn
    ? [
        { value: '', label: 'Disabled (retrieval only)' },
        { value: 'openai', label: 'OpenAI' },
        { value: 'anthropic', label: 'Anthropic' },
        { value: 'groq', label: 'Groq' },
        { value: 'gemini', label: 'Google Gemini' },
      ]
    : [
        { value: '', label: 'Disabled (search only)' },
        { value: 'ollama', label: 'Ollama (local)' },
      ]
  const showBaseUrl = provider === 'ollama' || cfg.LLM_BASE_URL
  const geminiState = {
    geminiDemoEnabled: (cfg.GEMINI_ENABLE_DEMO || 'false').toLowerCase() === 'true',
    geminiEmbeddingModels,
    geminiRerankModels,
    loadingGeminiModels,
    geminiModelError,
  }

  return (
    <div className="space-y-5">
      <Toast toast={toast} />

      {restartRequired && !restarting && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl px-5 py-4 flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold text-amber-800">Restart required</p>
            <p className="text-xs text-amber-600 mt-0.5">
              Model/backend changes take effect after the API restarts.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => handleRestart('api')}
              className="px-4 py-2 bg-amber-600 text-white text-sm font-medium rounded-lg hover:bg-amber-700 transition-colors whitespace-nowrap"
            >
              Restart API
            </button>
            <button
              onClick={() => handleRestart('all')}
              className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 transition-colors whitespace-nowrap"
            >
              Restart API + MCP
            </button>
          </div>
        </div>
      )}

      {saveInfo && (
        <div className="bg-slate-50 border border-slate-200 rounded-xl px-5 py-4">
          <p className="text-sm font-semibold text-slate-800">Last save result</p>
          <p className="text-xs text-slate-600 mt-1">
            Changed keys: {(saveInfo.changed_keys || []).join(', ') || 'None'}
          </p>
          {saveInfo.applied_live && (
            <p className="text-xs text-emerald-700 mt-1">Applied live (no restart needed).</p>
          )}
          {saveInfo.restart_required && (
            <p className="text-xs text-amber-700 mt-1">
              Restart required keys: {(saveInfo.restart_required_keys || []).join(', ')}
            </p>
          )}
          {saveInfo.reingest_recommended && (
            <p className="text-xs text-indigo-700 mt-1">
              Re-ingest recommended: {(saveInfo.reingest_recommended_keys || []).join(', ')}
            </p>
          )}
        </div>
      )}

      {restarting && (
        <div className="bg-indigo-50 border border-indigo-200 rounded-xl px-5 py-4 flex items-center gap-3">
          <div className="w-4 h-4 border-2 border-indigo-200 border-t-indigo-500 rounded-full animate-spin flex-shrink-0" />
          <div>
            <p className="text-sm font-semibold text-indigo-800">Restarting API…</p>
          </div>
        </div>
      )}

      {!shellCloudOn && <InferenceStackBanner cfg={cfg} className="mb-1" />}

      <InferenceBackendCard
        cfg={cfg}
        setCfg={setCfg}
        set={set}
        geminiState={geminiState}
        stackRef={stackRef}
      />

      <Card
        title={cloudOn ? 'Answer generation (cloud stack)' : 'Answer generation (local stack)'}
        description={cloudOn
          ? 'Cloud LLMs only — OpenAI, Anthropic, Groq, or Gemini. Ollama is not available in cloud mode.'
          : 'Local LLM only — Ollama or disabled. Cloud LLMs require switching to the cloud stack above.'}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Provider</Label>
              <Select
                value={provider}
                onChange={handleProviderChange}
                options={llmProviderOptions}
              />
            </div>
            <div>
              <Label>Model</Label>
              {provider === 'gemini' ? (
                <Select
                  value={cfg.GEMINI_CHAT_MODEL || cfg.LLM_MODEL}
                  onChange={v => {
                    set('GEMINI_CHAT_MODEL', v)
                    set('LLM_MODEL', v)
                  }}
                  options={(geminiChatModels.length ? geminiChatModels : [cfg.GEMINI_CHAT_MODEL || 'gemini-1.5-flash']).map(modelName => ({
                    value: modelName, label: modelName,
                  }))}
                />
              ) : (
                <Input value={cfg.LLM_MODEL} onChange={v => set('LLM_MODEL', v)}
                  placeholder={PROVIDER_HINTS[provider]?.model || 'model-name'} />
              )}
            </div>
          </div>
          <div>
            <Label>{provider === 'ollama' ? 'API Key (not required)' : 'API Key'}</Label>
            <Input type="password" value={cfg.LLM_API_KEY} onChange={v => set('LLM_API_KEY', v)}
              placeholder={provider === 'ollama' ? 'Leave empty for local Ollama' : 'sk-…'} monospace />
          </div>
          {showBaseUrl && (
            <div>
              <Label hint="optional override">Base URL</Label>
              <Input value={cfg.LLM_BASE_URL} onChange={v => set('LLM_BASE_URL', v)}
                placeholder={PROVIDER_HINTS[provider]?.baseUrl || 'https://…'} monospace />
            </div>
          )}
          <div>
            <Label hint="max completion tokens">Max output tokens (generate)</Label>
            <Input
              type="number"
              value={cfg.LLM_MAX_OUTPUT_TOKENS ?? '8192'}
              onChange={v => set('LLM_MAX_OUTPUT_TOKENS', v)}
              step="512"
              min="256"
              max="200000"
            />
          </div>
        </div>
      </Card>

      <RetrievalSettingsCard
        cfg={cfg}
        setCfg={setCfg}
        set={set}
        cloudMode={cloudOn}
        defaultExpanded={!cloudOn && expandRetrieval}
      />

      <Card
        title="Vector index"
        description={cloudOn
          ? 'Cloud mode uses vector_db_cloud / rfp_knowledge_cloud (configured in core/config.py).'
          : 'Local mode uses vector_db and the collection name below.'}
      >
        {cloudOn ? (
          <p className="text-xs text-slate-600 font-mono bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
            {activeIndexHint(cfg)}
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Collection name</Label>
              <Input value={cfg.COLLECTION_NAME} onChange={v => set('COLLECTION_NAME', v)}
                placeholder="rfp_knowledge" />
            </div>
          </div>
        )}
      </Card>

      <div className="flex justify-end gap-3 pt-1 pb-6">
        <p className="text-xs text-slate-400 self-center">
          {restartRequired ? 'Restart required — use buttons above.' : 'Settings from this page are written to .env'}
        </p>
        <button
          onClick={handleSave}
          disabled={saving}
          className="px-5 py-2.5 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
        >
          {saving ? 'Saving…' : 'Save Settings'}
        </button>
      </div>
    </div>
  )
}
