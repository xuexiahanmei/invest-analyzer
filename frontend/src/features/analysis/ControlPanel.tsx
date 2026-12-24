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
import { INPUT_CLS, PRIMARY_BUTTON_CLS } from '@/constants/styles'
import { parseSymbols, usableDataSource } from '@/utils/market'
import type { AnalyzeRequest, RootInfo } from '@/types/analysis'
import type { Timeframe } from '@/types/tradePlan'

export function ControlPanel({
  info,
  running,
  onRun,
}: {
  info: RootInfo | null
  running: boolean
  onRun: (b: AnalyzeRequest) => void
}) {
  const [market, setMarket] = useState('us')
  const [strategy, setStrategy] = useState('trend_following')
  const [model, setModel] = useState('') // empty = backend default
  const [pickedSource, setPickedSource] = useState('') // empty = backend default
  const [timeframe, setTimeframe] = useState<Timeframe>('1d')
  const [lookback, setLookback] = useState('') // empty = enough history for every indicator
  const [symbols, setSymbols] = useState('')
  const [indicators, setIndicators] = useState<string[] | null>(null) // null = backend defaults

  // A market switch can make the picked source unusable; fall back to the default then.
  const dataSource = usableDataSource(info, pickedSource, [market])

  const submit = () => {
    const picked = parseSymbols(symbols)
    onRun({
      market,
      strategy,
      model: model || undefined,
      data_source: dataSource || undefined,
      interval: timeframe,
      lookback_days: lookback ? Number(lookback) : undefined,
      symbols: picked.length > 0 ? picked : undefined,
      indicators: indicators ?? undefined,
    })
  }

  return (
    <div className="m-6 space-y-3 rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="flex flex-wrap items-end gap-4">
        <Field label="市場">
          <select className={INPUT_CLS} value={market} onChange={(e) => setMarket(e.target.value)}>
            {(info?.markets ?? [market]).map((m) => (
              <option key={m} value={m}>
                {MARKET_LABEL[m] ?? m}
              </option>
            ))}
          </select>
        </Field>
        <StrategySelect info={info} value={strategy} onChange={setStrategy} />
        <ModelSelect info={info} value={model} onChange={setModel} />
        <DataSourceSelect info={info} value={dataSource} onChange={setPickedSource} markets={[market]} />
        <TimeframeSelect info={info} value={timeframe} onChange={setTimeframe} dataSource={dataSource} />
        <Field label="回看天數">
          <input
            type="number"
            className={`${INPUT_CLS} w-24`}
            value={lookback}
            min={1}
            placeholder="自動"
            title="留空會依 K 棒週期抓足夠算完所有指標的天數(日 K 是 400 天)"
            onChange={(e) => setLookback(e.target.value)}
          />
        </Field>
        <Field label="標的(逗號分隔,留空用 watchlist)" className="min-w-[200px] flex-1">
          <input
            type="text"
            className={INPUT_CLS}
            placeholder="例:AAPL, NVDA"
            value={symbols}
            onChange={(e) => setSymbols(e.target.value)}
          />
        </Field>
        <button onClick={submit} disabled={running} className={PRIMARY_BUTTON_CLS}>
          {running ? '分析中…' : '開始分析'}
        </button>
      </div>

      <div className="border-t border-slate-800 pt-3">
        <IndicatorPicker indicators={info?.indicators ?? []} value={indicators} onChange={setIndicators} />
      </div>
    </div>
  )
}
