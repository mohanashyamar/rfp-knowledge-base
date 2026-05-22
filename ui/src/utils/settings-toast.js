/** Toast messages after settings save (extracted from ui-helpers). */

function restartRequiredToast(data) {
  const keys = (data.restart_required_keys || []).join(', ') || 'model settings'
  return { type: 'success', msg: `Settings saved — restart required (${keys}).` }
}

function reingestRecommendedToast(data) {
  if (data.applied_live) {
    return {
      type: 'success',
      msg: 'Settings saved and applied live. Re-run ingest for chunk changes to take effect.',
    }
  }
  return { type: 'success', msg: 'Settings saved. Re-run ingest for chunk changes to take effect.' }
}

function appliedLiveToast() {
  return { type: 'success', msg: 'Settings saved and applied live.' }
}

function noChangesToast() {
  return { type: 'success', msg: 'No changes to save.' }
}

function defaultSavedToast() {
  return { type: 'success', msg: 'Settings saved.' }
}

export function resolveSettingsSaveToastMessage(data) {
  if (data.restart_required) {
    return restartRequiredToast(data)
  }
  if (data.reingest_recommended) {
    return reingestRecommendedToast(data)
  }
  if (data.applied_live) {
    return appliedLiveToast()
  }
  if ((data.changed_keys || []).length === 0) {
    return noChangesToast()
  }
  return defaultSavedToast()
}
