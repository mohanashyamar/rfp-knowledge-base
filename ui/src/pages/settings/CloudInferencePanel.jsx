import { Label, Input, Select } from './settings-ui'
import { CLOUD_INDEX_NOTE } from './inference-stack'

const CLOUD_PATH_TIR = 'tir'
const CLOUD_PATH_GEMINI = 'gemini'

function inferCloudPath(cfg) {
  if ((cfg.TIR_ENABLED || 'false').toLowerCase() === 'true') return CLOUD_PATH_TIR
  return CLOUD_PATH_GEMINI
}

export function CloudInferencePanel({ cfg, set, setCfg, geminiState }) {
  const {
    geminiDemoEnabled,
    geminiEmbeddingModels,
    geminiRerankModels,
    loadingGeminiModels,
    geminiModelError,
  } = geminiState
  const cloudPath = inferCloudPath(cfg)
  const tirOn = cloudPath === CLOUD_PATH_TIR
  const rerankProvider = (cfg.RERANK_PROVIDER || 'gemini').toLowerCase()
  const useTirRerank = tirOn && rerankProvider === 'local'

  const handleCloudPathChange = (path) => {
    if (path === CLOUD_PATH_TIR) {
      setCfg(prev => ({
        ...prev,
        TIR_ENABLED: 'true',
        GEMINI_ENABLE_DEMO: 'false',
        EMBEDDING_PROVIDER: 'gemini',
        RERANK_PROVIDER: 'local',
      }))
      return
    }
    setCfg(prev => ({
      ...prev,
      TIR_ENABLED: 'false',
      GEMINI_ENABLE_DEMO: 'true',
      EMBEDDING_PROVIDER: 'gemini',
      RERANK_PROVIDER: prev.RERANK_PROVIDER === 'local' ? 'gemini' : (prev.RERANK_PROVIDER || 'gemini'),
    }))
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-sky-800 bg-sky-50 border border-sky-200 rounded-lg px-3 py-2 leading-relaxed">
        <strong className="font-medium">Cloud testing stack</strong> — {CLOUD_INDEX_NOTE}
      </p>
      <div>
        <Label>Cloud provider path</Label>
        <div className="flex flex-wrap gap-2 mt-1">
          <PathButton
            label="TIR (E2E Networks)"
            selected={tirOn}
            onClick={() => handleCloudPathChange(CLOUD_PATH_TIR)}
          />
          <PathButton
            label="Gemini + Jina"
            selected={!tirOn}
            onClick={() => handleCloudPathChange(CLOUD_PATH_GEMINI)}
          />
        </div>
      </div>
      {tirOn ? (
        <TirSection cfg={cfg} set={set} useTirRerank={useTirRerank} />
      ) : (
        <GeminiJinaSection
          cfg={cfg}
          set={set}
          setCfg={setCfg}
          geminiDemoEnabled={geminiDemoEnabled}
          geminiEmbeddingModels={geminiEmbeddingModels}
          geminiRerankModels={geminiRerankModels}
          loadingGeminiModels={loadingGeminiModels}
          geminiModelError={geminiModelError}
        />
      )}
    </div>
  )
}

