import { fmtR, returnColorClass } from '@/utils/format'
import type { OutcomeStatus } from '@/types/tradePlan'
import { OUTCOME_LABEL } from './labels'

/**
 * A plan's result in one pill, e.g. "已結束 +1.50R". Nothing before it is
 * evaluated, nor for a neutral plan (its direction pill already says 觀望).
 */
export function OutcomeBadge({ status, r }: { status: OutcomeStatus | null; r: number | null }) {
  if (!status || status === 'neutral') return null
  const hasR = status === 'open' || status === 'closed'
  return (
    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-slate-300">
      {OUTCOME_LABEL[status]}
      {hasR && <span className={`ml-1 tabular-nums ${returnColorClass(r)}`}>{fmtR(r)}</span>}
    </span>
  )
}
