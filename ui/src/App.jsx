import { useState, useEffect, useRef } from 'react'
import PropTypes from 'prop-types'
import { InferenceStackProvider, useInferenceStack } from './context/InferenceStackContext'
import { SETTINGS_NAV_EVENT } from './pages/settings/settings-navigation'
import { TestingModeShell } from './pages/layout/TestingModeShell'
import Dashboard from './pages/Dashboard'
import CloudTestingDashboard from './pages/CloudTestingDashboard'
import Settings from './pages/Settings'
import Search from './pages/Search'
import KnowledgeBase from './pages/KnowledgeBase'
import Benchmark from './pages/Benchmark'
import LogPanel from './components/LogPanel'

const LOCAL_TABS = [
  { id: 'settings', label: 'Settings' },
  { id: 'kb', label: 'Knowledge Base' },
  { id: 'search', label: 'Search & Generate' },
  { id: 'benchmark', label: 'Benchmark' },
  { id: 'dashboard', label: 'Dashboard' },
]

const CLOUD_TABS = [
  { id: 'settings', label: 'Settings' },
  { id: 'search', label: 'Search (cloud)' },
  { id: 'kb', label: 'Knowledge Base (cloud)' },
  { id: 'benchmark', label: 'Benchmark' },
  { id: 'dashboard', label: 'Dashboard' },
]

function TabBar({ tabs, tab, onTabClick, cloudActive }) {
  const activeClass = cloudActive
    ? 'border-sky-600 text-sky-700'
    : 'border-indigo-600 text-indigo-600'
  return (
    <div className="max-w-4xl mx-auto px-6 flex gap-1 flex-wrap">
      {tabs.map(t => (
        <button
          key={t.id}
          type="button"
          onClick={() => onTabClick(t.id)}
          className={`px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
            tab === t.id ? activeClass : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}

TabBar.propTypes = {
  tabs: PropTypes.arrayOf(
    PropTypes.shape({
      id: PropTypes.string.isRequired,
      label: PropTypes.string.isRequired,
    }).isRequired,
  ).isRequired,
  tab: PropTypes.string.isRequired,
  onTabClick: PropTypes.func.isRequired,
  cloudActive: PropTypes.bool.isRequired,
}

function AppContent() {
  const { isCloudStack, loading, cfg } = useInferenceStack()
  const [tab, setTab] = useState('settings')
  const userPickedTab = useRef(false)

  useEffect(() => {
    const onNav = () => {
      userPickedTab.current = true
      setTab('settings')
    }
    globalThis.addEventListener(SETTINGS_NAV_EVENT, onNav)
    return () => globalThis.removeEventListener(SETTINGS_NAV_EVENT, onNav)
  }, [])

  useEffect(() => {
    if (loading) return
    if (userPickedTab.current) return
    userPickedTab.current = true
    if (isCloudStack) setTab('search')
  }, [loading, isCloudStack])

  const tabs = isCloudStack ? CLOUD_TABS : LOCAL_TABS

  const handleTabClick = (id) => {
    userPickedTab.current = true
    setTab(id)
  }

  const handleNavigate = (id) => {
    userPickedTab.current = true
    setTab(id)
  }

  const rootClass = isCloudStack
    ? 'min-h-screen bg-sky-50/40 font-sans'
    : 'min-h-screen bg-slate-50 font-sans'
  const headerClass = isCloudStack
    ? 'bg-white border-b border-sky-200 sticky top-0 z-20'
    : 'bg-white border-b border-slate-200 sticky top-0 z-20'

  const tabBar = (
    <TabBar tabs={tabs} tab={tab} onTabClick={handleTabClick} cloudActive={isCloudStack} />
  )

  return (
    <div className={rootClass}>
      <header className={headerClass}>
        <div className="max-w-4xl mx-auto px-6 py-4 flex items-center gap-3">
          <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 ${
            isCloudStack ? 'bg-sky-600' : 'bg-indigo-600'
          }`}>
            <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
          </div>
          <div>
            <h1 className="text-base font-semibold text-slate-900 leading-tight">RFP Knowledge Base</h1>
            <p className={`text-xs ${isCloudStack ? 'text-sky-600' : 'text-slate-400'}`}>
              {isCloudStack
                ? 'Cloud testing workspace'
                : 'Configuration Panel · Local · on-device stack'}
            </p>
          </div>
        </div>

        {isCloudStack && cfg && Object.keys(cfg).length > 0 ? (
          <TestingModeShell cfg={cfg} onExitToLocal={() => handleNavigate('settings')}>
            {tabBar}
          </TestingModeShell>
        ) : (
          tabBar
        )}
      </header>

      <main className="max-w-4xl mx-auto px-6 py-8">
        {tab === 'settings' && <Settings />}
        {tab === 'kb' && <KnowledgeBase />}
        {tab === 'search' && <Search />}
        {tab === 'benchmark' && <Benchmark />}
        {tab === 'dashboard' && (
          isCloudStack
            ? <CloudTestingDashboard onNavigate={handleNavigate} />
            : <Dashboard />
        )}
      </main>

      <LogPanel />
    </div>
  )
}

export default function App() {
  return (
    <InferenceStackProvider>
      <AppContent />
    </InferenceStackProvider>
  )
}
