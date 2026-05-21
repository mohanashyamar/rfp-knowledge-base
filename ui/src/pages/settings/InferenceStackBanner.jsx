import PropTypes from 'prop-types'
import { isCloudStack, localStackLabel, cloudStackLabel, activeIndexHint } from './inference-stack'
import {
  hasLoadedSettings,
  inferenceStackBannerBoxClass,
  inferenceStackBannerTitle,
  stackLabelForCfg,
} from '../../utils/ui-helpers'

export function InferenceStackBanner({ cfg, className = '' }) {
  if (hasLoadedSettings(cfg) === false) return null
  const cloudOn = isCloudStack(cfg)
  const label = stackLabelForCfg(cloudOn, cfg, cloudStackLabel, localStackLabel)
  const indexHint = activeIndexHint(cfg)
  const boxClass = inferenceStackBannerBoxClass(cloudOn)

  return (
    <div className={`rounded-xl border px-4 py-3 flex flex-wrap items-center justify-between gap-2 ${boxClass} ${className}`}>
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-wide opacity-80">
          {inferenceStackBannerTitle(cloudOn)}
        </p>
        <p className="text-sm font-semibold mt-0.5">{label}</p>
        <p className="text-[11px] font-mono mt-1 opacity-75">{indexHint}</p>
      </div>
    </div>
  )
}

InferenceStackBanner.propTypes = {
  cfg: PropTypes.object.isRequired,
  className: PropTypes.string,
}
