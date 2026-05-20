/** Navigate to Settings tab and optionally expand sections. */
export const SETTINGS_NAV_EVENT = 'rfp-open-settings'

export function openSettingsRetrieval() {
  window.dispatchEvent(new CustomEvent(SETTINGS_NAV_EVENT, {
    detail: { expandRetrieval: true },
  }))
}

export function openSettingsInferenceStack({ switchToLocal = false } = {}) {
  window.dispatchEvent(new CustomEvent(SETTINGS_NAV_EVENT, {
    detail: { openInferenceStack: true, switchToLocal },
  }))
}
