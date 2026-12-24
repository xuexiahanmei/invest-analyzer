import { useState } from 'react'
import {
  DataSourceSelect,
  Field,
  IndicatorPicker,
  ModelSelect,
  StrategySelect,
  TimeframeSelect,
} from '@/components'
import { MARKET_LABEL } from '@/constants/labels'
import { CARD_CLS, INPUT_CLS, PRIMARY_BUTTON_CLS, SECONDARY_BUTTON_CLS } from '@/constants/styles'
import { guessMarket, parseSymbols, usableDataSource } from '@/utils/market'
import type { RootInfo } from '@/types/analysis'
import type { JobInput, Schedule, Task, Weekday } from '@/types/schedule'
import { TASK_LABEL, WEEKDAYS, localRunTimes, timezoneLabel } from './describe'
import { LOCAL_TIMEZONE, jobFromDraft, type JobDraft } from './draft'

const INTERVAL_HOURS = [1, 2, 3, 4, 6, 8, 12]
const MAX_SYMBOLS = { analysis: 20, trade_plan: 10 } // as in backend/app/schemas/schedule.py

const SCHEDULE_TYPES: { value: Schedule['type']; label: string }[] = [
  { value: 'weekly', label: '每週固定時間' },
  { value: 'interval', label: '每隔幾小時' },
  { value: 'once', label: '只跑一次' },
]

const TASK_HINT: Record<Task['kind'], string> = {
  analysis: '對一組標的產生一份分析報告,出現在儀表板的歷史紀錄。每次會用到 Claude 額度。',
  trade_plan: '每個代號各擬一份交易計畫,出現在交易計畫頁。每個代號都會用到一次 Claude 額度。',
  vcp_scan: '掃全部美股,約 3 分鐘,不用 AI。建議美東時間 18:00 以後,Yahoo 的當日日線才齊。',
  portfolio_refresh: '更新報價,碰到停損或停利的部位會自動出場。不用 AI。',
  scorecard_refresh: '用最新的 K 線重新評估每份交易計畫。不用 AI。',
}

type FormPartProps = { draft: JobDraft; set: (changes: Partial<JobDraft>) => void }

