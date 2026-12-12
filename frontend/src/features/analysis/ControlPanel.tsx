import { useState } from 'react'
import { MARKET_LABEL, STRATEGY_LABEL } from '@/constants/labels'
import type { AnalyzeRequest, RootInfo } from '@/types/analysis'

export function ControlPanel({
  info,
  loading,
  onRun,
}: {
  info: RootInfo | null
  loading: boolean
  onRun: (b: AnalyzeRequest) => void
}) {
  const markets = info?.markets ?? ['us', 'crypto', 'tw']
  const strategies = info?.strategies ?? ['trend_following']
  const models = info?.allowed_models ?? ['opus', 'sonnet', 'haiku']
  const dataProviders = info?.data_providers ?? []
  const indicatorDefs = info?.indicators ?? []

  const [market, setMarket] = useState('us')
  const [strategy, setStrategy] = useState('trend_following')
  const [model, setModel] = useState('') // empty = backend default
  const [dataSource, setDataSource] = useState('') // empty = backend default
  const [symbols, setSymbols] = useState('')
  const [lookback, setLookback] = useState(120)
  // null = untouched: follow backend defaults (and omit the field on submit),
  // so briefs stay identical to pre-checkbox behavior until the user opts in.
  const [pickedIndicators, setPickedIndicators] = useState<string[] | null>(null)

  const defaultIndicators = indicatorDefs.filter((i) => i.default).map((i) => i.name)
  const activeIndicators = pickedIndicators ?? defaultIndicators
  const toggleIndicator = (name: string) => {
    setPickedIndicators(
      activeIndicators.includes(name)
        ? activeIndicators.filter((n) => n !== name)
        : [...activeIndicators, name],
    )
  }

  // Self-heal during render (not an Effect) when a market switch makes the
  // selected provider unsupported: fall back to the backend default instead
  // of silently submitting an unsupported provider/market combo. This can't
  // cascade into a render loop because once dataSource becomes '', the find()
  // below no longer matches and the guard turns false on the very next render.
  const pickedProvider = dataSource ? dataProviders.find((p) => p.name === dataSource) : undefined
  if (pickedProvider && !pickedProvider.markets.includes(market)) {
    setDataSource('')
  }

  const submit = () => {
    onRun({
      market,
      strategy,
      model: model || undefined,
      data_source: dataSource || undefined,
      symbols: symbols.trim()
        ? symbols.split(',').map((s) => s.trim()).filter(Boolean)
        : undefined,
      lookback_days: lookback,
      indicators: pickedIndicators ?? undefined,
    })
  }

  const selCls =
    'bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-sm focus:outline-none focus:border-blue-500'
  const lblCls = 'text-xs text-slate-400 mb-1'

  return (
    <div className="m-6 rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="flex flex-wrap items-end gap-4">
        <label className="flex flex-col">
          <span className={lblCls}>市場</span>
          <select className={selCls} value={market} onChange={(e) => setMarket(e.target.value)}>
            {markets.map((m) => (
              <option key={m} value={m}>
                {MARKET_LABEL[m] ?? m}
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
            <option value="">預設（{info?.default_model ?? 'sonnet'}）</option>
            {models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col">
          <span className={lblCls}>資料來源</span>
          <select
            className={selCls}
            value={dataSource}
            onChange={(e) => setDataSource(e.target.value)}
          >
            <option value="">預設（{info?.default_data_provider ?? 'yfinance'}）</option>
            {dataProviders.map((p) => {
              const unsupported = !p.markets.includes(market)
              // Missing API key takes priority over market mismatch when both apply,
              // since it's the more fundamental reason the option can't be used.
              const suffix = !p.ready ? '（未設金鑰）' : unsupported ? '（不支援此市場）' : ''
              return (
                <option key={p.name} value={p.name} disabled={!p.ready || unsupported}>
                  {p.label}
                  {suffix}
                </option>
              )
            })}
          </select>
        </label>

        <label className="flex flex-col">
          <span className={lblCls}>回看天數</span>
          <input
            type="number"
            className={`${selCls} w-24`}
            value={lookback}
            min={10}
            max={730}
            onChange={(e) => setLookback(Number(e.target.value))}
          />
        </label>

        <label className="flex flex-1 flex-col" style={{ minWidth: 200 }}>
          <span className={lblCls}>標的（逗號分隔，留空用 watchlist）</span>
          <input
            type="text"
            className={selCls}
            placeholder="例：AAPL, NVDA"
            value={symbols}
            onChange={(e) => setSymbols(e.target.value)}
          />
        </label>

        <button
          onClick={submit}
          disabled={loading}
          className="rounded bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? '分析中…' : '開始分析'}
        </button>
      </div>

      {indicatorDefs.length > 0 && (
        <div className="mt-3 border-t border-slate-800 pt-3">
          <div className={lblCls}>技術指標（勾選的計算結果會餵給 AI；收盤價恆提供）</div>
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {indicatorDefs.map((ind) => (
              <label
                key={ind.name}
                title={ind.description}
                className="flex cursor-pointer items-center gap-1.5 text-sm text-slate-300"
              >
                <input
                  type="checkbox"
                  className="accent-blue-600"
                  checked={activeIndicators.includes(ind.name)}
                  onChange={() => toggleIndicator(ind.name)}
                />
                {ind.label}
              </label>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
