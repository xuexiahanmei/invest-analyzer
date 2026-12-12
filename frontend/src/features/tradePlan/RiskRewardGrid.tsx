import type { ReactNode } from 'react'
import { fmtQuote, fmtSignedPct } from '@/utils/format'
import type { TradePlan, TradePlanMetrics } from '@/types/tradePlan'
import { ENTRY_TYPE_LABEL } from './labels'

// The gauge fills up at 3:1, a common "worth taking" bar for a swing trade.
const RR_GAUGE_MAX = 3

// Taiwan convention: the gain side (targets) red, the loss side (stop) green.
type Tone = 'gain' | 'loss' | 'entry' | 'plain'
const TILE_TONE: Record<Tone, string> = {
  gain: 'border-red-900/50 bg-red-950/25',
  loss: 'border-green-900/50 bg-green-950/25',
  entry: 'border-slate-600/60 bg-slate-800/50',
  plain: 'border-slate-700/60 bg-slate-900/60',
}

function Tile({ label, value, sub, tone, children }: {
  label: string
  value: string
  sub?: string
  tone: Tone
  children?: ReactNode
}) {
  return (
    <div className={`rounded-2xl border p-4 ${TILE_TONE[tone]}`}>
      <div className="text-sm text-slate-400">{label}</div>
      {children}
      <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-100">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
    </div>
  )
}

function RewardRiskGauge({ value }: { value: number | null }) {
  const pct = value == null ? 0 : Math.min(value / RR_GAUGE_MAX, 1) * 100
  return (
    <div className="relative mt-3 h-1.5 rounded-full bg-linear-to-r from-slate-600 via-amber-400 to-red-400">
      {value != null && (
        <div
          className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-slate-900 bg-white"
          style={{ left: `${pct}%` }}
        />
      )}
    </div>
  )
}

/** Distance from the entry, signed, e.g. "+12.5%". */
function fromEntry(entry: number | null, price: number | null): string | undefined {
  if (entry == null || price == null) return undefined
  return `距進場 ${fmtSignedPct((price / entry - 1) * 100, 2)}`
}

/** Risk %, reward:risk and the four trade prices. */
export function RiskRewardGrid({ plan, metrics }: { plan: TradePlan; metrics: TradePlanMetrics | null }) {
  if (plan.direction === 'neutral') {
    return (
      <div className="rounded-2xl border border-slate-700/60 bg-slate-900/60 p-4 text-sm text-slate-400">
        目前沒有符合策略的進場條件,所以沒有進出場價位。圖上的虛線是 AI 標出的關鍵價位。
      </div>
    )
  }

  const rr = metrics?.reward_risk ?? null
  return (
    <div className="grid grid-cols-2 gap-3">
      <Tile
        label="風險 %"
        value={metrics?.risk_pct != null ? `${metrics.risk_pct.toFixed(2)}%` : '—'}
        sub="進場到停損的距離"
        tone="loss"
      />
      <Tile
        label="報酬風險比 R:R"
        value={rr != null ? `${rr.toFixed(2)} : 1` : '—'}
        sub="以最遠的有效停利計算"
        tone="plain"
      >
        <RewardRiskGauge value={rr} />
      </Tile>
      <Tile label="進場" value={fmtQuote(plan.entry)} sub={ENTRY_TYPE_LABEL[plan.entry_type]} tone="entry" />
      <Tile label="停損" value={fmtQuote(plan.stop_loss)} sub={fromEntry(plan.entry, plan.stop_loss)} tone="loss" />
      <Tile
        label="停利 1"
        value={fmtQuote(plan.take_profit_1)}
        sub={
          [
            fromEntry(plan.entry, plan.take_profit_1),
            metrics?.reward_risk_tp1 != null ? `R:R ${metrics.reward_risk_tp1.toFixed(2)}` : undefined,
          ]
            .filter(Boolean)
            .join(' · ') || undefined
        }
        tone="gain"
      />
      <Tile
        label="停利 2"
        value={fmtQuote(plan.take_profit_2)}
        sub={fromEntry(plan.entry, plan.take_profit_2) ?? '只有一個目標'}
        tone="gain"
      />
    </div>
  )
}