function PathButton({ label, selected, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 text-xs font-medium rounded-lg border ${
        selected
          ? 'bg-sky-600 text-white border-sky-600'
          : 'bg-white text-slate-700 border-slate-200 hover:border-sky-300'
      }`}
    >
      {label}
    </button>
  )
}

function TirSection({ cfg, set, useTirRerank }) {
  return (
    <div className="space-y-4 pl-1 border-l-2 border-sky-200">
      <div>
        <Label>TIR API key</Label>
        <Input type="password" value={cfg.TIR_API_KEY} onChange={v => set('TIR_API_KEY', v)}
          placeholder="eyJhbGci…" monospace />
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <Label hint="embedding">Embed endpoint URL</Label>
          <Input value={cfg.TIR_EMBED_URL} onChange={v => set('TIR_EMBED_URL', v)}
            placeholder="https://infer…/v1" monospace />
        </div>
        <div>
          <Label hint="reranking">Rerank endpoint URL</Label>
          <Input value={cfg.TIR_RERANKER_URL} onChange={v => set('TIR_RERANKER_URL', v)}
            placeholder="https://infer…/v1" monospace />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <Label hint="TIR model id">Embedding model</Label>
          <Input value={cfg.EMBEDDING_MODEL} onChange={v => set('EMBEDDING_MODEL', v)}
            placeholder="Qwen/Qwen3-Embedding-0.6B" />
        </div>
        <div>
          <Label hint="TIR model id">Reranker model</Label>
          <Input value={cfg.RERANKER_MODEL} onChange={v => set('RERANKER_MODEL', v)}
            placeholder="Qwen/Qwen3-Reranker-0.6B" />
        </div>
      </div>
      <div>
        <Label>Rerank via</Label>
        <Select
          value={useTirRerank ? 'tir' : (cfg.RERANK_PROVIDER || 'gemini')}
          onChange={v => {
            if (v === 'tir') {
              set('RERANK_PROVIDER', 'local')
              return
            }
            set('RERANK_PROVIDER', v)
            if (v === 'gemini' && cfg.GEMINI_API_KEY) {
              set('GEMINI_ENABLE_DEMO', 'true')
            }
          }}
          options={[
            { value: 'tir', label: 'TIR endpoint' },
            { value: 'gemini', label: 'Gemini API' },
            { value: 'jina', label: 'Jina API' },
          ]}
        />
      </div>
      {(cfg.RERANK_PROVIDER || '').toLowerCase() === 'gemini' && (
        <GeminiKeyFields cfg={cfg} set={set} />
      )}
      {(cfg.RERANK_PROVIDER || '').toLowerCase() === 'jina' && (
        <div>
          <Label>Jina API key</Label>
          <Input type="password" value={cfg.JINA_API_KEY} onChange={v => set('JINA_API_KEY', v)}
            placeholder="jina_…" monospace />
        </div>
      )}
    </div>
  )
}

function GeminiJinaSection({
  cfg, set, setCfg, geminiDemoEnabled, geminiEmbeddingModels, geminiRerankModels,
  loadingGeminiModels, geminiModelError,
}) {
  return (
    <div className="space-y-4 pl-1 border-l-2 border-sky-200">
      <GeminiKeyFields cfg={cfg} set={set} />
      {loadingGeminiModels && (
        <p className="text-xs text-slate-500">Fetching Gemini model lists…</p>
      )}
      {geminiModelError && (
        <p className="text-xs text-amber-600">Gemini models: {geminiModelError}</p>
      )}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <Label>Embedding model (Gemini)</Label>
          <Select
            value={cfg.GEMINI_EMBEDDING_MODEL || cfg.EMBEDDING_MODEL || 'gemini-embedding-2'}
            onChange={v => {
              set('GEMINI_EMBEDDING_MODEL', v)
              set('EMBEDDING_MODEL', v)
              set('EMBEDDING_PROVIDER', 'gemini')
            }}
            options={(geminiEmbeddingModels.length ? geminiEmbeddingModels : ['gemini-embedding-2']).map(m => ({
              value: m, label: m,
            }))}
          />
        </div>
        <div>
          <Label>Rerank provider</Label>
          <Select
            value={(cfg.RERANK_PROVIDER || 'gemini').toLowerCase() === 'jina' ? 'jina' : 'gemini'}
            onChange={v => {
              set('RERANK_PROVIDER', v)
              if (v === 'gemini' && geminiRerankModels.length > 0) {
                set('GEMINI_RERANK_MODEL', geminiRerankModels[0])
                set('RERANKER_MODEL', geminiRerankModels[0])
              } else if (v === 'jina') {
                set('RERANKER_MODEL', cfg.JINA_RERANK_MODEL || 'jina-reranker-v2-base-multilingual')
              }
            }}
            options={[
              { value: 'gemini', label: 'Gemini API' },
              { value: 'jina', label: 'Jina API' },
            ]}
          />
        </div>
      </div>
      <div>
        <Label>Rerank model</Label>
        {(cfg.RERANK_PROVIDER || 'gemini').toLowerCase() === 'jina' ? (
          <Input
            value={cfg.JINA_RERANK_MODEL || cfg.RERANKER_MODEL}
            onChange={v => {
              set('JINA_RERANK_MODEL', v)
              set('RERANKER_MODEL', v)
            }}
            placeholder="jina-reranker-v2-base-multilingual"
          />
        ) : (
          <Select
            value={cfg.GEMINI_RERANK_MODEL || cfg.RERANKER_MODEL}
            onChange={v => {
              set('GEMINI_RERANK_MODEL', v)
              set('RERANKER_MODEL', v)
            }}
            options={(geminiRerankModels.length ? geminiRerankModels : ['gemini-1.5-flash']).map(m => ({
              value: m, label: m,
            }))}
          />
        )}
      </div>
      {(cfg.RERANK_PROVIDER || '').toLowerCase() === 'jina' && (
        <div>
          <Label>Jina API key</Label>
          <Input type="password" value={cfg.JINA_API_KEY} onChange={v => set('JINA_API_KEY', v)}
            placeholder="jina_…" monospace />
        </div>
      )}
    </div>
  )
}

function GeminiKeyFields({ cfg, set }) {
  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-xs text-slate-600">
        <input
          type="checkbox"
          checked={(cfg.GEMINI_ENABLE_DEMO || 'false').toLowerCase() === 'true'}
          onChange={(e) => set('GEMINI_ENABLE_DEMO', e.target.checked ? 'true' : 'false')}
          className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
        />
        Enable Gemini API
      </label>
      <div>
        <Label>Gemini API key</Label>
        <Input type="password" value={cfg.GEMINI_API_KEY} onChange={v => set('GEMINI_API_KEY', v)}
          placeholder="AIza…" monospace />
      </div>
    </div>
  )
}
