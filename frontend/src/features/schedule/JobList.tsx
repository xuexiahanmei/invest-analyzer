import { CARD_CLS, LINK_BUTTON_CLS } from '@/constants/styles'
import type { Job } from '@/types/schedule'
import { RunBadge } from './RunBadge'
import { describeSchedule, describeTask, fmtRunTime, isRunning } from './describe'

export function JobList({
  jobs,
  busy,
  onToggle,
  onRun,
  onEdit,
  onRemove,
}: {
  jobs: Job[]
  /** A change is being saved: every button waits. */
  busy: boolean
  onToggle: (job: Job) => void
  onRun: (job: Job) => void
  onEdit: (job: Job) => void
  onRemove: (job: Job) => void
}) {
  return (
    <ul className="space-y-3">
      {jobs.map((job) => (
        <li key={job.id} className={`${CARD_CLS} flex flex-wrap items-start gap-x-4 gap-y-2`}>
          <input
            type="checkbox"
            role="switch"
            aria-label={`啟用 ${job.name}`}
            title={job.enabled ? '停用' : '啟用'}
            className="mt-1 h-4 w-4 cursor-pointer accent-blue-600"
            checked={job.enabled}
            disabled={busy}
            onChange={() => onToggle(job)}
          />
          <div className={`min-w-[220px] flex-1 ${job.enabled ? '' : 'opacity-60'}`}>
            <div className="font-medium text-slate-100">{job.name}</div>
            <div className="mt-0.5 text-sm text-slate-300">{describeSchedule(job.schedule)}</div>
            <div className="mt-0.5 text-xs text-slate-500">{describeTask(job.task)}</div>
          </div>
          <div className="min-w-[220px] flex-1 text-xs text-slate-400">
            {job.next_run_at ? (
              <div>
                下次:<span className="text-slate-200">{fmtRunTime(job.next_run_at)}</span>
                {!job.catch_up && ' · 錯過不補跑'}
              </div>
            ) : (
              <div>已停用</div>
            )}
            {job.last_run && (
              <div className="mt-1.5 flex items-start gap-1.5">
                <RunBadge status={job.last_run.status} />
                <span className="break-words pt-0.5">
                  {fmtRunTime(job.last_run.started_at)}
                  {job.last_run.message && ` ${job.last_run.message}`}
                </span>
              </div>
            )}
          </div>
          <div className="flex gap-3 pt-0.5">
            <button
              onClick={() => onRun(job)}
              disabled={busy || isRunning(job)}
              aria-label={`立即執行 ${job.name}`}
              className={LINK_BUTTON_CLS}
            >
              立即執行
            </button>
            <button
              onClick={() => onEdit(job)}
              disabled={busy}
              aria-label={`編輯 ${job.name}`}
              className={LINK_BUTTON_CLS}
            >
              編輯
            </button>
            <button
              onClick={() => onRemove(job)}
              disabled={busy}
              aria-label={`刪除 ${job.name}`}
              className="text-xs text-slate-500 hover:text-red-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              刪除
            </button>
          </div>
        </li>
      ))}
    </ul>
  )
}
