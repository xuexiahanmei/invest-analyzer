import type { SourceSummary } from '@/types/portfolio'
import { fmtPct, returnColorClass } from '@/utils/format'

export function SourceTable({ rows }: { rows: SourceSummary[] }) {
  // Rank sources by average return, descending; null (not yet refreshed) last.
  const sorted = [...rows].sort((a, b) => {
    if (a.avg_return_pct == null && b.avg_return_pct == null) return 0
    if (a.avg_return_pct == null) return 1
    if (b.avg_return_pct == null) return -1
    return b.avg_return_pct - a.avg_return_pct
  })

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">各來源績效</h2>
      {sorted.length === 0 ? (
        <p className="text-xs text-slate-500">尚無來源統計。</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs text-slate-500">
              <th className="py-1.5 text-left font-medium">來源</th>
              <th className="py-1.5 text-right font-medium">檔數</th>
              <th className="py-1.5 text-right font-medium">平均報酬</th>
              <th className="py-1.5 text-right font-medium">勝率</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((s) => (
              <tr key={s.source} className="border-b border-slate-800/60 last:border-0">
                <td className="py-1.5 text-slate-300">{s.source}</td>
                <td className="py-1.5 text-right text-slate-400">{s.count}</td>
                <td className={`py-1.5 text-right ${returnColorClass(s.avg_return_pct)}`}>
                  {fmtPct(s.avg_return_pct)}
                </td>
                <td className="py-1.5 text-right text-slate-400">{fmtPct(s.win_rate_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
