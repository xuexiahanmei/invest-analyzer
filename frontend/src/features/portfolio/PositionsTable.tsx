import { useState } from 'react'
import type { Position, PositionStatus } from '@/types/portfolio'
import { fmtPct, fmtPrice, returnColorClass } from '@/utils/format'

const STATUS_BADGE: Record<PositionStatus, { label: string; cls: string }> = {
  open: { label: '持有', cls: 'bg-slate-800 text-slate-300' },
  stopped: { label: '已停損', cls: 'bg-red-900/40 text-red-400' },
}

// Tooltip for the price cell: exit info for stopped rows, quote date for open ones.
function priceTitle(p: Position): string | undefined {
  if (p.status === 'stopped') {
    return `出場日:${p.exit_date ?? '—'}${p.exit_reason ? `(${p.exit_reason})` : ''}`
  }
  return p.last_date ? `報價日:${p.last_date}` : undefined
}

export function PositionsTable({
  positions,
  onRemove,
}: {
  positions: Position[]
  onRemove: (id: number) => Promise<void>
}) {
  // Disable the clicked row's delete button while its DELETE request runs.
  const [removingId, setRemovingId] = useState<number | null>(null)

  const remove = async (id: number) => {
    setRemovingId(id)
    try {
      await onRemove(id)
    } finally {
      setRemovingId(null)
    }
  }

  return (
    <section className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">持倉明細</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs text-slate-500">
              <th className="px-2 py-2 text-left font-medium">代號</th>
              <th className="px-2 py-2 text-left font-medium">來源</th>
              <th className="px-2 py-2 text-left font-medium">進場日</th>
              <th className="px-2 py-2 text-right font-medium">進場價</th>
              <th className="px-2 py-2 text-right font-medium">現價/出場價</th>
              <th className="px-2 py-2 text-right font-medium">報酬%</th>
              <th className="px-2 py-2 text-left font-medium">狀態</th>
              <th className="px-2 py-2 text-left font-medium">備註</th>
              <th className="px-2 py-2" />
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => {
              const badge = STATUS_BADGE[p.status]
              // Stopped rows show the exit price; open rows show the last quote.
              const price = p.status === 'stopped' ? p.exit_price : p.last_price
              return (
                <tr key={p.id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                  <td className="px-2 py-2 font-medium text-slate-200">
                    {p.symbol}
                    <span className="ml-1 text-xs text-slate-500">{p.market}</span>
                  </td>
                  <td className="px-2 py-2 text-slate-400">{p.source}</td>
                  <td className="px-2 py-2 text-slate-400">{p.entry_date}</td>
                  <td className="px-2 py-2 text-right text-slate-300">
                    {fmtPrice(p.entry_price)}
                  </td>
                  <td className="px-2 py-2 text-right text-slate-300" title={priceTitle(p)}>
                    {fmtPrice(price)}
                  </td>
                  <td
                    className={`px-2 py-2 text-right font-medium ${returnColorClass(p.return_pct)}`}
                  >
                    {fmtPct(p.return_pct)}
                  </td>
                  <td className="px-2 py-2">
                    <span className="flex items-center gap-1.5">
                      <span
                        className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${badge.cls}`}
                      >
                        {badge.label}
                      </span>
                      {p.confirm_touched && (
                        <span className="whitespace-nowrap text-xs text-amber-400">✓觸確認</span>
                      )}
                    </span>
                  </td>
                  <td
                    className="max-w-[200px] truncate px-2 py-2 text-xs text-slate-500"
                    title={p.note ?? undefined}
                  >
                    {p.note ?? '—'}
                  </td>
                  <td className="px-2 py-2 text-right">
                    <button
                      onClick={() => void remove(p.id)}
                      disabled={removingId === p.id}
                      title="刪除此部位"
                      aria-label={`刪除 ${p.symbol}`}
                      className="rounded px-1.5 py-0.5 text-xs text-slate-500 hover:bg-red-950/50 hover:text-red-400 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {removingId === p.id ? '…' : '✕'}
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
