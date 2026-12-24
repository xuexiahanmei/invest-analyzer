import type { ReactNode } from 'react'

/** A form control with its label above it. */
export function Field({ label, className = '', children }: {
  label: string
  className?: string
  children: ReactNode
}) {
  return (
    <label className={`flex flex-col ${className}`}>
      <span className="mb-1 text-xs text-slate-400">{label}</span>
      {children}
    </label>
  )
}
