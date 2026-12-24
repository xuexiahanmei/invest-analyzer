import type { ReactNode } from 'react'

/** A page's title and description, with its main actions on the right. */
export function PageHeader({ title, description, children }: {
  title: string
  description: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-6 pt-6">
      <div>
        <h1 className="text-lg font-bold text-slate-100">{title}</h1>
        <p className="mt-0.5 text-xs text-slate-500">{description}</p>
      </div>
      <div className="flex gap-2">{children}</div>
    </div>
  )
}
