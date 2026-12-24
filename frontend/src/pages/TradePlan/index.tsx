import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Badge, ErrorBanner, Loading } from '@/components'
import { STRATEGY_LABEL, TIMEFRAME_LABEL } from '@/constants/labels'
import { draftFromPlan } from '@/features/portfolio/drafts'
import {
  DirectionCard,
  OutcomeCard,
  PlanChart,
  PlanForm,
  PlanHistory,
  PlanReasons,
  PositionSizer,
  RiskRewardGrid,
  TimeframeTabs,
} from '@/features/tradePlan'
import { ENTRY_COLOR, GAIN_COLOR, KEY_LEVEL_COLOR, LOSS_COLOR } from '@/features/tradePlan/colors'
import { metaService, tradePlanService } from '@/services'
import { errorText, fmtDateTime, fmtQuote, fmtSignedPct, returnColorClass } from '@/utils/format'
import { guessMarket } from '@/utils/market'
import type { RootInfo } from '@/types/analysis'
import type {
  ChartBar,
  ChartData,
  Timeframe,
  TradePlanListItem,
  TradePlanResult,
} from '@/types/tradePlan'

const DEFAULT_SYMBOL = 'BTC-USD'
const NO_BARS: ChartBar[] = []

/** The chart response together with the request it answers (symbol|timeframe|source|reload). */
interface ChartState {
  key: string
  data: ChartData | null
  error: string
}

