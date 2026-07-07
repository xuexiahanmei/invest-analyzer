import type { ReactNode } from 'react'

export function Badge({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-full border border-slate-700 bg-slate-800/60 px-2.5 py-0.5 text-slate-300">
      {children}
    </span>
  )
}
