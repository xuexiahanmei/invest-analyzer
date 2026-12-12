import { useEffect, useState } from 'react'
import { backtestService, metaService } from '@/services'
import { BacktestChart, BacktestForm, RunDetails, StatsTable } from '@/features/backtest'
import { Loading } from '@/components'
import { BUY_MARKER_COLOR, SELL_MARKER_COLOR } from '@/features/backtest/colors'
import type { RootInfo } from '@/types/analysis'
import type { BacktestRequest, BacktestResult, BacktestStrategyInfo } from '@/types/backtest'

export default function Backtest() {
  const [strategies, setStrategies] = useState<BacktestStrategyInfo[]>([])
  const [info, setInfo] = useState<RootInfo | null>(null)
  const [result, setResult] = useState<BacktestResult | null>(null)
  const [selected, setSelected] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  // Strategy list + data sources for the form; every setState runs after the await.
  useEffect(() => {
    void (async () => {
      try {
        const [list, root] = await Promise.all([backtestService.getStrategies(), metaService.getRoot()])
        setStrategies(list)
        setInfo(root)
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      }
    })()
  }, [])

  const run = async (req: BacktestRequest) => {
    setRunning(true)
    setError('')
    try {
      const data = await backtestService.run(req)
      setResult(data)
      setSelected(data.runs[0]?.strategy.name ?? '')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRunning(false)
    }
  }

  const selectedRun = result?.runs.find((r) => r.strategy.name === selected)

  return (
    <>
      <div className="px-6 pt-6">
        <h1 className="text-lg font-bold text-slate-100">歷史回測</h1>
        <p className="mt-0.5 text-xs text-slate-500">
          用歷史日線跑規則策略:收盤出訊號、隔天開盤成交、扣交易成本,並和同期買進持有比較。回測是歷史,不保證未來。
        </p>
      </div>

      <BacktestForm
        strategies={strategies}
        providers={info?.data_providers ?? []}
        defaultProvider={info?.default_data_provider ?? 'yfinance'}
        loading={running}
        onRun={(req) => void run(req)}
      />

      {error && (
        <div className="mx-6 mt-4 rounded border border-red-800 bg-red-950/50 px-4 py-2 text-sm text-red-300">
          ⚠️ {error}
        </div>
      )}

      <main className="space-y-6 px-6 py-6">
        {running ? (
          <Loading label="下載歷史資料並回測中…(台股用 FinMind 時約需 5–20 秒)" />
        ) : !result ? (
          <div className="grid h-[300px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40 text-sm text-slate-500">
            選好代號與策略後按「開始回測」。
          </div>
        ) : (
          <>
            <div className="space-y-1 text-xs text-slate-400">
              <div>
                <span className="text-base font-semibold text-slate-100">{result.symbol}</span>
                <span className="ml-3">
                  {result.start} ~ {result.end}|資料:{result.source}|成本:每邊 {(result.cost * 100).toFixed(2)}%
                </span>
              </div>
              {result.notes.map((note) => (
                <div key={note}>註記:{note}</div>
              ))}
              {result.warnings.map((w) => (
                <div key={w} className="text-amber-400">
                  ⚠ 資料警告:{w}
                </div>
              ))}
            </div>

            <section className="rounded-lg border border-slate-800 bg-slate-900/40 p-3">
              <div className="mb-2 flex flex-wrap items-center gap-4 text-xs text-slate-400">
                <span>
                  上:K 線與「{selectedRun?.strategy.label ?? '—'}」的買賣點(
                  <span style={{ color: BUY_MARKER_COLOR }}>▲ 買</span>、
                  <span style={{ color: SELL_MARKER_COLOR }}>▼ 賣,數字為該筆報酬</span>)
                </span>
                <span>下:權益曲線(兩者皆為對數刻度;點表格切換策略)</span>
                <span className="text-slate-500">拖曳平移、拖曳底部時間軸縮放、雙擊時間軸還原</span>
              </div>
              <BacktestChart result={result} selected={selected} />
            </section>

            <StatsTable result={result} selected={selected} onSelect={setSelected} />
            {selectedRun && <RunDetails run={selectedRun} />}
          </>
        )}
      </main>
    </>
  )
}
