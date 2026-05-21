import PropTypes from 'prop-types'
import { inputMonospaceClass, selectOptionLabel, selectOptionValue, toastBannerClass, toastIcon } from '../../utils/ui-helpers'
import { settingsFieldId } from './settings-field-id'

const selectOptionPropType = PropTypes.oneOfType([
  PropTypes.string,
  PropTypes.shape({
    value: PropTypes.string.isRequired,
    label: PropTypes.string.isRequired,
  }),
])

export function SectionLabel({ children, hint }) {
  return (
    <div className="mb-1">
      <span className="text-xs font-medium text-slate-700">{children}</span>
      {hint ? <span className="text-xs text-slate-400 ml-1">{`(${hint})`}</span> : null}
    </div>
  )
}

/** @deprecated Use FieldLabel + fieldKey on Input/Select instead. */
export function Label({ children, hint, fieldKey }) {
  if (fieldKey) {
    return <FieldLabel fieldKey={fieldKey} hint={hint}>{children}</FieldLabel>
  }
  return <SectionLabel hint={hint}>{children}</SectionLabel>
}

export function FieldLabel({ fieldKey, children, hint }) {
  const id = settingsFieldId(fieldKey)
  return (
    <label htmlFor={id} className="block mb-1">
      <span className="text-xs font-medium text-slate-700">{children}</span>
      {hint ? <span className="text-xs text-slate-400 ml-1">{`(${hint})`}</span> : null}
    </label>
  )
}

export function Input({
  fieldKey,
  value,
  onChange,
  type = 'text',
  placeholder,
  step,
  min,
  max,
  monospace,
}) {
  const id = settingsFieldId(fieldKey)
  return (
    <input
      id={id}
      type={type}
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      step={step}
      min={min}
      max={max}
      className={`w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent placeholder:text-slate-300 ${inputMonospaceClass(monospace)}`}
    />
  )
}

export function Select({ fieldKey, value, onChange, options }) {
  const id = settingsFieldId(fieldKey)
  return (
    <select
      id={id}
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value)}
      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
    >
      {options.map((option) => (
        <option key={selectOptionValue(option)} value={selectOptionValue(option)}>
          {selectOptionLabel(option)}
        </option>
      ))}
    </select>
  )
}

export function TextArea({ fieldKey, value, onChange, rows = 2 }) {
  const id = settingsFieldId(fieldKey)
  return (
    <textarea
      id={id}
      value={value ?? ''}
      onChange={(e) => onChange(e.target.value)}
      rows={rows}
      className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono"
    />
  )
}

export function Card({ title, description, children, right }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-6">
      <div className="flex items-start justify-between mb-5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {description ? <p className="text-xs text-slate-400 mt-0.5">{description}</p> : null}
        </div>
        {right}
      </div>
      {children}
    </div>
  )
}

export function Toast({ toast }) {
  if (!toast) {
    return null
  }
  return (
    <div className={`fixed top-4 right-4 z-50 flex items-center gap-2 px-4 py-3 rounded-lg shadow-lg text-sm font-medium border ${toastBannerClass(toast.type)}`}>
      <span>{toastIcon(toast.type)}</span>
      <span>{toast.msg}</span>
    </div>
  )
}

SectionLabel.propTypes = {
  children: PropTypes.node.isRequired,
  hint: PropTypes.string,
}

Label.propTypes = {
  children: PropTypes.node.isRequired,
  hint: PropTypes.string,
  fieldKey: PropTypes.string,
}

FieldLabel.propTypes = {
  fieldKey: PropTypes.string.isRequired,
  children: PropTypes.node.isRequired,
  hint: PropTypes.string,
}

Input.propTypes = {
  fieldKey: PropTypes.string.isRequired,
  value: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  onChange: PropTypes.func.isRequired,
  type: PropTypes.string,
  placeholder: PropTypes.string,
  step: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  min: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  max: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  monospace: PropTypes.bool,
}

Select.propTypes = {
  fieldKey: PropTypes.string.isRequired,
  value: PropTypes.oneOfType([PropTypes.string, PropTypes.number]),
  onChange: PropTypes.func.isRequired,
  options: PropTypes.arrayOf(selectOptionPropType).isRequired,
}

TextArea.propTypes = {
  fieldKey: PropTypes.string.isRequired,
  value: PropTypes.string,
  onChange: PropTypes.func.isRequired,
  rows: PropTypes.number,
}

Card.propTypes = {
  title: PropTypes.string.isRequired,
  description: PropTypes.string,
  children: PropTypes.node,
  right: PropTypes.node,
}

Toast.propTypes = {
  toast: PropTypes.shape({
    type: PropTypes.string.isRequired,
    msg: PropTypes.string.isRequired,
  }),
}
