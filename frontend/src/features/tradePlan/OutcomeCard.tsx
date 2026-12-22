import { Link } from 'react-router-dom'
import { fmtDateTime, fmtQuote, fmtR, returnColorClass } from '@/utils/format'
import type { PlanOutcome } from '@/types/tradePlan'
import { EXIT_REASON_LABEL, LIMIT_EXPIRY_BARS, OUTCOME_LABEL } from './labels'

function describe(o: PlanOutcome): string {
  const filled = `${o.filled_at} 以 ${fmtQuote(o.fill_price)} 成交`
  switch (o.status) {
    case 'neutral':
      return '觀望計畫沒有進出場價位,不列入成績。'
    case 'invalid':
      return '停損或停利放錯邊,無法當成一筆交易評估,不列入成績。'
    case 'pending':
      return `掛單價還沒碰到(評估到 ${o.last_bar ?? '—'});超過 ${LIMIT_EXPIRY_BARS} 根 K 棒沒碰到就算未成交。`
    case 'expired':
      return `掛單價在 ${LIMIT_EXPIRY_BARS} 根 K 棒內都沒碰到,算未成交,不列入成績。`
    case 'open':
      return (
        `${filled}${o.tp1_hit ? ',已達停利 1 先出一半,剩下一半的停損移到進場價' : ''};` +
        `以 ${o.last_bar ?? o.filled_at} 的收盤價計算目前損益。`
      )
    case 'closed': {
      const reason = o.exit_reason ? EXIT_REASON_LABEL[o.exit_reason] : '出場'
      const bothTargets = o.exit_reason === 'target' && o.tp1_hit ? '(兩段停利都達成)' : ''
      return `${filled},${o.exit_at} ${reason}${bothTargets},出場價 ${fmtQuote(o.exit_price)}。`
    }
  }
}

/** How the plan played out afterwards, as replayed by the scorecard. */
export function OutcomeCard({ outcome }: { outcome: PlanOutcome | null }) {
  if (!outcome) {
    return (
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-4 text-sm text-slate-400">
        尚未評估。到
        <Link to="/scorecard" className="mx-1 text-blue-400 hover:underline">
          計畫成績
        </Link>
        按「更新成績」,會用這份計畫之後的 K 線判斷結果。
      </div>
    )
  }

  const hasR = outcome.status === 'open' || outcome.status === 'closed'
  return (
    <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-4">
      <div className="flex items-baseline gap-3">
        <span className="text-base font-semibold text-slate-100">{OUTCOME_LABEL[outcome.status]}</span>
        {hasR && (
          <span className={`text-2xl font-semibold tabular-nums ${returnColorClass(outcome.r_multiple)}`}>
            {fmtR(outcome.r_multiple)}
          </span>
        )}
      </div>
      <p className="mt-2 text-sm leading-relaxed text-slate-300">{describe(outcome)}</p>
      <p className="mt-2 text-xs text-slate-500">
        1R = 進場到停損的距離 · 評估於 {outcome.evaluated_at ? fmtDateTime(outcome.evaluated_at) : '—'}
      </p>
    </div>
  )
}
