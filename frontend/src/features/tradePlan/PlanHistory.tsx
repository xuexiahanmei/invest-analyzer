import { STRATEGY_LABEL } from '@/constants/labels'
import { fmtDateTime } from '@/utils/format'
import type { PlanDirection, TradePlanListItem } from '@/types/tradePlan'
import { DIRECTION_LABEL, TIMEFRAME_LABEL } from './labels'
import { OutcomeBadge } from './OutcomeBadge'

// Taiwan convention: bullish red, bearish green.
const DIRECTION_BADGE: Record<PlanDirection, string> = {
  bullish: 'bg-red-900/40 text-red-300',
  bearish: 'bg-green-900/40 text-green-300',
  neutral: 'bg-slate-800 text-slate-300',
}

function StatusBadge({ item }: { item: TradePlanListItem }) {
  if (item.status === 'running') {
    return <span className="animate-pulse rounded-full bg-amber-900/40 px-2 py-0.5 text-amber-400">執行中</span>
  }
  if (item.status === 'failed' || !item.direction) {
    return <span className="rounded-full bg-red-900/40 px-2 py-0.5 text-red-400">失敗</span>
  }
  return (
    <span className={`rounded-full px-2 py-0.5 ${DIRECTION_BADGE[item.direction]}`}>
      {DIRECTION_LABEL[item.direction]}
    </span>
  )
}

export function PlanHistory({
  items,
  activeId,
  onOpen,
}: {
  items: TradePlanListItem[]
  activeId: number | null
  onOpen: (id: number) => void
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">歷史計畫</h2>
      {items.length === 0 ? (
        <p className="text-xs text-slate-500">尚無紀錄。</p>
      ) : (
        <ul className="max-h-[640px] space-y-1.5 overflow-auto pr-1">
          {items.map((it) => (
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
                    #{it.id} · {it.symbol}
                  </span>
                  <StatusBadge item={it} />
                </div>
                <div className="mt-0.5 truncate text-slate-500">
                  {TIMEFRAME_LABEL[it.interval] ?? it.interval}K · {STRATEGY_LABEL[it.strategy] ?? it.strategy} ·{' '}
                  {it.model}
                </div>
                <div className="mt-1 flex items-center justify-between gap-2">
                  <span className="text-slate-600">{fmtDateTime(it.created_at)}</span>
                  <OutcomeBadge status={it.outcome} r={it.r_multiple} />
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
