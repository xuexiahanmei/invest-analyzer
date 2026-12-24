import { Fragment, useState } from 'react'
import { CARD_CLS, INPUT_CLS, LINK_BUTTON_CLS } from '@/constants/styles'
import type { Position, PositionExitReason } from '@/types/portfolio'
import { fmtPct, fmtQuote, priceInputValue, returnColorClass, todayIso } from '@/utils/format'

const EXIT_BADGE: Record<PositionExitReason, { label: string; cls: string }> = {
  invalid: { label: '已停損', cls: 'bg-green-900/40 text-green-400' },
  target: { label: '已停利', cls: 'bg-red-900/40 text-red-400' },
  manual: { label: '已平倉', cls: 'bg-slate-700/60 text-slate-300' },
}
const OPEN_BADGE = { label: '持有', cls: 'bg-blue-900/40 text-blue-300' }

function StatusBadge({ position: p }: { position: Position }) {
  const badge = p.exit_reason ? EXIT_BADGE[p.exit_reason] : OPEN_BADGE
  return (
    <span className="flex items-center gap-1.5">
      <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs ${badge.cls}`}>{badge.label}</span>
      {p.confirm_touched && <span className="whitespace-nowrap text-xs text-amber-400">✓觸確認</span>}
    </span>
  )
}

const td = 'px-2 py-2'
const tdRight = `${td} text-right tabular-nums`

export function PositionsTable({
  positions,
  busy,
  onClosePosition,
  onRemove,
}: {
  positions: Position[]
  /** A change is being saved: every button waits. */
  busy: boolean
  /** Resolves to false when the backend refused, so the inputs stay open. */
  onClosePosition: (id: number, exitPrice: number, exitDate: string) => Promise<boolean>
  onRemove: (position: Position) => void
}) {
  const [closingId, setClosingId] = useState<number | null>(null)

  return (
    <section className={CARD_CLS}>
      <h2 className="mb-3 text-sm font-semibold text-slate-300">持倉明細</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs text-slate-500">
              {['代號', '來源', '進場日'].map((label) => (
                <th key={label} className={`${td} text-left font-medium`}>
                  {label}
                </th>
              ))}
              {['進場價', '現價/出場價', '報酬%', '停損', '停利'].map((label) => (
                <th key={label} className={`${td} whitespace-nowrap text-right font-medium`}>
                  {label}
                </th>
              ))}
              {['狀態', '備註'].map((label) => (
                <th key={label} className={`${td} text-left font-medium`}>
                  {label}
                </th>
              ))}
              <th className={td} />
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => {
              const isOpen = p.status === 'open'
              return (
                <Fragment key={p.id}>
                  <tr className="border-b border-slate-800/60 hover:bg-slate-800/30">
                    <td className={`${td} whitespace-nowrap font-medium text-slate-200`}>
                      {p.symbol}
                      <span className="ml-1 text-xs text-slate-500">
                        {p.market}
                        {p.direction === 'short' && ' · 空'}
                      </span>
                    </td>
                    <td className={`${td} text-slate-400`}>{p.source}</td>
                    <td className={`${td} whitespace-nowrap text-slate-400`}>{p.entry_date}</td>
                    <td className={`${tdRight} text-slate-300`}>{fmtQuote(p.entry_price)}</td>
                    <td
                      className={`${tdRight} text-slate-300`}
                      title={isOpen ? `報價日:${p.last_date ?? '—'}` : `出場日:${p.exit_date ?? '—'}`}
                    >
                      {fmtQuote(isOpen ? p.last_price : p.exit_price)}
                    </td>
                    <td className={`${tdRight} font-medium ${returnColorClass(p.return_pct)}`}>
                      {fmtPct(p.return_pct)}
                    </td>
                    <td className={`${tdRight} text-slate-500`}>{fmtQuote(p.invalid)}</td>
                    <td className={`${tdRight} text-slate-500`}>{fmtQuote(p.target)}</td>
                    <td className={td}>
                      <StatusBadge position={p} />
                    </td>
                    <td
                      className={`${td} max-w-[160px] truncate text-xs text-slate-500`}
                      title={p.note ?? undefined}
                    >
                      {p.note ?? '—'}
                    </td>
                    <td className={`${td} space-x-3 whitespace-nowrap text-right`}>
                      {isOpen && (
                        <button
                          onClick={() => setClosingId(closingId === p.id ? null : p.id)}
                          disabled={busy}
                          aria-label={`平倉 ${p.symbol}`}
                          className={LINK_BUTTON_CLS}
                        >
                          平倉
                        </button>
                      )}
                      <button
                        onClick={() => onRemove(p)}
                        disabled={busy}
                        aria-label={`刪除 ${p.symbol}`}
                        className="text-xs text-slate-500 hover:text-red-400 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        刪除
                      </button>
                    </td>
                  </tr>
                  {closingId === p.id && isOpen && (
                    <CloseRow
                      position={p}
                      busy={busy}
                      onCancel={() => setClosingId(null)}
                      onSubmit={async (price, date) => {
                        if (await onClosePosition(p.id, price, date)) setClosingId(null)
                      }}
                    />
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

/** The row under a position where its exit price and date are filled in. */
function CloseRow({
  position,
  busy,
  onSubmit,
  onCancel,
}: {
  position: Position
  busy: boolean
  onSubmit: (exitPrice: number, exitDate: string) => Promise<void>
  onCancel: () => void
}) {
  const [price, setPrice] = useState(priceInputValue(position.last_price))
  const [date, setDate] = useState(position.last_date ?? todayIso())

  return (
    <tr className="border-b border-slate-800/60 bg-slate-800/20">
      <td colSpan={11} className="px-2 py-3">
        <form
          className="flex flex-wrap items-center justify-end gap-3 text-xs text-slate-400"
          onSubmit={(e) => {
            e.preventDefault()
            void onSubmit(Number(price), date)
          }}
        >
          <span className="font-medium text-slate-200">平倉 {position.symbol}</span>
          <label>
            出場價{' '}
            <input
              type="number"
              min={0}
              step="any"
              required
              className={`${INPUT_CLS} w-28`}
              value={price}
              onChange={(e) => setPrice(e.target.value)}
            />
          </label>
          <label>
            出場日{' '}
            <input
              type="date"
              min={position.entry_date}
              max={todayIso()}
              required
              className={INPUT_CLS}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
          <button type="submit" disabled={busy} className={LINK_BUTTON_CLS}>
            {busy ? '處理中…' : '確認平倉'}
          </button>
          <button type="button" onClick={onCancel} className="text-slate-500 hover:text-slate-300">
            取消
          </button>
        </form>
      </td>
    </tr>
  )
}
