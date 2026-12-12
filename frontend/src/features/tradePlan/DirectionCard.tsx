import { fmtQuote } from '@/utils/format'
import type { PlanDirection, TradePlan } from '@/types/tradePlan'
import { CONFIDENCE_LABEL, DIRECTION_LABEL, ENTRY_TYPE_LABEL } from './labels'

// Taiwan convention: bullish (gain side) in red, bearish in green.
const TONE: Record<PlanDirection, { card: string; text: string; ring: string; arrow: string }> = {
  bullish: {
    card: 'border-red-900/60 from-red-950/70 via-slate-900 to-red-900/30',
    text: 'text-red-300',
    ring: 'border-red-400/50 text-red-300',
    arrow: '↗',
  },
  bearish: {
    card: 'border-green-900/60 from-green-950/70 via-slate-900 to-green-900/30',
    text: 'text-green-300',
    ring: 'border-green-400/50 text-green-300',
    arrow: '↘',
  },
  neutral: {
    card: 'border-slate-700 from-slate-800/80 via-slate-900 to-slate-800/60',
    text: 'text-slate-200',
    ring: 'border-slate-500/60 text-slate-300',
    arrow: '→',
  },
}

/** The headline: direction, how to enter, confidence, one-line summary. */
export function DirectionCard({ plan }: { plan: TradePlan }) {
  const tone = TONE[plan.direction]
  const entry =
    plan.entry_type === 'limit' && plan.entry != null
      ? `掛單 ${fmtQuote(plan.entry)} 進場`
      : ENTRY_TYPE_LABEL[plan.entry_type]

  return (
    <div className={`rounded-2xl border bg-linear-to-br p-5 ${tone.card}`}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-sm text-slate-300">
            {entry} · 信心 {CONFIDENCE_LABEL[plan.confidence]}
          </div>
          <div className={`mt-2 text-4xl font-semibold tracking-wide ${tone.text}`}>
            {DIRECTION_LABEL[plan.direction]}
          </div>
        </div>
        <div className={`grid h-16 w-16 shrink-0 place-items-center rounded-full border-2 text-3xl ${tone.ring}`}>
          {tone.arrow}
        </div>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-300">{plan.summary}</p>
    </div>
  )
}