export default function TradePlanPage() {
  // Other pages link here with ?symbol=; it only sets where the page starts.
  const [searchParams] = useSearchParams()
  const startSymbol = searchParams.get('symbol')?.toUpperCase() || DEFAULT_SYMBOL
  const [info, setInfo] = useState<RootInfo | null>(null)
  const [symbolOptions, setSymbolOptions] = useState<string[]>([])
  const [symbolInput, setSymbolInput] = useState(startSymbol)
  const [symbol, setSymbol] = useState(startSymbol) // the charted symbol
  const [timeframe, setTimeframe] = useState<Timeframe>('1d')
  const [dataSource, setDataSource] = useState('') // empty = backend default
  const [chartReload, setChartReload] = useState(0)
  const [chart, setChart] = useState<ChartState | null>(null)
  const [plan, setPlan] = useState<TradePlanResult | null>(null)
  const [running, setRunning] = useState(false)
  const [history, setHistory] = useState<TradePlanListItem[]>([])
  const [error, setError] = useState('')

  const refreshHistory = useCallback(async () => {
    try {
      setHistory(await tradePlanService.list(30))
    } catch {
      /* sidebar: fail silently */
    }
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const [root, watchlist] = await Promise.all([metaService.getRoot(), metaService.getWatchlist()])
        setInfo(root)
        setSymbolOptions([...new Set(Object.values(watchlist).flat())])
      } catch (e) {
        setError(errorText(e))
      }
      await refreshHistory()
    })()
  }, [refreshHistory])

  // Self-heal during render (same pattern as the analysis ControlPanel): a
  // symbol change can make the picked source unusable, and a source change can
  // drop the current timeframe. Each guard turns false on the next render.
  const market = guessMarket(symbol)
  const providers = info?.data_providers ?? []
  const pickedProvider = providers.find((p) => p.name === dataSource)
  if (pickedProvider && (!pickedProvider.ready || !pickedProvider.markets.includes(market))) {
    setDataSource('')
  }
  const activeProvider = providers.find((p) => p.name === (dataSource || info?.default_data_provider))
  const isSupported = (tf: Timeframe) => !activeProvider || activeProvider.intervals.includes(tf)
  if (!isSupported(timeframe) && isSupported('1d')) {
    setTimeframe('1d')
  }

  // Chart bars: refetched on symbol / timeframe / source change, and after a
  // plan finishes. The previous chart stays on screen while the next one loads.
  const chartKey = `${symbol}|${timeframe}|${dataSource}|${chartReload}`
  useEffect(() => {
    let cancelled = false
    void (async () => {
      try {
        const data = await tradePlanService.getBars(symbol, timeframe, dataSource || undefined)
        if (!cancelled) setChart({ key: chartKey, data, error: '' })
      } catch (e) {
        if (!cancelled) setChart({ key: chartKey, data: null, error: errorText(e) })
      }
    })()
    return () => {
      cancelled = true
    }
  }, [chartKey, symbol, timeframe, dataSource])
  const chartLoading = chart?.key !== chartKey

  // Tracks the in-flight poll so a newer run (or opening another plan) cancels it.
  const pollRef = useRef<AbortController | null>(null)
  useEffect(() => () => pollRef.current?.abort(), [])

  /** Show a plan; while it is still running, keep polling until it finishes. */
  const follow = async (initial: TradePlanResult) => {
    pollRef.current?.abort()
    const controller = new AbortController()
    pollRef.current = controller
    const isCurrent = () => pollRef.current === controller

    setPlan(initial)
    if (initial.status !== 'running') {
      setRunning(false)
      return
    }
    setRunning(true)
    try {
      const done = await tradePlanService.pollUntilDone(initial.id, { signal: controller.signal })
      if (!isCurrent()) return
      setPlan(done)
      setChartReload((n) => n + 1) // pick up the bars the plan was built on
    } catch (e) {
      if (isCurrent()) setError(errorText(e))
    } finally {
      if (isCurrent()) {
        setRunning(false)
        void refreshHistory()
      }
    }
  }

  const commitSymbol = () => {
    const next = symbolInput.trim().toUpperCase()
    if (next && next !== symbol) setSymbol(next)
  }

  const analyze = async (strategy: string, model: string) => {
    const target = symbolInput.trim().toUpperCase()
    if (!target) return
    setError('')
    setSymbol(target)
    try {
      const started = await tradePlanService.start({
        symbol: target,
        interval: timeframe,
        strategy,
        model: model || undefined,
        data_source: dataSource || undefined,
      })
      void refreshHistory() // the new "running" row shows up right away
      await follow(started)
    } catch (e) {
      setError(errorText(e))
    }
  }

  const openPlan = async (id: number) => {
    setError('')
    try {
      const found = await tradePlanService.get(id)
      setSymbol(found.symbol)
      setSymbolInput(found.symbol)
      setTimeframe(found.interval)
      await follow(found)
    } catch (e) {
      setError(errorText(e))
    }
  }

  const chartData = chart?.data ?? null
  // A plan is only drawn over the chart of its own symbol.
  const shownPlan = plan && plan.symbol === symbol ? plan : null

  return (
    <>
      <div className="px-6 pt-6">
        <h1 className="text-lg font-bold text-slate-100">AI 交易計畫</h1>
        <p className="mt-0.5 text-xs text-slate-500">
          選代號與週期,AI 依策略給出方向、進場、停損與兩段停利,並標出關鍵價位。風險 % 與報酬風險比由程式依價位計算,不是 AI 估的。
        </p>
      </div>

      <PlanForm
        info={info}
        symbol={symbolInput}
        symbolOptions={symbolOptions}
        market={market}
        dataSource={dataSource}
        running={running}
        onSymbolChange={setSymbolInput}
        onSymbolCommit={commitSymbol}
        onDataSourceChange={setDataSource}
        onAnalyze={(strategy, model) => void analyze(strategy, model)}
      />

      <ErrorBanner message={error} />

      <main className="grid grid-cols-1 gap-6 px-6 py-6 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-6">
          <section className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
            <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
              <div>
                <div className="text-sm text-slate-400">
                  {symbol}
                  {chartData && <span className="ml-2 text-xs text-slate-500">來源 {chartData.source}</span>}
                  {chartLoading && <span className="ml-2 text-xs text-slate-500">載入中…</span>}
                </div>
                {chartData && chartData.symbol === symbol && (
                  <div className="flex items-baseline gap-3">
                    <span className="text-3xl font-semibold tabular-nums text-slate-100">
                      {fmtQuote(chartData.last_close)}
                    </span>
                    <span className={`text-sm tabular-nums ${returnColorClass(chartData.change_pct)}`}>
                      {fmtSignedPct(chartData.change_pct, 2)}
                    </span>
                    <span className="text-xs text-slate-500">較前一根</span>
                  </div>
                )}
              </div>
              <TimeframeTabs value={timeframe} isSupported={isSupported} onChange={setTimeframe} />
            </div>

            {chart?.error && !chartLoading && <p className="mb-2 text-sm text-red-300">⚠️ {chart.error}</p>}
            <PlanChart bars={chartData?.bars ?? NO_BARS} plan={shownPlan?.plan ?? null} />

            <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-400">
              <span style={{ color: ENTRY_COLOR }}>━ 進場</span>
              <span style={{ color: LOSS_COLOR }}>━ 停損</span>
              <span style={{ color: GAIN_COLOR }}>━ 停利</span>
              <span style={{ color: KEY_LEVEL_COLOR }}>┅ 關鍵價位</span>
              <span className="text-slate-500">拖曳平移、拖曳底部時間軸縮放、雙擊時間軸還原</span>
            </div>
          </section>

          <PlanPanel plan={shownPlan} symbol={symbol} timeframe={timeframe} />
        </div>

        <aside>
          <PlanHistory items={history} activeId={plan?.id ?? null} onOpen={(id) => void openPlan(id)} />
        </aside>
      </main>
    </>
  )
}

