/** Stable DOM ids for settings form controls (Sonar S6853 label association). */

export function settingsFieldId(key) {
  return `cfg-field-${String(key).toLowerCase().replaceAll('_', '-')}`
}
