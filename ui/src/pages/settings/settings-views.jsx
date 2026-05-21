import PropTypes from 'prop-types'
import { Card, FieldLabel, Input, Select, Toast } from './settings-ui'
import { InferenceBackendCard } from './InferenceBackendCard'
import { InferenceStackBanner } from './InferenceStackBanner'
import { RetrievalSettingsCard } from './RetrievalSettingsCard'
import { activeIndexHint } from './inference-stack'
import {
  buildGeminiChatModelOptions,
  retrievalCardDefaultExpanded,
  showRestartRequiredBanner,
} from '../../utils/ui-helpers'

const providerHintsPropType = PropTypes.objectOf(
  PropTypes.shape({
    model: PropTypes.string,
    baseUrl: PropTypes.string,
  }),
)

export function SettingsLoadingState() {
  return (
    <div className="flex items-center gap-2 text-slate-400 text-sm py-12 justify-center">
      <div className="w-4 h-4 border-2 border-slate-200 border-t-indigo-500 rounded-full animate-spin" />
      <span>Loading settings…</span>
    </div>
  )
}

export function SettingsLoadError({ message }) {
  return (
    <div className="bg-red-50 border border-red-200 rounded-xl px-5 py-4 text-sm text-red-800">
      {message}
    </div>
  )
}

SettingsLoadError.propTypes = {
  message: PropTypes.string.isRequired,
}

export function SettingsEmptyConfig() {
  return (
    <div className="bg-red-50 border border-red-200 rounded-xl px-5 py-4 text-sm text-red-800">
      No configuration loaded.
    </div>
  )
}

export function RestartRequiredBanner({ onRestart }) {
  return (
    <div className="bg-amber-50 border border-amber-200 rounded-xl px-5 py-4 flex items-center justify-between">
      <div>
        <p className="text-sm font-semibold text-amber-800">Restart required</p>
        <p className="text-xs text-amber-600 mt-0.5">
          Model/backend changes take effect after the API restarts.
        </p>
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => onRestart('api')}
          aria-label="Restart API server"
          className="px-4 py-2 bg-amber-600 text-white text-sm font-medium rounded-lg hover:bg-amber-700 transition-colors whitespace-nowrap"
        >
          Restart API
        </button>
        <button
          type="button"
          onClick={() => onRestart('all')}
          aria-label="Restart API and MCP server"
          className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 transition-colors whitespace-nowrap"
        >
          Restart API + MCP
        </button>
      </div>
    </div>
  )
}

RestartRequiredBanner.propTypes = {
  onRestart: PropTypes.func.isRequired,
}

export function SaveInfoBanner({ saveInfo }) {
  const changedKeys = (saveInfo.changed_keys || []).join(', ') || 'None'
  const restartKeys = (saveInfo.restart_required_keys || []).join(', ')
  const reingestKeys = (saveInfo.reingest_recommended_keys || []).join(', ')
  return (
    <div className="bg-slate-50 border border-slate-200 rounded-xl px-5 py-4">
      <p className="text-sm font-semibold text-slate-800">Last save result</p>
      <p className="text-xs text-slate-600 mt-1">
        Changed keys:
        {' '}
        {changedKeys}
      </p>
      {saveInfo.applied_live ? (
        <p className="text-xs text-emerald-700 mt-1">Applied live (no restart needed).</p>
      ) : null}
      {saveInfo.restart_required ? (
        <p className="text-xs text-amber-700 mt-1">
          Restart required keys:
          {' '}
          {restartKeys}
        </p>
      ) : null}
      {saveInfo.reingest_recommended ? (
        <p className="text-xs text-indigo-700 mt-1">
          Re-ingest recommended:
          {' '}
          {reingestKeys}
        </p>
      ) : null}
    </div>
  )
}

SaveInfoBanner.propTypes = {
  saveInfo: PropTypes.object.isRequired,
}

export function RestartingBanner() {
  return (
    <div className="bg-indigo-50 border border-indigo-200 rounded-xl px-5 py-4 flex items-center gap-3">
      <div className="w-4 h-4 border-2 border-indigo-200 border-t-indigo-500 rounded-full animate-spin flex-shrink-0" />
      <div>
        <p className="text-sm font-semibold text-indigo-800">Restarting API…</p>
      </div>
    </div>
  )
}

export function LlmModelField({ provider, cfg, set, geminiChatModels, providerHints }) {
  if (provider === 'gemini') {
    return (
      <Select
        fieldKey="GEMINI_CHAT_MODEL"
        value={cfg.GEMINI_CHAT_MODEL || cfg.LLM_MODEL}
        onChange={(value) => {
          set('GEMINI_CHAT_MODEL', value)
          set('LLM_MODEL', value)
        }}
        options={buildGeminiChatModelOptions(
          geminiChatModels,
          cfg.GEMINI_CHAT_MODEL || 'gemini-1.5-flash',
        )}
      />
    )
  }
  const placeholder = providerHints[provider]?.model || 'model-name'
  return (
    <Input
      fieldKey="LLM_MODEL"
      value={cfg.LLM_MODEL}
      onChange={(value) => set('LLM_MODEL', value)}
      placeholder={placeholder}
    />
  )
}

LlmModelField.propTypes = {
  provider: PropTypes.string.isRequired,
  cfg: PropTypes.object.isRequired,
  set: PropTypes.func.isRequired,
  geminiChatModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  providerHints: providerHintsPropType.isRequired,
}

