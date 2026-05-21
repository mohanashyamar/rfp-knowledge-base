/** Navigate to Settings tab and optionally expand sections. */
export const SETTINGS_NAV_EVENT = 'rfp-open-settings'

export function openSettingsRetrieval() {
  globalThis.dispatchEvent(new CustomEvent(SETTINGS_NAV_EVENT, {
    detail: { expandRetrieval: true },
  }))
}

export function openSettingsInferenceStack({ switchToLocal = false } = {}) {
  globalThis.dispatchEvent(new CustomEvent(SETTINGS_NAV_EVENT, {
    detail: { openInferenceStack: true, switchToLocal },
  }))
}
