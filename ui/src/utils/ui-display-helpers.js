/** Display/UI Sonar helpers (dashboard, log panel, settings chrome). */

import { hasLoadedSettings, logFilterActiveClass } from './ui-helpers.js'

export function statusPillContainerClass(ok) {
  if (ok) {
    return 'bg-green-50 text-green-700'
  }
  return 'bg-red-50 text-red-600'
}

export function statusPillDotClass(ok) {
  if (ok) {
    return 'bg-green-500'
  }
  return 'bg-red-500'
}

export function statusPillLabel(ok) {
  if (ok) {
    return 'Ready'
  }
  return 'Not ready'
}

export function vectorDbStatusLabel(dbReady) {
  if (dbReady) {
    return 'ready'
  }
  return 'not ready'
}

export function chunkCountDisplay(chunkCount) {
  if (chunkCount == null) {
    return '—'
  }
  return chunkCount.toLocaleString()
}

export function localLlmStatValue(llmSet, provider, model) {
  if (llmSet) {
    return `${provider} / ${model}`
  }
  return 'Not configured'
}

export function localLlmStatSub(llmSet) {
  if (llmSet) {
    return 'Ready to generate answers'
  }
  return 'Set provider in Settings'
}

export function cloudLlmStatValue(llmSet, provider, model) {
  if (llmSet) {
    return `${provider} / ${model}`
  }
  return 'Retrieval only'
}

export function cloudLlmStatSub(llmSet) {
  if (llmSet) {
    return 'Cloud LLM configured'
  }
  return 'Set provider in Settings'
}

export function showApiOfflineBanner(loading, apiOk) {
  if (loading) {
    return false
  }
  if (apiOk) {
    return false
  }
  return true
}

export function showEmptyKnowledgeBanner(loading, apiOk, dbOk) {
  if (loading) {
    return false
  }
  if (apiOk === false) {
    return false
  }
  if (dbOk) {
    return false
  }
  return true
}

export function refreshIconSpinClass(loading) {
  if (loading) {
    return 'animate-spin'
  }
  return ''
}

export function logPanelTransform(open) {
  if (open) {
    return 'translateX(0)'
  }
  return 'translateX(calc(100% - 2rem))'
}

export function logPanelToggleTitle(open) {
  if (open) {
    return 'Hide log panel'
  }
  return 'Show log panel'
}

export function logPanelToggleLabel(open) {
  if (open) {
    return '▶ hide'
  }
  return 'logs ◀'
}

export function logErrorBadgeText(errorCount) {
  if (errorCount > 99) {
    return '99+'
  }
  return String(errorCount)
}

export function logConnectionStatusLabel(connected) {
  if (connected) {
    return 'Live'
  }
  return 'Disconnected'
}

export function logPauseTitle(paused) {
  if (paused) {
    return 'Resume log capture'
  }
  return 'Pause log capture'
}

export function logPauseLabel(paused) {
  if (paused) {
    return '▶ resume'
  }
  return '⏸ pause'
}

export function logFilterButtonClass(active, level) {
  if (active) {
    return logFilterActiveClass(level)
  }
  return 'border-transparent text-slate-500 hover:text-slate-300'
}

export function logFilterCountForLevel(counts, level, logsLength) {
  if (counts[level] != null) {
    return counts[level]
  }
  if (level === 'ALL') {
    return logsLength
  }
  return 0
}

export function logScrollShouldDisableAutoScroll(atBottom, autoScroll) {
  if (atBottom) {
    return false
  }
  return autoScroll
}

export function logScrollShouldEnableAutoScroll(atBottom, autoScroll) {
  if (atBottom === false) {
    return false
  }
  return autoScroll === false
}

export function appRootClass(isCloudStack) {
  if (isCloudStack) {
    return 'min-h-screen bg-sky-50/40 font-sans'
  }
  return 'min-h-screen bg-slate-50 font-sans'
}

export function appHeaderClass(isCloudStack) {
  if (isCloudStack) {
    return 'bg-white border-b border-sky-200 sticky top-0 z-20'
  }
  return 'bg-white border-b border-slate-200 sticky top-0 z-20'
}

export function appLogoClass(isCloudStack) {
  if (isCloudStack) {
    return 'bg-sky-600'
  }
  return 'bg-indigo-600'
}

export function appSubtitleClass(isCloudStack) {
  if (isCloudStack) {
    return 'text-xs text-sky-600'
  }
  return 'text-xs text-slate-400'
}

export function appSubtitleText(isCloudStack) {
  if (isCloudStack) {
    return 'Cloud testing workspace'
  }
  return 'Configuration Panel · Local · on-device stack'
}

export function tabBarActiveClass(cloudActive) {
  if (cloudActive) {
    return 'border-sky-600 text-sky-700'
  }
  return 'border-indigo-600 text-indigo-600'
}

export function tabBarButtonClass(isActive, cloudActive) {
  if (isActive) {
    return tabBarActiveClass(cloudActive)
  }
  return 'border-transparent text-slate-500 hover:text-slate-800'
}

