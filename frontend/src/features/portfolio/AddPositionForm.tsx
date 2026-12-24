import { useState } from 'react'
import { Field } from '@/components'
import { CARD_CLS, INPUT_CLS, PRIMARY_BUTTON_CLS, SECONDARY_BUTTON_CLS } from '@/constants/styles'
import { todayIso } from '@/utils/format'
import type { NewPosition, PositionDirection } from '@/types/portfolio'
import { toNewPosition, type PositionDraft } from './drafts'

export function AddPositionForm({
  initial,
  hint,
  sources,
  saving,
  onSubmit,
  onCancel,
}: {
  initial: PositionDraft
  hint?: string
  /** Names already in use, offered as suggestions. */
  sources: string[]
  saving: boolean
  onSubmit: (position: NewPosition) => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState(initial)
  const set = (changes: Partial<PositionDraft>) => setDraft({ ...draft, ...changes })
  const isComplete = draft.symbol.trim() !== '' && draft.source.trim() !== '' && draft.entryDate !== ''

  const priceField = (label: string, key: 'entryPrice' | 'stop' | 'target', placeholder: string) => (
    <Field label={label}>
      <input
        type="number"
        min={0}
        step="any"
        className={`${INPUT_CLS} w-32`}
        value={draft[key]}
        placeholder={placeholder}
        onChange={(e) => set({ [key]: e.target.value })}
      />
    </Field>
  )

  return (
    <form
      className={`${CARD_CLS} space-y-3`}
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit(toNewPosition(draft))
      }}
    >
      <h2 className="text-sm font-semibold text-slate-300">新增部位</h2>
      {hint && <p className="text-xs text-amber-300">{hint}</p>}
      <div className="flex flex-wrap items-end gap-4">
        <Field label="代號">
          <input
            className={`${INPUT_CLS} w-32`}
            maxLength={20}
            value={draft.symbol}
            placeholder="AAPL / 2330.TW"
            onChange={(e) => set({ symbol: e.target.value })}
          />
        </Field>
        <Field label="方向">
          <select
            className={INPUT_CLS}
            value={draft.direction}
            onChange={(e) => set({ direction: e.target.value as PositionDirection })}
          >
            <option value="long">做多</option>
            <option value="short">做空</option>
          </select>
        </Field>
        <Field label="進場日">
          <input
            type="date"
            max={todayIso()}
            className={INPUT_CLS}
            value={draft.entryDate}
            onChange={(e) => set({ entryDate: e.target.value })}
          />
        </Field>
        {priceField('進場價', 'entryPrice', '當日收盤')}
        {priceField('停損價', 'stop', '不設')}
        {priceField('停利價', 'target', '不設')}
        <Field label="來源(績效依來源統計)">
          <input
            className={`${INPUT_CLS} w-40`}
            list="position-sources"
            maxLength={50}
            value={draft.source}
            onChange={(e) => set({ source: e.target.value })}
          />
          <datalist id="position-sources">
            {sources.map((source) => (
              <option key={source} value={source} />
            ))}
          </datalist>
        </Field>
        <Field label="備註" className="min-w-[160px] flex-1">
          <input
            className={INPUT_CLS}
            maxLength={500}
            value={draft.note}
            onChange={(e) => set({ note: e.target.value })}
          />
        </Field>
        <button type="submit" disabled={!isComplete || saving} className={PRIMARY_BUTTON_CLS}>
          {saving ? '儲存中…' : '加入'}
        </button>
        <button type="button" onClick={onCancel} className={SECONDARY_BUTTON_CLS}>
          取消
        </button>
      </div>
      <p className="text-xs text-slate-500">
        以進場日收盤進場,隔天起碰到停損或停利就出場(同一天都碰到算停損)。模擬倉只看漲跌幅,不計股數。
      </p>
    </form>
  )
}
