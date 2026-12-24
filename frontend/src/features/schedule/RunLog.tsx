import { CARD_CLS } from '@/constants/styles'
import type { JobRun } from '@/types/schedule'
import { RunBadge } from './RunBadge'
import { TRIGGER_LABEL, fmtRunTime } from './describe'

const td = 'px-2 py-2'

export function RunLog({ runs }: { runs: JobRun[] }) {
  return (
    <section className={CARD_CLS}>
      <h2 className="mb-3 text-sm font-semibold text-slate-300">執行紀錄</h2>
      {runs.length === 0 ? (
        <p className="text-xs text-slate-500">還沒有執行過。</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs text-slate-500">
                {['時間', '排程', '觸發', '結果', '說明'].map((label) => (
                  <th key={label} className={`${td} font-medium`}>
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id} className="border-b border-slate-800/60 align-top last:border-0">
                  <td className={`${td} whitespace-nowrap text-slate-400`}>{fmtRunTime(run.started_at)}</td>
                  <td className={`${td} min-w-40 text-slate-200`}>{run.job_name}</td>
                  <td className={`${td} whitespace-nowrap text-slate-400`}>
                    {TRIGGER_LABEL[run.trigger]}
                    {(run.trigger === 'catch_up' || run.status === 'skipped') && (
                      <span className="text-xs text-slate-500">(原定 {fmtRunTime(run.scheduled_for)})</span>
                    )}
                  </td>
                  <td className={td}>
                    <RunBadge status={run.status} />
                  </td>
                  <td className={`${td} min-w-60 break-words text-slate-400`}>{run.message ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
