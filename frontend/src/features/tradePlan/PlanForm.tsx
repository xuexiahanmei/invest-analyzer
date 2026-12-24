import { useState } from 'react'
import { DataSourceSelect, Field, ModelSelect, StrategySelect } from '@/components'
import { INPUT_CLS, PRIMARY_BUTTON_CLS } from '@/constants/styles'
import type { RootInfo } from '@/types/analysis'

export function PlanForm({
  info,
  symbol,
  symbolOptions,
  market,
  dataSource,
  running,
  onSymbolChange,
  onSymbolCommit,
  onDataSourceChange,
  onAnalyze,
}: {
  info: RootInfo | null
  /** The symbol being typed; committed (and charted) on Enter or blur. */
  symbol: string
  symbolOptions: string[]
  /** Market of the charted symbol: decides which data sources are usable. */
  market: string
  dataSource: string
  running: boolean
  onSymbolChange: (value: string) => void
  onSymbolCommit: () => void
  onDataSourceChange: (value: string) => void
  onAnalyze: (strategy: string, model: string) => void
}) {
  const [strategy, setStrategy] = useState('trend_following')
  const [model, setModel] = useState('') // empty = backend default
  const canRun = !running && symbol.trim() !== ''

  return (
    <div className="mx-6 mt-4 flex flex-wrap items-end gap-4 rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <Field label="代號(Enter 載入圖表)">
        <input
          className={`${INPUT_CLS} w-36`}
          list="plan-symbols"
          value={symbol}
          placeholder="BTC-USD / AAPL / 2330.TW"
          onChange={(e) => onSymbolChange(e.target.value)}
          onBlur={onSymbolCommit}
          onKeyDown={(e) => e.key === 'Enter' && onSymbolCommit()}
        />
        <datalist id="plan-symbols">
          {symbolOptions.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
      </Field>
      <DataSourceSelect info={info} value={dataSource} onChange={onDataSourceChange} markets={[market]} />
      <StrategySelect info={info} value={strategy} onChange={setStrategy} />
      <ModelSelect info={info} value={model} onChange={setModel} />
      <button onClick={() => onAnalyze(strategy, model)} disabled={!canRun} className={PRIMARY_BUTTON_CLS}>
        {running ? 'AI 分析中…' : 'AI 擬定計畫'}
      </button>
    </div>
  )
}
