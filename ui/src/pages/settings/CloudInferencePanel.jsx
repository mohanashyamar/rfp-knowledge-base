import PropTypes from 'prop-types'
import { FieldLabel, SectionLabel, Input, Select } from './settings-ui'
import { settingsFieldId } from './settings-field-id'
import { CLOUD_INDEX_NOTE } from './inference-stack'
import {
  cloudPathButtonClass,
  cloudRerankProviderAfterGeminiPath,
  configFlagFromCheckbox,
  geminiDemoChecked,
  geminiModelListOrDefault,
  geminiRerankSelectValue,
  isGeminiRerankProvider,
  isJinaRerankProvider,
  tirRerankSelectValue,
} from '../../utils/ui-helpers'

const CLOUD_PATH_TIR = 'tir'
const CLOUD_PATH_GEMINI = 'gemini'

const cfgPropType = PropTypes.object.isRequired
const setPropType = PropTypes.func.isRequired
const setCfgPropType = PropTypes.func.isRequired

const geminiStatePropType = PropTypes.shape({
  geminiDemoEnabled: PropTypes.bool.isRequired,
  geminiEmbeddingModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  geminiRerankModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  loadingGeminiModels: PropTypes.bool.isRequired,
  geminiModelError: PropTypes.string.isRequired,
})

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
      RERANK_PROVIDER: cloudRerankProviderAfterGeminiPath(prev.RERANK_PROVIDER),
    }))
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-sky-800 bg-sky-50 border border-sky-200 rounded-lg px-3 py-2 leading-relaxed">
        <strong className="font-medium">Cloud testing stack</strong> — {CLOUD_INDEX_NOTE}
      </p>
      <div>
        <SectionLabel>Cloud provider path</SectionLabel>
        <div className="flex flex-wrap gap-2 mt-1">
          <PathButton
            label="TIR (E2E Networks)"
            selected={tirOn}
            onClick={() => handleCloudPathChange(CLOUD_PATH_TIR)}
          />
          <PathButton
            label="Gemini + Jina"
            selected={cloudPath === CLOUD_PATH_GEMINI}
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

CloudInferencePanel.propTypes = {
  cfg: cfgPropType,
  set: setPropType,
  setCfg: setCfgPropType,
  geminiState: geminiStatePropType,
}

