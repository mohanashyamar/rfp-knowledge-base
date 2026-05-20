import { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react'
import {
  isCloudStack,
  cloudStackLabel,
  localStackLabel,
  activeIndexHint,
} from '../pages/settings/inference-stack'

const InferenceStackContext = createContext(null)

export function InferenceStackProvider({ children }) {
  const [cfg, setCfg] = useState({})
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)

  const refreshConfig = useCallback(async () => {
    try {
      const r = await fetch('/api/config')
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = await r.json()
      setCfg(data)
      setLoadError(null)
    } catch {
      setLoadError('Could not load configuration.')
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    refreshConfig()
  }, [refreshConfig])

  const cloudOn = useMemo(() => isCloudStack(cfg), [cfg])
  const stackLabel = useMemo(
    () => (cloudOn ? cloudStackLabel(cfg) : localStackLabel(cfg)),
    [cfg, cloudOn],
  )
  const indexHint = useMemo(() => activeIndexHint(cfg), [cfg])

  const value = useMemo(
    () => ({
      cfg,
      loading,
      loadError,
      isCloudStack: cloudOn,
      stackLabel,
      indexHint,
      refreshConfig,
    }),
    [cfg, loading, loadError, cloudOn, stackLabel, indexHint, refreshConfig],
  )

  return (
    <InferenceStackContext.Provider value={value}>
      {children}
    </InferenceStackContext.Provider>
  )
}

export function useInferenceStack() {
  const ctx = useContext(InferenceStackContext)
  if (!ctx) {
    throw new Error('useInferenceStack must be used within InferenceStackProvider')
  }
  return ctx
}
