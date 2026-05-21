import { useState, useEffect, useRef } from 'react'
import PropTypes from 'prop-types'
import { InferenceStackProvider, useInferenceStack } from './context/InferenceStackContext'
import { SETTINGS_NAV_EVENT } from './pages/settings/settings-navigation'
import { TestingModeShell } from './pages/layout/TestingModeShell'
import { DashboardTabContent } from './pages/DashboardTabContent'
import { AppLogoIcon } from './components/AppLogoIcon'
import {
  appHeaderClass,
  appHeaderInnerClass,
  appLogoBoxClass,
  appMainClass,
  appRootClass,
  appSubtitleClass,
  appSubtitleText,
  showTestingModeShell,
  tabBarNavButtonClass,
  tabBarNavClass,
} from './utils/ui-helpers'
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
  { id: 'search', label: 'Search — cloud' },
  { id: 'kb', label: 'Knowledge Base — cloud' },
  { id: 'benchmark', label: 'Benchmark' },
  { id: 'dashboard', label: 'Dashboard' },
]

function resolveAppTabs(isCloudStack) {
  if (isCloudStack) {
    return CLOUD_TABS
  }
  return LOCAL_TABS
}

function TabBar({ tabs, tab, onTabClick, cloudActive }) {
  return (
    <div className={tabBarNavClass()}>
      {tabs.map((item) => (
        <button
          key={item.id}
          type="button"
          onClick={() => onTabClick(item.id)}
          className={tabBarNavButtonClass(tab === item.id, cloudActive)}
        >
          {item.label}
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

function AppHeader({ isCloudStack, cfg, tabBar, onExitToLocal }) {
  const shell = showTestingModeShell(isCloudStack, cfg)
  return (
    <header className={appHeaderClass(isCloudStack)}>
      <div className={appHeaderInnerClass()}>
        <div className={appLogoBoxClass(isCloudStack)}>
          <AppLogoIcon />
        </div>
        <div>
          <h1 className="text-base font-semibold text-slate-900 leading-tight">RFP Knowledge Base</h1>
          <p className={appSubtitleClass(isCloudStack)}>
            {appSubtitleText(isCloudStack)}
          </p>
        </div>
      </div>
      {shell ? (
        <TestingModeShell cfg={cfg} onExitToLocal={onExitToLocal}>
          {tabBar}
        </TestingModeShell>
      ) : (
        tabBar
      )}
    </header>
  )
}

AppHeader.propTypes = {
  isCloudStack: PropTypes.bool.isRequired,
  cfg: PropTypes.object.isRequired,
  tabBar: PropTypes.node.isRequired,
  onExitToLocal: PropTypes.func.isRequired,
}

function AppMain({ tab, isCloudStack, onNavigate }) {
  return (
    <main className={appMainClass()}>
      {tab === 'settings' && <Settings />}
      {tab === 'kb' && <KnowledgeBase />}
      {tab === 'search' && <Search />}
      {tab === 'benchmark' && <Benchmark />}
      {tab === 'dashboard' && (
        <DashboardTabContent isCloudStack={isCloudStack} onNavigate={onNavigate} />
      )}
    </main>
  )
}

AppMain.propTypes = {
  tab: PropTypes.string.isRequired,
  isCloudStack: PropTypes.bool.isRequired,
  onNavigate: PropTypes.func.isRequired,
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
    if (loading) {
      return
    }
    if (userPickedTab.current) {
      return
    }
    userPickedTab.current = true
    if (isCloudStack) {
      setTab('search')
    }
  }, [loading, isCloudStack])

  const tabs = resolveAppTabs(isCloudStack)

  const handleTabClick = (id) => {
    userPickedTab.current = true
    setTab(id)
  }

  const handleNavigate = (id) => {
    userPickedTab.current = true
    setTab(id)
  }

  const tabBar = (
    <TabBar tabs={tabs} tab={tab} onTabClick={handleTabClick} cloudActive={isCloudStack} />
  )

  return (
    <div className={appRootClass(isCloudStack)}>
      <AppHeader
        isCloudStack={isCloudStack}
        cfg={cfg}
        tabBar={tabBar}
        onExitToLocal={() => handleNavigate('settings')}
      />
      <AppMain tab={tab} isCloudStack={isCloudStack} onNavigate={handleNavigate} />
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