function PathButton({ label, selected, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 text-xs font-medium rounded-lg border ${cloudPathButtonClass(selected)}`}
    >
      {label}
    </button>
  )
}

PathButton.propTypes = {
  label: PropTypes.string.isRequired,
  selected: PropTypes.bool.isRequired,
  onClick: PropTypes.func.isRequired,
}

function TirSection({ cfg, set, useTirRerank }) {
  const rerankProvider = (cfg.RERANK_PROVIDER || 'gemini').toLowerCase()
  return (
    <div className="space-y-4 pl-1 border-l-2 border-sky-200">
      <div>
        <FieldLabel fieldKey="TIR_API_KEY">TIR API key</FieldLabel>
        <Input fieldKey="TIR_API_KEY" type="password" value={cfg.TIR_API_KEY} onChange={v => set('TIR_API_KEY', v)}
          placeholder="eyJhbGci…" monospace />
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <FieldLabel fieldKey="TIR_EMBED_URL" hint="embedding">Embed endpoint URL</FieldLabel>
          <Input fieldKey="TIR_EMBED_URL" value={cfg.TIR_EMBED_URL} onChange={v => set('TIR_EMBED_URL', v)}
            placeholder="https://infer…/v1" monospace />
        </div>
        <div>
          <FieldLabel fieldKey="TIR_RERANKER_URL" hint="reranking">Rerank endpoint URL</FieldLabel>
          <Input fieldKey="TIR_RERANKER_URL" value={cfg.TIR_RERANKER_URL} onChange={v => set('TIR_RERANKER_URL', v)}
            placeholder="https://infer…/v1" monospace />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <FieldLabel fieldKey="EMBEDDING_MODEL" hint="TIR model id">Embedding model</FieldLabel>
          <Input fieldKey="EMBEDDING_MODEL" value={cfg.EMBEDDING_MODEL} onChange={v => set('EMBEDDING_MODEL', v)}
            placeholder="Qwen/Qwen3-Embedding-0.6B" />
        </div>
        <div>
          <FieldLabel fieldKey="RERANKER_MODEL" hint="TIR model id">Reranker model</FieldLabel>
          <Input fieldKey="RERANKER_MODEL" value={cfg.RERANKER_MODEL} onChange={v => set('RERANKER_MODEL', v)}
            placeholder="Qwen/Qwen3-Reranker-0.6B" />
        </div>
      </div>
      <div>
        <FieldLabel fieldKey="RERANK_PROVIDER">Rerank via</FieldLabel>
        <Select
          fieldKey="RERANK_PROVIDER"
          value={tirRerankSelectValue(useTirRerank, cfg.RERANK_PROVIDER)}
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
      {isGeminiRerankProvider(rerankProvider) && (
        <GeminiKeyFields cfg={cfg} set={set} />
      )}
      {isJinaRerankProvider(rerankProvider) && (
        <div>
          <FieldLabel fieldKey="JINA_API_KEY">Jina API key</FieldLabel>
          <Input fieldKey="JINA_API_KEY" type="password" value={cfg.JINA_API_KEY} onChange={v => set('JINA_API_KEY', v)}
            placeholder="jina_…" monospace />
        </div>
      )}
    </div>
  )
}

TirSection.propTypes = {
  cfg: cfgPropType,
  set: setPropType,
  useTirRerank: PropTypes.bool.isRequired,
}

function GeminiJinaSection({
  cfg, set, setCfg, geminiDemoEnabled, geminiEmbeddingModels, geminiRerankModels,
  loadingGeminiModels, geminiModelError,
}) {
  const rerankProvider = (cfg.RERANK_PROVIDER || 'gemini').toLowerCase()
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
          <FieldLabel fieldKey="GEMINI_EMBEDDING_MODEL">Embedding model (Gemini)</FieldLabel>
          <Select
            fieldKey="GEMINI_EMBEDDING_MODEL"
            value={cfg.GEMINI_EMBEDDING_MODEL || cfg.EMBEDDING_MODEL || 'gemini-embedding-2'}
            onChange={v => {
              set('GEMINI_EMBEDDING_MODEL', v)
              set('EMBEDDING_MODEL', v)
              set('EMBEDDING_PROVIDER', 'gemini')
            }}
            options={geminiModelListOrDefault(geminiEmbeddingModels, 'gemini-embedding-2').map(m => ({
              value: m, label: m,
            }))}
          />
        </div>
        <div>
          <FieldLabel fieldKey="RERANK_PROVIDER">Rerank provider</FieldLabel>
          <Select
            fieldKey="RERANK_PROVIDER"
            value={geminiRerankSelectValue(rerankProvider)}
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
        {isJinaRerankProvider(rerankProvider) ? (
          <>
            <FieldLabel fieldKey="JINA_RERANK_MODEL">Rerank model</FieldLabel>
            <Input
              fieldKey="JINA_RERANK_MODEL"
              value={cfg.JINA_RERANK_MODEL || cfg.RERANKER_MODEL}
              onChange={v => {
                set('JINA_RERANK_MODEL', v)
                set('RERANKER_MODEL', v)
              }}
              placeholder="jina-reranker-v2-base-multilingual"
            />
          </>
        ) : (
          <>
            <FieldLabel fieldKey="GEMINI_RERANK_MODEL">Rerank model</FieldLabel>
            <Select
              fieldKey="GEMINI_RERANK_MODEL"
              value={cfg.GEMINI_RERANK_MODEL || cfg.RERANKER_MODEL}
              onChange={v => {
                set('GEMINI_RERANK_MODEL', v)
                set('RERANKER_MODEL', v)
              }}
              options={geminiModelListOrDefault(geminiRerankModels, 'gemini-1.5-flash').map(m => ({
                value: m, label: m,
              }))}
            />
          </>
        )}
      </div>
      {isJinaRerankProvider(rerankProvider) && (
        <div>
          <FieldLabel fieldKey="JINA_API_KEY">Jina API key</FieldLabel>
          <Input fieldKey="JINA_API_KEY" type="password" value={cfg.JINA_API_KEY} onChange={v => set('JINA_API_KEY', v)}
            placeholder="jina_…" monospace />
        </div>
      )}
    </div>
  )
}

GeminiJinaSection.propTypes = {
  cfg: cfgPropType,
  set: setPropType,
  setCfg: setCfgPropType,
  geminiDemoEnabled: PropTypes.bool.isRequired,
  geminiEmbeddingModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  geminiRerankModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  loadingGeminiModels: PropTypes.bool.isRequired,
  geminiModelError: PropTypes.string.isRequired,
}

function GeminiKeyFields({ cfg, set }) {
  const geminiDemoFieldId = settingsFieldId('GEMINI_ENABLE_DEMO')
  return (
    <div className="space-y-3">
      <label htmlFor={geminiDemoFieldId} className="flex items-center gap-2 text-xs text-slate-600">
        <input
          id={geminiDemoFieldId}
          type="checkbox"
          checked={geminiDemoChecked(cfg)}
          onChange={(e) => set('GEMINI_ENABLE_DEMO', configFlagFromCheckbox(e.target.checked))}
          className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
        />
        <span>Enable Gemini API</span>
      </label>
      <div>
        <FieldLabel fieldKey="GEMINI_API_KEY">Gemini API key</FieldLabel>
        <Input fieldKey="GEMINI_API_KEY" type="password" value={cfg.GEMINI_API_KEY} onChange={v => set('GEMINI_API_KEY', v)}
          placeholder="AIza…" monospace />
      </div>
    </div>
  )
}

GeminiKeyFields.propTypes = {
  cfg: cfgPropType,
  set: setPropType,
}
