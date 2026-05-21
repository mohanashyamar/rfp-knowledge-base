import { useState, useEffect } from 'react'
import PropTypes from 'prop-types'
import { FieldLabel, Input, Select, TextArea } from './settings-ui'
import {
  TUNING_PRESET_OPTIONS,
  applyTuningPreset,
} from './retrieval-tuning-presets'
import {
  chevronRotateClass,
  retrievalCardSubtitle,
  tuningPresetRingClass,
  tuningPresetToneClass,
} from '../../utils/ui-helpers'

const cfgPropType = PropTypes.object.isRequired
const setPropType = PropTypes.func.isRequired
const setCfgPropType = PropTypes.func.isRequired

const tuningPresetPropType = PropTypes.shape({
  id: PropTypes.string.isRequired,
  label: PropTypes.string.isRequired,
  description: PropTypes.string.isRequired,
  updates: PropTypes.object.isRequired,
})

function presetMatchesCfg(cfg, preset) {
  return Object.entries(preset.updates).every(
    ([key, value]) => String(cfg[key] ?? '') === value,
  )
}

function SectionToggle({ title, subtitle, open, onToggle, children }) {
  return (
    <div className="border border-slate-100 rounded-lg overflow-hidden">
      <button
        type="button"
        onClick={onToggle}
        className="w-full flex items-center justify-between px-4 py-3 text-left bg-slate-50/80 hover:bg-slate-50"
        aria-expanded={open}
      >
        <div>
          <span className="text-xs font-semibold text-slate-800">{title}</span>
          {subtitle ? (
            <span className="text-xs text-slate-400 ml-2">{subtitle}</span>
          ) : null}
        </div>
        <svg
          className={`w-4 h-4 text-slate-400 transition-transform ${chevronRotateClass(open)}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
          aria-hidden="true"
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {open ? (
        <div className="px-4 pb-4 pt-3 border-t border-slate-100">{children}</div>
      ) : null}
    </div>
  )
}

SectionToggle.propTypes = {
  title: PropTypes.string.isRequired,
  subtitle: PropTypes.string,
  open: PropTypes.bool.isRequired,
  onToggle: PropTypes.func.isRequired,
  children: PropTypes.node.isRequired,
}

function TuningPresetButton({ preset, selected, onClick }) {
  const tone = tuningPresetToneClass(preset.id)
  const ring = tuningPresetRingClass(selected)
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 text-xs font-medium rounded-lg flex flex-col items-start text-left max-w-xs ${tone} ${ring}`}
    >
      <span className="font-semibold">{preset.label}</span>
      <span className="text-[11px] font-normal opacity-90 leading-snug mt-0.5">
        {preset.description}
      </span>
    </button>
  )
}

TuningPresetButton.propTypes = {
  preset: tuningPresetPropType.isRequired,
  selected: PropTypes.bool.isRequired,
  onClick: PropTypes.func.isRequired,
}