export function SettingsFormView({
  toast,
  restartRequired,
  restarting,
  saveInfo,
  shellCloudOn,
  cfg,
  setCfg,
  set,
  geminiState,
  stackRef,
  cloudOn,
  provider,
  llmProviderOptions,
  showBaseUrl,
  geminiChatModels,
  expandRetrieval,
  providerHints,
  answerTitle,
  answerDescription,
  vectorDescription,
  apiKeyLabel,
  apiKeyPlaceholder,
  footerHint,
  saveLabel,
  onProviderChange,
  onRestart,
  onSave,
  saving,
}) {
  const showRestartBanner = showRestartRequiredBanner(restartRequired, restarting)
  const modelFieldKey = provider === 'gemini' ? 'GEMINI_CHAT_MODEL' : 'LLM_MODEL'
  const baseUrlPlaceholder = providerHints[provider]?.baseUrl || 'https://…'
  return (
    <div className="space-y-5">
      <Toast toast={toast} />
      {showRestartBanner ? <RestartRequiredBanner onRestart={onRestart} /> : null}
      {saveInfo ? <SaveInfoBanner saveInfo={saveInfo} /> : null}
      {restarting ? <RestartingBanner /> : null}
      {shellCloudOn ? null : <InferenceStackBanner cfg={cfg} className="mb-1" />}
      <InferenceBackendCard
        cfg={cfg}
        setCfg={setCfg}
        set={set}
        geminiState={geminiState}
        stackRef={stackRef}
      />
      <Card title={answerTitle} description={answerDescription}>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel fieldKey="LLM_PROVIDER">Provider</FieldLabel>
              <Select
                fieldKey="LLM_PROVIDER"
                value={provider}
                onChange={onProviderChange}
                options={llmProviderOptions}
              />
            </div>
            <div>
              <FieldLabel fieldKey={modelFieldKey}>Model</FieldLabel>
              <LlmModelField
                provider={provider}
                cfg={cfg}
                set={set}
                geminiChatModels={geminiChatModels}
                providerHints={providerHints}
              />
            </div>
          </div>
          <div>
            <FieldLabel fieldKey="LLM_API_KEY">{apiKeyLabel}</FieldLabel>
            <Input
              fieldKey="LLM_API_KEY"
              type="password"
              value={cfg.LLM_API_KEY}
              onChange={(value) => set('LLM_API_KEY', value)}
              placeholder={apiKeyPlaceholder}
              monospace
            />
          </div>
          {showBaseUrl ? (
            <div>
              <FieldLabel fieldKey="LLM_BASE_URL" hint="optional override">Base URL</FieldLabel>
              <Input
                fieldKey="LLM_BASE_URL"
                value={cfg.LLM_BASE_URL}
                onChange={(value) => set('LLM_BASE_URL', value)}
                placeholder={baseUrlPlaceholder}
                monospace
              />
            </div>
          ) : null}
          <div>
            <FieldLabel fieldKey="LLM_MAX_OUTPUT_TOKENS" hint="max completion tokens">
              Max output tokens (generate)
            </FieldLabel>
            <Input
              fieldKey="LLM_MAX_OUTPUT_TOKENS"
              type="number"
              value={cfg.LLM_MAX_OUTPUT_TOKENS ?? '8192'}
              onChange={(value) => set('LLM_MAX_OUTPUT_TOKENS', value)}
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
        defaultExpanded={retrievalCardDefaultExpanded(cloudOn, expandRetrieval)}
      />
      <Card title="Vector index" description={vectorDescription}>
        {cloudOn ? (
          <p className="text-xs text-slate-600 font-mono bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
            {activeIndexHint(cfg)}
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel fieldKey="COLLECTION_NAME">Collection name</FieldLabel>
              <Input
                fieldKey="COLLECTION_NAME"
                value={cfg.COLLECTION_NAME}
                onChange={(value) => set('COLLECTION_NAME', value)}
                placeholder="rfp_knowledge"
              />
            </div>
          </div>
        )}
      </Card>
      <div className="flex justify-end gap-3 pt-1 pb-6">
        <p className="text-xs text-slate-400 self-center">{footerHint}</p>
        <button
          type="button"
          onClick={onSave}
          disabled={saving}
          aria-label="Save settings"
          className="px-5 py-2.5 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
        >
          {saveLabel}
        </button>
      </div>
    </div>
  )
}

SettingsFormView.propTypes = {
  toast: PropTypes.object,
  restartRequired: PropTypes.bool.isRequired,
  restarting: PropTypes.bool.isRequired,
  saveInfo: PropTypes.object,
  shellCloudOn: PropTypes.bool.isRequired,
  cfg: PropTypes.object.isRequired,
  setCfg: PropTypes.func.isRequired,
  set: PropTypes.func.isRequired,
  geminiState: PropTypes.object.isRequired,
  stackRef: PropTypes.shape({ current: PropTypes.any }),
  cloudOn: PropTypes.bool.isRequired,
  provider: PropTypes.string.isRequired,
  llmProviderOptions: PropTypes.array.isRequired,
  showBaseUrl: PropTypes.bool.isRequired,
  geminiChatModels: PropTypes.arrayOf(PropTypes.string).isRequired,
  expandRetrieval: PropTypes.bool.isRequired,
  providerHints: providerHintsPropType.isRequired,
  answerTitle: PropTypes.string.isRequired,
  answerDescription: PropTypes.string.isRequired,
  vectorDescription: PropTypes.string.isRequired,
  apiKeyLabel: PropTypes.string.isRequired,
  apiKeyPlaceholder: PropTypes.string.isRequired,
  footerHint: PropTypes.string.isRequired,
  saveLabel: PropTypes.string.isRequired,
  onProviderChange: PropTypes.func.isRequired,
  onRestart: PropTypes.func.isRequired,
  onSave: PropTypes.func.isRequired,
  saving: PropTypes.bool.isRequired,
}
