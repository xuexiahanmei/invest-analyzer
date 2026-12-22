import { STRATEGY_LABEL } from '@/constants/labels'
import { fmtPct, fmtR, returnColorClass } from '@/utils/format'
import type { ScorecardGroup } from '@/types/tradePlan'

// Below this many closed trades, win rate and average R are mostly noise.
export const SMALL_SAMPLE = 10

/** Best average R first; groups without a closed trade last. */
function byAvgR(a: ScorecardGroup, b: ScorecardGroup): number {
  if (a.avg_r == null || b.avg_r == null) return (a.avg_r == null ? 1 : 0) - (b.avg_r == null ? 1 : 0)
  return b.avg_r - a.avg_r
}

const NUM = 'py-2 text-right tabular-nums'

export function ScorecardTable({ groups }: { groups: ScorecardGroup[] }) {
  const sorted = [...groups].sort(byAvgR)
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">策略 × 模型</h2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[860px] text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs text-slate-500">
              <th className="py-1.5 text-left font-medium">策略</th>
              <th className="py-1.5 text-left font-medium">模型</th>
              <th className="py-1.5 text-right font-medium">計畫</th>
              <th className="py-1.5 text-right font-medium">尚未評估</th>
              <th className="py-1.5 text-right font-medium">觀望</th>
              <th className="py-1.5 text-right font-medium">無法評估</th>
              <th className="py-1.5 text-right font-medium">未成交</th>
              <th className="py-1.5 text-right font-medium">持有中</th>
              <th className="py-1.5 text-right font-medium">已結束</th>
              <th className="py-1.5 text-right font-medium">勝率</th>
              <th className="py-1.5 text-right font-medium">平均 R</th>
              <th className="py-1.5 text-right font-medium">累計 R</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((g) => {
              const small = g.closed < SMALL_SAMPLE
              const resultCls = small ? 'opacity-50' : ''
              return (
                <tr key={`${g.strategy}|${g.model}`} className="border-b border-slate-800/60 last:border-0">
                  <td className="py-2 text-slate-200">{STRATEGY_LABEL[g.strategy] ?? g.strategy}</td>
                  <td className="py-2 text-slate-400">{g.model}</td>
                  <td className={`${NUM} text-slate-300`}>{g.plans}</td>
                  <td className={`${NUM} text-slate-500`}>{g.unevaluated}</td>
                  <td className={`${NUM} text-slate-500`}>{g.neutral}</td>
                  <td className={`${NUM} text-slate-500`}>{g.invalid}</td>
                  <td className={`${NUM} text-slate-500`}>{g.not_filled}</td>
                  <td className={`${NUM} text-slate-400`}>{g.open}</td>
                  <td className={`${NUM} text-slate-200`}>{g.closed}</td>
                  <td className={`${NUM} text-slate-300 ${resultCls}`}>{fmtPct(g.win_rate_pct)}</td>
                  <td className={`${NUM} font-semibold ${returnColorClass(g.avg_r)} ${resultCls}`}>
                    {fmtR(g.avg_r)}
                  </td>
                  <td className={`${NUM} ${returnColorClass(g.total_r)} ${resultCls}`}>{fmtR(g.total_r)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        勝率、平均 R、累計 R 只算「已結束」的交易。已結束不到 {SMALL_SAMPLE} 筆的組合以淡色顯示:樣本太少,數字還看不出好壞。
      </p>
    </div>
  )
}