export function JobForm({
  title,
  initial,
  info,
  saving,
  onSubmit,
  onCancel,
}: {
  title: string
  initial: JobDraft
  info: RootInfo | null
  saving: boolean
  onSubmit: (job: JobInput) => void
  onCancel: () => void
}) {
  const [typed, setTyped] = useState(initial)
  const set = (changes: Partial<JobDraft>) => setTyped({ ...typed, ...changes })

  // The picked source may not serve the picked market; fall back to the default then.
  const markets =
    typed.taskKind === 'trade_plan' ? parseSymbols(typed.symbols).map(guessMarket) : [typed.market]
  const draft = { ...typed, dataSource: usableDataSource(info, typed.dataSource, markets) }

  const problem = missingPart(draft)

  return (
    <form
      className={`${CARD_CLS} space-y-4`}
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit(jobFromDraft(draft))
      }}
    >
      <h2 className="text-sm font-semibold text-slate-300">{title}</h2>

      <div className="flex flex-wrap items-end gap-4">
        <Field label="名稱">
          <input
            className={`${INPUT_CLS} w-56`}
            value={draft.name}
            maxLength={50}
            placeholder="例:開盤前看美股"
            onChange={(e) => set({ name: e.target.value })}
          />
        </Field>
        <Field label="什麼時候">
          <select
            className={INPUT_CLS}
            value={draft.scheduleType}
            onChange={(e) => set({ scheduleType: e.target.value as Schedule['type'] })}
          >
            {SCHEDULE_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </Field>
        <TimeFields draft={draft} set={set} />
      </div>

      <div className="space-y-3 border-t border-slate-800 pt-4">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="做什麼">
            <select
              className={INPUT_CLS}
              value={draft.taskKind}
              onChange={(e) => set({ taskKind: e.target.value as Task['kind'] })}
            >
              {Object.entries(TASK_LABEL).map(([kind, label]) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <TaskFields draft={draft} set={set} info={info} markets={markets} />
        </div>
        <p className="text-xs text-slate-500">{TASK_HINT[draft.taskKind]}</p>
        {draft.taskKind === 'analysis' && (
          <IndicatorPicker
            indicators={info?.indicators ?? []}
            value={draft.indicators}
            onChange={(indicators) => set({ indicators })}
          />
        )}
      </div>

      <div className="flex flex-wrap items-center gap-4 border-t border-slate-800 pt-4 text-sm text-slate-300">
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            className="accent-blue-600"
            checked={draft.catchUp}
            onChange={(e) => set({ catchUp: e.target.checked })}
          />
          時間到的時候後端沒開,下次啟動後補跑一次
        </label>
        <div className="ml-auto flex items-center gap-3">
          {problem && <span className="text-xs text-slate-500">{problem}</span>}
          <button type="button" onClick={onCancel} className={SECONDARY_BUTTON_CLS}>
            取消
          </button>
          <button type="submit" disabled={problem !== '' || saving} className={PRIMARY_BUTTON_CLS}>
            {saving ? '儲存中…' : '儲存'}
          </button>
        </div>
      </div>
    </form>
  )
}

/** What still has to be filled in before the job can be saved; '' when nothing. */
function missingPart(draft: JobDraft): string {
  if (!draft.name.trim()) return '請填名稱'
  if (draft.scheduleType === 'weekly' && draft.days.length === 0) return '請至少選一天'
  if (draft.scheduleType === 'weekly' && !draft.time) return '請填時間'
  if (draft.scheduleType === 'once' && !draft.runAt) return '請填日期與時間'
  if (draft.taskKind === 'analysis' || draft.taskKind === 'trade_plan') {
    const count = parseSymbols(draft.symbols).length
    const limit = MAX_SYMBOLS[draft.taskKind]
    if (count === 0 && draft.taskKind === 'trade_plan') return '請填代號'
    if (count > limit) return `最多 ${limit} 個代號`
  }
  return ''
}

function TimeFields({ draft, set }: FormPartProps) {
  if (draft.scheduleType === 'interval') {
    return (
      <>
        <Field label="間隔">
          <select
            className={INPUT_CLS}
            value={draft.hours}
            onChange={(e) => set({ hours: Number(e.target.value) })}
          >
            {INTERVAL_HOURS.map((hours) => (
              <option key={hours} value={hours}>
                {hours} 小時
              </option>
            ))}
          </select>
        </Field>
        <p className="pb-2 text-xs text-slate-500">你的時間:{localRunTimes(draft.hours).join('、')}</p>
      </>
    )
  }

  const toggleDay = (day: Weekday) =>
    set({ days: draft.days.includes(day) ? draft.days.filter((d) => d !== day) : [...draft.days, day] })
  const timezones = [...new Set([LOCAL_TIMEZONE, 'America/New_York', 'Asia/Taipei', 'UTC', draft.timezone])]

  return (
    <>
      {draft.scheduleType === 'weekly' ? (
        <>
          <div>
            <div className="mb-1 text-xs text-slate-400">星期</div>
            <div className="flex gap-1">
              {WEEKDAYS.map((day) => (
                <button
                  key={day.value}
                  type="button"
                  aria-pressed={draft.days.includes(day.value)}
                  aria-label={`週${day.label}`}
                  onClick={() => toggleDay(day.value)}
                  className={`rounded px-2.5 py-1.5 text-sm ${
                    draft.days.includes(day.value)
                      ? 'bg-blue-600 text-white'
                      : 'bg-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {day.label}
                </button>
              ))}
            </div>
          </div>
          <Field label="時間">
            <input
              type="time"
              className={INPUT_CLS}
              value={draft.time}
              onChange={(e) => set({ time: e.target.value })}
            />
          </Field>
        </>
      ) : (
        <Field label="日期與時間">
          <input
            type="datetime-local"
            className={INPUT_CLS}
            value={draft.runAt}
            onChange={(e) => set({ runAt: e.target.value })}
          />
        </Field>
      )}
      <Field label="時區(美東會自動換夏令時間)">
        <select className={INPUT_CLS} value={draft.timezone} onChange={(e) => set({ timezone: e.target.value })}>
          {timezones.map((timezone) => (
            <option key={timezone} value={timezone}>
              {timezoneLabel(timezone)}
            </option>
          ))}
        </select>
      </Field>
    </>
  )
}

function TaskFields({ draft, set, info, markets }: FormPartProps & {
  info: RootInfo | null
  markets: string[]
}) {
  const isAnalysis = draft.taskKind === 'analysis'
  if (!isAnalysis && draft.taskKind !== 'trade_plan') return null
  return (
    <>
      {isAnalysis && (
        <Field label="市場">
          <select className={INPUT_CLS} value={draft.market} onChange={(e) => set({ market: e.target.value })}>
            {(info?.markets ?? [draft.market]).map((m) => (
              <option key={m} value={m}>
                {MARKET_LABEL[m] ?? m}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field label={isAnalysis ? '標的(逗號分隔,留空用 watchlist)' : `代號(逗號分隔,最多 ${MAX_SYMBOLS.trade_plan} 個)`}>
        <input
          className={`${INPUT_CLS} w-60`}
          value={draft.symbols}
          placeholder="例:AAPL, NVDA"
          onChange={(e) => set({ symbols: e.target.value })}
        />
      </Field>
      <TimeframeSelect
        info={info}
        value={draft.timeframe}
        onChange={(timeframe) => set({ timeframe })}
        dataSource={draft.dataSource}
      />
      <StrategySelect info={info} value={draft.strategy} onChange={(strategy) => set({ strategy })} />
      <ModelSelect info={info} value={draft.model} onChange={(model) => set({ model })} />
      <DataSourceSelect
        info={info}
        value={draft.dataSource}
        onChange={(dataSource) => set({ dataSource })}
        markets={markets}
      />
    </>
  )
}
