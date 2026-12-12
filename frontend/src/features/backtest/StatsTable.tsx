import { fmtNum, fmtSignedPct, returnColorClass } from '@/utils/format'
import type { BacktestResult, StrategyRun } from '@/types/backtest'
import { BENCHMARK_COLOR, strategyColor } from './colors'

function expectancyText(run: StrategyRun): string {
  const s = run.trade_stats
  const mean = fmtSignedPct(s.expectancy_pct)
  if (s.expectancy_ci_low == null || s.expectancy_ci_high == null) return mean
  return `${mean}(${fmtSignedPct(s.expectancy_ci_low)} ~ ${fmtSignedPct(s.expectancy_ci_high)})`
}

function Swatch({ color, dashed = false }: { color: string; dashed?: boolean }) {
  return (
    <span
      className="inline-block w-4 align-middle"
      style={{ borderTop: `${dashed ? '2px dashed' : '3px solid'} ${color}` }}
    />
  )
}

/** One row per strategy plus buy-and-hold; clicking a row selects that strategy. */
export function StatsTable({
  result,
  selected,
  onSelect,
}: {
  result: BacktestResult
  selected: string
  onSelect: (name: string) => void
}) {
  const bench = result.benchmark_stats
  const th = 'px-3 py-2 text-left font-medium'
  const td = 'px-3 py-2 whitespace-nowrap'

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-800">
      <table className="w-full text-sm">
        <thead className="bg-slate-900 text-xs text-slate-400">
          <tr>
            <th className={th}>策略</th>
            <th className={th}>年化報酬</th>
            <th className={th}>總報酬</th>
            <th className={th}>最大回撤</th>
            <th className={th}>在場時間</th>
            <th className={th}>交易筆數</th>
            <th className={th}>勝率</th>
            <th className={th} title="扣成本後的每筆平均報酬;括號是 95% 信賴區間">每筆期望值(95% 區間)</th>
            <th className={th}>獲利因子</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800">
          {result.runs.map((run, i) => {
            const isSelected = run.strategy.name === selected
            return (
              <tr
                key={run.strategy.name}
                onClick={() => onSelect(run.strategy.name)}
                className={`cursor-pointer ${isSelected ? 'bg-blue-950/40' : 'hover:bg-slate-900/60'}`}
                title={run.strategy.description}
              >
                <td className={td}>
                  <Swatch color={strategyColor(i)} /> <span className="ml-1">{run.strategy.label}</span>
                </td>
                <td className={`${td} ${returnColorClass(run.stats.cagr_pct)}`}>{fmtSignedPct(run.stats.cagr_pct)}</td>
                <td className={`${td} ${returnColorClass(run.stats.total_return_pct)}`}>
                  {fmtSignedPct(run.stats.total_return_pct, 0)}
                </td>
                <td className={td}>{fmtSignedPct(run.stats.max_drawdown_pct)}</td>
                <td className={td}>{run.stats.exposure_pct.toFixed(0)}%</td>
                <td className={td}>
                  {run.trade_stats.count}
                  {run.trade_stats.count > 0 && run.trade_stats.count < 30 && (
                    <span className="ml-1 text-xs text-amber-400/80" title="筆數少於 30,統計意義有限">
                      少
                    </span>
                  )}
                </td>
                <td className={td}>{run.trade_stats.win_rate_pct == null ? '—' : `${run.trade_stats.win_rate_pct.toFixed(1)}%`}</td>
                <td className={`${td} ${returnColorClass(run.trade_stats.expectancy_pct)}`}>{expectancyText(run)}</td>
                <td className={td}>{fmtNum(run.trade_stats.profit_factor)}</td>
              </tr>
            )
          })}
          <tr className="text-slate-400">
            <td className={td}>
              <Swatch color={BENCHMARK_COLOR} dashed /> <span className="ml-1">買進持有(基準)</span>
            </td>
            <td className={`${td} ${returnColorClass(bench.cagr_pct)}`}>{fmtSignedPct(bench.cagr_pct)}</td>
            <td className={`${td} ${returnColorClass(bench.total_return_pct)}`}>{fmtSignedPct(bench.total_return_pct, 0)}</td>
            <td className={td}>{fmtSignedPct(bench.max_drawdown_pct)}</td>
            <td className={td}>100%</td>
            <td className={td} colSpan={4}>—</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}