/** The plan below the chart: running / failed / empty / the plan itself. */
function PlanPanel({
  plan,
  symbol,
  timeframe,
}: {
  plan: TradePlanResult | null
  symbol: string
  timeframe: Timeframe
}) {
  if (!plan) {
    return (
      <div className="grid h-[160px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40 text-sm text-slate-500">
        按「AI 擬定計畫」產生 {symbol} 的交易計畫,或從右側點開歷史計畫。
      </div>
    )
  }
  if (plan.status === 'running') {
    return <Loading label="AI 擬定交易計畫中,約需 30–90 秒…" />
  }
  if (plan.status === 'failed' || !plan.plan) {
    return (
      <div className="rounded border border-red-800 bg-red-950/50 px-4 py-3 text-sm text-red-300">
        ⚠️ 計畫 #{plan.id} 失敗:{plan.error ?? '未知錯誤'}
      </div>
    )
  }

  const { entry, stop_loss: stop } = plan.plan
  const position = draftFromPlan(plan)

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap gap-2 text-xs">
        <Badge>#{plan.id}</Badge>
        <Badge>{STRATEGY_LABEL[plan.strategy] ?? plan.strategy}</Badge>
        <Badge>{TIMEFRAME_LABEL[plan.interval] ?? plan.interval}K</Badge>
        <Badge>模型 {plan.model}</Badge>
        <Badge>來源 {plan.data_source}</Badge>
        {plan.as_of && (
          <Badge>
            數據截至 {plan.as_of}(收 {fmtQuote(plan.last_close)})
          </Badge>
        )}
        <Badge>{fmtDateTime(plan.created_at)}</Badge>
        {plan.cost_usd != null && <Badge>參考成本 ${plan.cost_usd.toFixed(4)}</Badge>}
      </div>
      {plan.interval !== timeframe && (
        <p className="text-xs text-amber-400/80">
          這份計畫依「{TIMEFRAME_LABEL[plan.interval]}」K 擬定,目前圖表是「{TIMEFRAME_LABEL[timeframe]}」K。
        </p>
      )}

      <DirectionCard plan={plan.plan} />

      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">風險與報酬</h2>
          {position && (
            <Link to="/portfolio" state={position} className="text-sm text-blue-400 hover:text-blue-300">
              加入模擬倉
            </Link>
          )}
        </div>
        <RiskRewardGrid plan={plan.plan} metrics={plan.metrics} />
      </div>

      {entry != null && stop != null && plan.metrics?.risk_pct != null && (
        <div>
          <h2 className="mb-3 text-base font-semibold text-slate-100">部位大小</h2>
          <PositionSizer key={plan.market} entry={entry} stop={stop} market={plan.market} />
        </div>
      )}

      <div>
        <h2 className="mb-3 text-base font-semibold text-slate-100">後續結果</h2>
        <OutcomeCard outcome={plan.outcome} />
      </div>

      <PlanReasons plan={plan.plan} metrics={plan.metrics} />

      <p className="text-xs text-slate-500">⚠️ 僅為個人研究輔助,不構成投資建議;最終決策與風險由使用者自行承擔。</p>
    </section>
  )
}
