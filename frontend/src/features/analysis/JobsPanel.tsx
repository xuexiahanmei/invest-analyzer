import { Link } from 'react-router-dom'
import { CARD_CLS } from '@/constants/styles'
import { fmtDateTime } from '@/utils/format'
import type { Job } from '@/types/schedule'

/** The jobs that will run next; set up on the schedule page. */
export function JobsPanel({ jobs }: { jobs: Job[] }) {
  const upcoming = jobs
    .filter((job) => job.next_run_at !== null)
    .sort((a, b) => a.next_run_at!.localeCompare(b.next_run_at!))

  return (
    <div className={CARD_CLS}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-300">排程工作</h2>
        <Link to="/schedule" className="text-xs text-blue-400 hover:text-blue-300">
          設定
        </Link>
      </div>
      {upcoming.length === 0 ? (
        <p className="text-xs text-slate-500">目前沒有啟用的排程。</p>
      ) : (
        <ul className="space-y-2">
          {upcoming.map((job) => (
            <li key={job.id} className="rounded bg-slate-800/40 px-2.5 py-2 text-xs">
              <div className="font-medium text-slate-200">{job.name}</div>
              <div className="mt-0.5 text-slate-500">下次:{fmtDateTime(job.next_run_at!)}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
