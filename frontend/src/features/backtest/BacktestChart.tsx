import { useEffect, useRef } from 'react'
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
} from 'lightweight-charts'
import type { BacktestResult, BacktestTrade } from '@/types/backtest'
import { BENCHMARK_COLOR, BUY_MARKER_COLOR, SELL_MARKER_COLOR, strategyColor } from './colors'

const CHART_HEIGHT = 600
const EQUITY_PANE_HEIGHT = 200
// Above this many trades, return labels on sell markers overlap into noise at
// the default zoom; the trade table below always has the exact numbers.
const MAX_LABELLED_TRADES = 40

// Equity is a multiple of starting capital; show it as a % return on the axis.
const equityFormat = {
  type: 'custom' as const,
  formatter: (value: number) => `${value >= 1 ? '+' : ''}${((value - 1) * 100).toFixed(0)}%`,
  minMove: 0.0001,
}

function tradeMarkers(trades: BacktestTrade[]): SeriesMarker<Time>[] {
  const labelled = trades.length <= MAX_LABELLED_TRADES
  const markers: SeriesMarker<Time>[] = []
  for (const t of trades) {
    // Buy arrows stay unlabelled: the color and direction already say "buy".
    markers.push({ time: t.entry_date, position: 'belowBar', shape: 'arrowUp', color: BUY_MARKER_COLOR })
    if (!t.is_open) {
      markers.push({
        time: t.exit_date,
        position: 'aboveBar',
        shape: 'arrowDown',
        color: SELL_MARKER_COLOR,
        text: labelled ? `${t.return_pct >= 0 ? '+' : ''}${t.return_pct.toFixed(1)}%` : undefined,
      })
    }
  }
  // The markers plugin expects ascending time order.
  return markers.sort((a, b) => String(a.time).localeCompare(String(b.time)))
}

/**
 * Candles + buy/sell markers (top pane) and equity curves (bottom pane).
 * Both panes share one time axis, so zooming or scrolling keeps them aligned.
 */
export function BacktestChart({ result, selected }: { result: BacktestResult; selected: string }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null)
  const equityLinesRef = useRef<Map<string, ISeriesApi<'Line'>>>(new Map())

  // Build the chart once per result; selection changes are applied below
  // without rebuilding, so zoom / scroll position survives them.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const chart: IChartApi = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#94a3b8',
        panes: { separatorColor: '#334155' },
      },
      grid: { vertLines: { color: '#1e293b' }, horzLines: { color: '#1e293b' } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: '#334155' },
      // The default minimum bar spacing (0.5px) can't fit decades of daily
      // bars, so fitContent would silently cut off the oldest years.
      timeScale: { borderColor: '#334155', minBarSpacing: 0.05 },
      // The chart sits inside a scrolling page: leave the mouse wheel to the
      // page. Drag to pan, drag the time axis to zoom.
      handleScroll: { mouseWheel: false },
      handleScale: { mouseWheel: false },
    })

    // Taiwan convention used across the app: red = up, green = down.
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: '#f87171',
      downColor: '#4ade80',
      wickUpColor: '#f87171',
      wickDownColor: '#4ade80',
      borderVisible: false,
    })
    candles.setData(result.bars)
    markersRef.current = createSeriesMarkers(candles, [])

    const benchmark = chart.addSeries(
      LineSeries,
      {
        color: BENCHMARK_COLOR,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        priceFormat: equityFormat,
        title: '買進持有',
      },
      1,
    )
    benchmark.setData(result.benchmark_equity)

    const lines = new Map<string, ISeriesApi<'Line'>>()
    result.runs.forEach((run, i) => {
      const line = chart.addSeries(
        LineSeries,
        { color: strategyColor(i), lineWidth: 1, priceFormat: equityFormat },
        1,
      )
      line.setData(run.equity)
      lines.set(run.strategy.name, line)
    })
    equityLinesRef.current = lines

    // Long histories compound a lot; log scales keep the early years readable
    // in both panes (a 10x rise looks the same in 2005 as in 2025).
    const [pricePane, equityPane] = chart.panes()
    equityPane.setHeight(EQUITY_PANE_HEIGHT)
    for (const pane of [pricePane, equityPane]) {
      pane.priceScale('right').applyOptions({ mode: PriceScaleMode.Logarithmic })
    }
    chart.timeScale().fitContent()

    return () => {
      chart.remove()
      markersRef.current = null
      equityLinesRef.current = new Map()
    }
  }, [result])

  // Show the selected strategy's trades and emphasize its equity line.
  useEffect(() => {
    const run = result.runs.find((r) => r.strategy.name === selected)
    markersRef.current?.setMarkers(run ? tradeMarkers(run.trades) : [])
    equityLinesRef.current.forEach((line, name) => {
      line.applyOptions({ lineWidth: name === selected ? 3 : 1 })
    })
  }, [result, selected])

  return <div ref={containerRef} style={{ height: CHART_HEIGHT }} className="w-full" />
}
