import { useState } from 'react'
import { STRATEGY_LABEL } from '@/constants/labels'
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

  const strategies = info?.strategies ?? ['trend_following']
  const models = info?.allowed_models ?? ['opus', 'sonnet', 'haiku']
  const providers = info?.data_providers ?? []
  const canRun = !running && symbol.trim() !== ''

  const selCls =
    'bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-sm focus:outline-none focus:border-blue-500'
  const lblCls = 'text-xs text-slate-400 mb-1'

  return (
    <div className="mx-6 mt-4 flex flex-wrap items-end gap-4 rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <label className="flex flex-col">
        <span className={lblCls}>代號(Enter 載入圖表)</span>
        <input
          className={`${selCls} w-36`}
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
      </label>

      <label className="flex flex-col">
        <span className={lblCls}>資料來源</span>
        <select className={selCls} value={dataSource} onChange={(e) => onDataSourceChange(e.target.value)}>
          <option value="">預設({info?.default_data_provider ?? 'yfinance'})</option>
          {providers.map((p) => (
            <option key={p.name} value={p.name} disabled={!p.ready || !p.markets.includes(market)}>
              {p.label}
              {!p.ready ? '(未設金鑰)' : !p.markets.includes(market) ? '(不支援此市場)' : ''}
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col">
        <span className={lblCls}>策略</span>
        <select className={selCls} value={strategy} onChange={(e) => setStrategy(e.target.value)}>
          {strategies.map((s) => (
            <option key={s} value={s}>
              {STRATEGY_LABEL[s] ?? s}
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col">
        <span className={lblCls}>模型</span>
        <select className={selCls} value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="">預設({info?.default_model ?? 'sonnet'})</option>
          {models.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </label>

      <button
        onClick={() => onAnalyze(strategy, model)}
        disabled={!canRun}
        className="rounded bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {running ? 'AI 分析中…' : 'AI 擬定計畫'}
      </button>
    </div>
  )
}