export function RetrievalSettingsCard({
  cfg,
  setCfg,
  set,
  defaultExpanded = false,
  cloudMode = false,
}) {
  const [cardOpen, setCardOpen] = useState(defaultExpanded)
  const [breadthOpen, setBreadthOpen] = useState(false)
  const [expertOpen, setExpertOpen] = useState(false)

  useEffect(() => {
    if (defaultExpanded) {
      setCardOpen(true)
    }
  }, [defaultExpanded])

  return (
    <div className="bg-white border border-slate-200 rounded-xl">
      <button
        type="button"
        onClick={() => setCardOpen((v) => !v)}
        className="w-full flex items-center justify-between px-6 py-4 text-left"
        aria-expanded={cardOpen}
      >
        <div>
          <span className="text-sm font-semibold text-slate-900">Retrieval Settings</span>
          <span className="text-xs text-slate-400 ml-2">
            {retrievalCardSubtitle(cloudMode)}
          </span>
        </div>
        <svg
          className={`w-4 h-4 text-slate-400 transition-transform ${chevronRotateClass(cardOpen)}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
          aria-hidden="true"
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {cardOpen ? (
        <div className="px-6 pb-6 border-t border-slate-100 pt-4 space-y-4">
          <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 leading-relaxed">
            Threshold, bias, pool, and RRF changes apply on your next search after Save — no API restart needed.
            Chunk size changes only apply after you re-ingest documents.
          </p>
          <div className="space-y-2">
            <p className="text-xs font-semibold text-slate-800">Quick tuning presets</p>
            <p className="text-xs text-slate-500">Pick a style, then Save Settings and try Search again.</p>
            <div className="flex flex-wrap gap-2">
              {TUNING_PRESET_OPTIONS.map((preset) => (
                <TuningPresetButton
                  key={preset.id}
                  preset={preset}
                  selected={presetMatchesCfg(cfg, preset)}
                  onClick={() => setCfg((prev) => applyTuningPreset(prev, preset.id))}
                />
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <FieldLabel
                fieldKey="RETRIEVAL_CONFIDENCE_THRESHOLD"
                hint="Minimum relevance score to return results (0.05–0.99)"
              >
                Confidence threshold
              </FieldLabel>
              <Input
                fieldKey="RETRIEVAL_CONFIDENCE_THRESHOLD"
                type="number"
                value={cfg.RETRIEVAL_CONFIDENCE_THRESHOLD}
                onChange={(v) => set('RETRIEVAL_CONFIDENCE_THRESHOLD', v)}
                step="0.05"
                min="0.05"
                max="0.99"
              />
              <p className="text-[11px] text-slate-500 mt-1">
                If Search says no match but snippets look good, try Permissive or lower this number.
              </p>
            </div>
            <div>
              <FieldLabel
                fieldKey="CROSS_ENCODER_LOGIT_BIAS"
                hint="Local BGE CrossEncoder only — lower allows more matches"
              >
                CrossEncoder score adjustment
              </FieldLabel>
              <Input
                fieldKey="CROSS_ENCODER_LOGIT_BIAS"
                type="number"
                value={cfg.CROSS_ENCODER_LOGIT_BIAS}
                onChange={(v) => set('CROSS_ENCODER_LOGIT_BIAS', v)}
                step="0.25"
                min="-3"
                max="6"
              />
              <p className="text-[11px] text-slate-500 mt-1">
                Only applies with local BGE reranker. Lower = more results; higher = stricter.
              </p>
            </div>
          </div>
          <SectionToggle
            title="Search breadth"
            subtitle="optional"
            open={breadthOpen}
            onToggle={() => setBreadthOpen((v) => !v)}
          >
            <div className="grid grid-cols-2 gap-4">
              <div>
                <FieldLabel fieldKey="VECTOR_FETCH_PER_QUERY" hint="How many chunks each search pass collects">
                  Vector fetch
                </FieldLabel>
                <Input
                  fieldKey="VECTOR_FETCH_PER_QUERY"
                  type="number"
                  value={cfg.VECTOR_FETCH_PER_QUERY}
                  onChange={(v) => set('VECTOR_FETCH_PER_QUERY', v)}
                  min="1"
                />
              </div>
              <div>
                <FieldLabel fieldKey="RERANK_POOL_MULTIPLIER" hint="Multiplies max results — larger pool before reranking">
                  Rerank pool multiplier
                </FieldLabel>
                <Input
                  fieldKey="RERANK_POOL_MULTIPLIER"
                  type="number"
                  value={cfg.RERANK_POOL_MULTIPLIER}
                  onChange={(v) => set('RERANK_POOL_MULTIPLIER', v)}
                  min="1"
                />
              </div>
              <div className="col-span-2">
                <FieldLabel fieldKey="QUERY_VARIANT_MODE" hint="smart = local synonyms and short/long handling (recommended)">
                  Query variant mode
                </FieldLabel>
                <Select
                  fieldKey="QUERY_VARIANT_MODE"
                  value={cfg.QUERY_VARIANT_MODE || 'smart'}
                  onChange={(v) => set('QUERY_VARIANT_MODE', v)}
                  options={[
                    { value: 'smart', label: 'smart — recommended (local synonyms)' },
                    { value: 'minimal', label: 'minimal — exact query only' },
                    { value: 'full', label: 'full — legacy templates' },
                  ]}
                />
                <p className="text-[11px] text-slate-500 mt-1">
                  Smart adds local paraphrase-style variants for short queries and focus phrases for long ones. No online APIs.
                </p>
              </div>
            </div>
          </SectionToggle>
          <SectionToggle
            title="Expert"
            subtitle="RRF, rescue, ingest, debug"
            open={expertOpen}
            onToggle={() => setExpertOpen((v) => !v)}
          >
            <div className="grid grid-cols-3 gap-4">
              <div>
                <FieldLabel fieldKey="RRF_K" hint="Fusion constant for merging rank lists">RRF K</FieldLabel>
                <Input fieldKey="RRF_K" type="number" value={cfg.RRF_K} onChange={(v) => set('RRF_K', v)} min="1" />
              </div>
              <div>
                <FieldLabel fieldKey="RRF_WEIGHT_DENSE" hint="Weight for vector similarity ranks">RRF dense weight</FieldLabel>
                <Input fieldKey="RRF_WEIGHT_DENSE" type="number" value={cfg.RRF_WEIGHT_DENSE} onChange={(v) => set('RRF_WEIGHT_DENSE', v)} step="0.1" min="0" />
              </div>
              <div>
                <FieldLabel fieldKey="RRF_WEIGHT_SPARSE" hint="Weight for keyword (BM25) ranks">RRF sparse weight</FieldLabel>
                <Input fieldKey="RRF_WEIGHT_SPARSE" type="number" value={cfg.RRF_WEIGHT_SPARSE} onChange={(v) => set('RRF_WEIGHT_SPARSE', v)} step="0.1" min="0" />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_ENABLE_RESCUE" hint="Second search if first pass finds nothing">Rescue enabled</FieldLabel>
                <Select
                  fieldKey="RETRIEVAL_ENABLE_RESCUE"
                  value={cfg.RETRIEVAL_ENABLE_RESCUE}
                  onChange={(v) => set('RETRIEVAL_ENABLE_RESCUE', v)}
                  options={[
                    { value: 'false', label: 'false' },
                    { value: 'true', label: 'true' },
                  ]}
                />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_RESCUE_TOPN_MULTIPLIER" hint="How many extra results during rescue">Rescue pool multiplier</FieldLabel>
                <Input fieldKey="RETRIEVAL_RESCUE_TOPN_MULTIPLIER" type="number" value={cfg.RETRIEVAL_RESCUE_TOPN_MULTIPLIER} onChange={(v) => set('RETRIEVAL_RESCUE_TOPN_MULTIPLIER', v)} min="1" />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_RESCUE_VARIANT_MODE" hint="Query variants used during rescue">Rescue variant mode</FieldLabel>
                <Select fieldKey="RETRIEVAL_RESCUE_VARIANT_MODE" value={cfg.RETRIEVAL_RESCUE_VARIANT_MODE} onChange={(v) => set('RETRIEVAL_RESCUE_VARIANT_MODE', v)} options={['full', 'minimal']} />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_LOG_NO_MATCH_CANDIDATES" hint="Log candidates when search returns no match">Log no-match candidates</FieldLabel>
                <Select
                  fieldKey="RETRIEVAL_LOG_NO_MATCH_CANDIDATES"
                  value={cfg.RETRIEVAL_LOG_NO_MATCH_CANDIDATES}
                  onChange={(v) => set('RETRIEVAL_LOG_NO_MATCH_CANDIDATES', v)}
                  options={[
                    { value: 'false', label: 'false' },
                    { value: 'true', label: 'true' },
                  ]}
                />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_LOG_NO_MATCH_TOP_K" hint="How many lines in no-match logs">No-match log top K</FieldLabel>
                <Input fieldKey="RETRIEVAL_LOG_NO_MATCH_TOP_K" type="number" value={cfg.RETRIEVAL_LOG_NO_MATCH_TOP_K} onChange={(v) => set('RETRIEVAL_LOG_NO_MATCH_TOP_K', v)} min="1" max="15" />
              </div>
              <div>
                <FieldLabel fieldKey="RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS" hint="Characters per snippet in logs">No-match snippet length</FieldLabel>
                <Input fieldKey="RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS" type="number" value={cfg.RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS} onChange={(v) => set('RETRIEVAL_LOG_NO_MATCH_SNIPPET_CHARS', v)} min="40" max="2000" />
              </div>
              <div>
                <FieldLabel fieldKey="INGEST_CHUNK_SIZE_TOKENS" hint="Tokens per chunk — re-ingest required">Chunk size</FieldLabel>
                <Input fieldKey="INGEST_CHUNK_SIZE_TOKENS" type="number" value={cfg.INGEST_CHUNK_SIZE_TOKENS} onChange={(v) => set('INGEST_CHUNK_SIZE_TOKENS', v)} min="16" max="32768" />
              </div>
              <div>
                <FieldLabel fieldKey="INGEST_CHUNK_OVERLAP_TOKENS" hint="Overlap between chunks — re-ingest required">Chunk overlap</FieldLabel>
                <Input fieldKey="INGEST_CHUNK_OVERLAP_TOKENS" type="number" value={cfg.INGEST_CHUNK_OVERLAP_TOKENS} onChange={(v) => set('INGEST_CHUNK_OVERLAP_TOKENS', v)} min="0" />
              </div>
              <div>
                <FieldLabel fieldKey="INGEST_MIN_CHUNK_CHARS" hint="Skip tiny chunks — re-ingest required">Min chunk size (chars)</FieldLabel>
                <Input fieldKey="INGEST_MIN_CHUNK_CHARS" type="number" value={cfg.INGEST_MIN_CHUNK_CHARS} onChange={(v) => set('INGEST_MIN_CHUNK_CHARS', v)} min="1" />
              </div>
              <div className="col-span-3">
                <FieldLabel fieldKey="RERANK_INSTRUCTION" hint="Instruction text sent to the reranker model">Rerank instruction</FieldLabel>
                <TextArea
                  fieldKey="RERANK_INSTRUCTION"
                  value={cfg.RERANK_INSTRUCTION ?? ''}
                  onChange={(v) => set('RERANK_INSTRUCTION', v)}
                  rows={2}
                />
              </div>
            </div>
          </SectionToggle>
        </div>
      ) : null}
    </div>
  )
}

RetrievalSettingsCard.propTypes = {
  cfg: cfgPropType,
  setCfg: setCfgPropType,
  set: setPropType,
  defaultExpanded: PropTypes.bool,
  cloudMode: PropTypes.bool,
}
