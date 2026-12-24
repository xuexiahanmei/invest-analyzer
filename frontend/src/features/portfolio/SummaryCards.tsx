import type { PortfolioSummary } from '@/types/portfolio'
import { fmtPct, returnColorClass } from '@/utils/format'

function Card({
  label,
  value,
  valueCls = 'text-slate-100',
  sub,
}: {
  label: string
  value: string
  valueCls?: string
  sub?: string
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="text-xs text-slate-400">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${valueCls}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}

export function SummaryCards({ summary }: { summary: PortfolioSummary }) {
  const vsSpy = summary.vs_spy_pp
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Card
        label="總部位數"
        value={String(summary.count)}
        sub={`持有 ${summary.open} · 停損 ${summary.stopped} · 停利/平倉 ${summary.closed}`}
      />
      <Card
        label="等權平均報酬"
        value={fmtPct(summary.avg_return_pct)}
        valueCls={returnColorClass(summary.avg_return_pct)}
      />
      <Card label="勝率" value={fmtPct(summary.win_rate_pct)} />
      <Card
        label="vs SPY"
        value={vsSpy == null ? '—' : `${vsSpy > 0 ? '+' : ''}${vsSpy.toFixed(2)} pp`}
        valueCls={returnColorClass(vsSpy)}
        sub={
          summary.avg_spy_return_pct == null
            ? undefined
            : `SPY 同期平均 ${fmtPct(summary.avg_spy_return_pct)}`
        }
      />
    </div>
  )
}
