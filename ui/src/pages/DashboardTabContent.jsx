import PropTypes from 'prop-types'
import Dashboard from './Dashboard'
import CloudTestingDashboard from './CloudTestingDashboard'

export function DashboardTabContent({ isCloudStack, onNavigate }) {
  if (isCloudStack) {
    return <CloudTestingDashboard onNavigate={onNavigate} />
  }
  return <Dashboard />
}

DashboardTabContent.propTypes = {
  isCloudStack: PropTypes.bool.isRequired,
  onNavigate: PropTypes.func.isRequired,
}
