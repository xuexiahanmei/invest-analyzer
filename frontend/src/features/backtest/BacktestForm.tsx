import { useState } from 'react'
import { guessMarket } from '@/utils/market'
import type { DataProviderInfo } from '@/types/analysis'
import type { BacktestRequest, BacktestStrategyInfo } from '@/types/backtest'

const CHIP_COLUMNS = new Set(['ForeignNet', 'TrustNet', 'DealerNet', 'MarginBalance', 'ShortBalance'])

export function BacktestForm({
  strategies,
  providers,
  defaultProvider,
  loading,
  onRun,
}: {
  strategies: BacktestStrategyInfo[]
  providers: DataProviderInfo[]
  defaultProvider: string
  loading: boolean
  onRun: (req: BacktestRequest) => void
}) {
  const [symbol, setSymbol] = useState('SPY')
  const [picked, setPicked] = useState<string[]>(['trend_200ma'])
  const [dataSource, setDataSource] = useState('') // empty = backend default
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [costPct, setCostPct] = useState(0.1)

  const market = guessMarket(symbol)
  const usable = (p: DataProviderInfo) => p.ready && p.markets.includes(market)

  // Self-heal during render when a symbol change makes the picked source
  // unusable (same pattern as the analysis ControlPanel): fall back to default.
  const pickedProvider = providers.find((p) => p.name === dataSource)
  if (pickedProvider && !usable(pickedProvider)) {
    setDataSource('')
  }

  const toggle = (name: string) =>
    setPicked(picked.includes(name) ? picked.filter((n) => n !== name) : [...picked, name])

  const submit = () =>
    onRun({
      symbol: symbol.trim(),
      // Keep the registry order so colors stay stable between runs.
      strategies: strategies.map((s) => s.name).filter((n) => picked.includes(n)),
      start: start || undefined,
      end: end || undefined,
      cost: costPct / 100,
      data_source: dataSource || undefined,
    })

  const inputCls =
    'bg-slate-900 border border-slate-700 rounded px-2 py-1.5 text-sm focus:outline-none focus:border-blue-500'
  const lblCls = 'text-xs text-slate-400 mb-1'
  const canRun = !loading && symbol.trim() !== '' && picked.length > 0

  return (
    <div className="mx-6 mt-4 space-y-4 rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col">
          <label className={lblCls}>代號</label>
          <input
            className={`${inputCls} w-32`}
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && canRun && submit()}
            placeholder="SPY / 2330.TW"
          />
        </div>
        <div className="flex flex-col">
          <label className={lblCls}>資料來源</label>
          <select className={inputCls} value={dataSource} onChange={(e) => setDataSource(e.target.value)}>
            <option value="">預設({defaultProvider})</option>
            {providers.map((p) => (
              <option key={p.name} value={p.name} disabled={!usable(p)}>
                {p.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col">
          <label className={lblCls}>起日(可空)</label>
          <input type="date" className={inputCls} value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div className="flex flex-col">
          <label className={lblCls}>迄日(可空)</label>
          <input type="date" className={inputCls} value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <div className="flex flex-col">
          <label className={lblCls}>每邊成本 %</label>
          <input
            type="number"
            min={0}
            max={5}
            step={0.05}
            className={`${inputCls} w-24`}
            value={costPct}
            onChange={(e) => setCostPct(Number(e.target.value))}
          />
        </div>
        <button
          onClick={submit}
          disabled={!canRun}
          className="rounded bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? '回測中…' : '開始回測'}
        </button>
      </div>

      <div>
        <div className={lblCls}>策略(可多選,會在同一段區間比較)</div>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {strategies.map((s) => {
            const chipOnly = s.required_columns.some((c) => CHIP_COLUMNS.has(c))
            return (
              <label key={s.name} title={s.description} className="flex cursor-pointer items-center gap-1.5 text-sm">
                <input type="checkbox" checked={picked.includes(s.name)} onChange={() => toggle(s.name)} />
                <span>{s.label}</span>
                {chipOnly && market !== 'tw' && <span className="text-xs text-slate-500">(非台股會略過)</span>}
              </label>
            )
          })}
        </div>
      </div>

      {market === 'tw' && (dataSource || defaultProvider) !== 'finmind' && (
        <p className="text-xs text-amber-400/80">
          台股建議選 FinMind:Yahoo 的台股資料有已知錯誤(例如 0050 在 2014 年前未還原分割)。
        </p>
      )}
    </div>
  )
}
