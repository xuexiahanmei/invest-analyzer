import type { AnalysisListItem, AnalysisStatus } from '@/types/analysis'

const MARKET_LABEL: Record<string, string> = {
  us: '美股',
  crypto: '加密貨幣',
  tw: '台股',
}

// 'succeeded' renders no badge, so only the other two statuses need an entry.
const STATUS_BADGE: Record<Exclude<AnalysisStatus, 'succeeded'>, { label: string; cls: string }> =
  {
    running: { label: '執行中', cls: 'bg-amber-900/40 text-amber-400 animate-pulse' },
    failed: { label: '失敗', cls: 'bg-red-900/40 text-red-400' },
  }

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString('zh-TW', { hour12: false })
  } catch {
    return iso
  }
}

export function HistoryList({
  items,
  activeId,
  onOpen,
}: {
  items: AnalysisListItem[]
  activeId: number | null
  onOpen: (id: number) => void
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">歷史紀錄</h2>
      {items.length === 0 ? (
        <p className="text-xs text-slate-500">尚無紀錄。</p>
      ) : (
        <ul className="max-h-[420px] space-y-1.5 overflow-auto pr-1">
          {items.map((it) => {
            const badge = it.status === 'succeeded' ? null : STATUS_BADGE[it.status]
            return (
              <li key={it.id}>
                <button
                  onClick={() => onOpen(it.id)}
                  className={`w-full rounded px-2.5 py-2 text-left text-xs transition ${
                    activeId === it.id
                      ? 'border border-blue-600/50 bg-blue-600/20'
                      : 'border border-transparent hover:bg-slate-800/60'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-200">
                      #{it.id} · {MARKET_LABEL[it.market] ?? it.market}
                    </span>
                    <span className="flex items-center gap-1.5">
                      {badge && (
                        <span className={`rounded-full px-2 py-0.5 text-xs ${badge.cls}`}>
                          {badge.label}
                        </span>
                      )}
                      <span className="text-slate-500">{it.model}</span>
                    </span>
                  </div>
                  <div
                    className="mt-0.5 truncate text-slate-500"
                    title={`${it.strategy} · ${it.data_source} · ${it.symbols}`}
                  >
                    {it.strategy} · {it.data_source} · {it.symbols}
                  </div>
                  <div className="mt-0.5 text-slate-600">{formatTime(it.created_at)}</div>
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
