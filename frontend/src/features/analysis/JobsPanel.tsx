import { useState } from 'react'
import type { JobInfo } from '@/types/analysis'

export function JobsPanel({
  jobs,
  onReload,
}: {
  jobs: JobInfo[]
  onReload: () => Promise<void>
}) {
  const [reloading, setReloading] = useState(false)

  const reload = async () => {
    setReloading(true)
    try {
      await onReload()
    } finally {
      setReloading(false)
    }
  }

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-300">排程工作</h2>
        <button
          onClick={reload}
          disabled={reloading}
          className="text-xs text-blue-400 hover:text-blue-300 disabled:opacity-50"
        >
          {reloading ? '重載中…' : '重新載入'}
        </button>
      </div>
      {jobs.length === 0 ? (
        <p className="text-xs text-slate-500">目前沒有排程。</p>
      ) : (
        <ul className="space-y-2">
          {jobs.map((j) => (
            <li key={j.id} className="rounded bg-slate-800/40 px-2.5 py-2 text-xs">
              <div className="font-medium text-slate-200">{j.id}</div>
              <div className="mt-0.5 text-slate-500">
                下次：
                {j.next_run
                  ? new Date(j.next_run).toLocaleString('zh-TW', { hour12: false })
                  : '—'}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
