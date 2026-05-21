import PropTypes from 'prop-types'
import { statusPillContainerClass, statusPillDotClass, statusPillLabel } from '../utils/ui-helpers'

export function StatusPill({ ok }) {
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${statusPillContainerClass(ok)}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${statusPillDotClass(ok)}`} />
      {statusPillLabel(ok)}
    </span>
  )
}

StatusPill.propTypes = {
  ok: PropTypes.bool,
}
