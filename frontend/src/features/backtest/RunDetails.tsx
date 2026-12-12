import { fmtPrice, fmtSignedPct, returnColorClass } from '@/utils/format'
import type { StrategyRun } from '@/types/backtest'

/** Plain-language reading, yearly returns and the trade list for one strategy. */
export function RunDetails({ run }: { run: StrategyRun }) {
  const th = 'px-3 py-2 text-left font-medium'
  const td = 'px-3 py-1.5 whitespace-nowrap'
  const trades = [...run.trades].reverse() // newest first

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1fr_280px]">
      <div className="space-y-4">
        <section className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-200">
            怎麼解讀:{run.strategy.label}
          </h3>
          <p className="mb-2 text-xs text-slate-500">規則:{run.strategy.description}</p>
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
            {run.interpretation.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>

        <section className="overflow-hidden rounded-lg border border-slate-800">
          <h3 className="bg-slate-900 px-3 py-2 text-sm font-semibold text-slate-200">
            交易明細({run.trades.length} 筆,新到舊)
          </h3>
          <div className="max-h-[420px] overflow-y-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-slate-900 text-xs text-slate-400">
                <tr>
                  <th className={th}>進場日</th>
                  <th className={th}>進場價</th>
                  <th className={th}>出場日</th>
                  <th className={th}>出場價</th>
                  <th className={th}>報酬(扣成本)</th>
                  <th className={th}>持有天數</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {trades.map((t) => (
                  <tr key={t.entry_date}>
                    <td className={td}>{t.entry_date}</td>
                    <td className={td}>{fmtPrice(t.entry_price)}</td>
                    <td className={td}>
                      {t.exit_date}
                      {t.is_open && <span className="ml-1 text-xs text-amber-400/80">未平倉</span>}
                    </td>
                    <td className={td}>{fmtPrice(t.exit_price)}</td>
                    <td className={`${td} ${returnColorClass(t.return_pct)}`}>{fmtSignedPct(t.return_pct)}</td>
                    <td className={td}>{t.days_held}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="h-fit overflow-hidden rounded-lg border border-slate-800">
        <h3 className="bg-slate-900 px-3 py-2 text-sm font-semibold text-slate-200">逐年報酬</h3>
        <div className="max-h-[560px] overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-slate-900 text-xs text-slate-400">
              <tr>
                <th className={th}>年度</th>
                <th className={th}>策略</th>
                <th className={th}>買進持有</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {[...run.yearly].reverse().map((y) => (
                <tr key={y.year}>
                  <td className={td}>{y.year}</td>
                  <td className={`${td} ${returnColorClass(y.strategy)}`}>{fmtSignedPct(y.strategy)}</td>
                  <td className={`${td} ${returnColorClass(y.benchmark)}`}>{fmtSignedPct(y.benchmark)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="px-3 py-2 text-xs text-slate-500">首尾年度可能不完整</p>
      </section>
    </div>
  )
}