export function tabBarNavClass() {
  return 'max-w-4xl mx-auto px-6 flex gap-1 flex-wrap'
}

export function tabBarNavButtonClass(isActive, cloudActive) {
  const base = 'px-4 py-2.5 text-sm font-medium border-b-2 transition-colors'
  return `${base} ${tabBarButtonClass(isActive, cloudActive)}`
}

export function appLogoBoxClass(isCloudStack) {
  const base = 'w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0'
  return `${base} ${appLogoClass(isCloudStack)}`
}

export function appHeaderInnerClass() {
  return 'max-w-4xl mx-auto px-6 py-4 flex items-center gap-3'
}

export function appMainClass() {
  return 'max-w-4xl mx-auto px-6 py-8'
}

export function showTestingModeShell(isCloudStack, cfg) {
  if (isCloudStack === false) {
    return false
  }
  return hasLoadedSettings(cfg)
}

export function stackLabelForCfg(cloudOn, cfg, cloudLabelFn, localLabelFn) {
  if (cloudOn) {
    return cloudLabelFn(cfg)
  }
  return localLabelFn(cfg)
}

export function inferenceStackBannerBoxClass(cloudOn) {
  if (cloudOn) {
    return 'bg-sky-50 border-sky-200 text-sky-900'
  }
  return 'bg-emerald-50 border-emerald-200 text-emerald-900'
}

export function inferenceStackBannerTitle(cloudOn) {
  if (cloudOn) {
    return 'Cloud stack'
  }
  return 'Local stack'
}

export function chevronRotateClass(open) {
  if (open) {
    return 'rotate-180'
  }
  return ''
}

export function tuningPresetRingClass(selected) {
  if (selected) {
    return 'ring-2 ring-indigo-500 ring-offset-1'
  }
  return ''
}

export function retrievalCardSubtitle(cloudMode) {
  if (cloudMode) {
    return 'Shared tuning (both stacks)'
  }
  return 'Fine-tune search results and confidence'
}

export function inputMonospaceClass(monospace) {
  if (monospace) {
    return 'font-mono'
  }
  return ''
}

export function localPresetButtonBase(primary) {
  if (primary) {
    return 'bg-emerald-600 text-white hover:bg-emerald-700'
  }
  return 'bg-emerald-100 text-emerald-950 hover:bg-emerald-200'
}

export function localPresetSubtitleClass(primary) {
  if (primary) {
    return 'opacity-95'
  }
  return ''
}

export function localPresetRingClass(selected) {
  if (selected) {
    return 'ring-2 ring-emerald-500 ring-offset-1'
  }
  return ''
}

export function hardwareToggleLabel(showHardware) {
  if (showHardware) {
    return 'Hide'
  }
  return 'Show'
}

export function rerankerQuantFlagsFromValue(value) {
  let load4bit = 'false'
  let load8bit = 'false'
  if (value === '4bit') {
    load4bit = 'true'
  }
  if (value === '8bit') {
    load8bit = 'true'
  }
  return { load4bit, load8bit }
}

export function cloudPathButtonClass(selected) {
  if (selected) {
    return 'bg-sky-600 text-white border-sky-600'
  }
  return 'bg-white text-slate-700 border-slate-200 hover:border-sky-300'
}

export function cloudRerankProviderAfterGeminiPath(prevProvider) {
  if (prevProvider === 'local') {
    return 'gemini'
  }
  return prevProvider || 'gemini'
}

export function tirRerankSelectValue(useTirRerank, rerankProvider) {
  if (useTirRerank) {
    return 'tir'
  }
  return rerankProvider || 'gemini'
}

export function geminiRerankSelectValue(rerankProvider) {
  if (rerankProvider === 'jina') {
    return 'jina'
  }
  return 'gemini'
}

export function isJinaRerankProvider(rerankProvider) {
  return rerankProvider === 'jina'
}

export function isGeminiRerankProvider(rerankProvider) {
  return rerankProvider === 'gemini'
}

export function geminiModelListOrDefault(models, fallback) {
  if (models.length > 0) {
    return models
  }
  return [fallback]
}

export function geminiDemoChecked(cfg) {
  return (cfg.GEMINI_ENABLE_DEMO || 'false').toLowerCase() === 'true'
}

export function configFlagFromCheckbox(checked) {
  if (checked) {
    return 'true'
  }
  return 'false'
}

export function kbUploadLabelClass(uploadBusy, isRunning) {
  if (uploadBusy || isRunning) {
    return 'opacity-40 pointer-events-none'
  }
  return 'cursor-pointer'
}

export function kbFileListShowsSummary(loading) {
  return !loading
}

export function kbFileListShowsEmpty(loading, fileCount) {
  if (loading) {
    return false
  }
  if (fileCount > 0) {
    return false
  }
  return true
}

export function kbFileListShowsRows(loading, fileCount) {
  if (loading) {
    return false
  }
  if (fileCount === 0) {
    return false
  }
  return true
}

export function searchDocumentPreview(expanded, document, preview) {
  if (expanded) {
    return document
  }
  return preview
}
