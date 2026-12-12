import { useEffect, useRef } from 'react'
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  LineStyle,
  createChart,
  type AutoscaleInfo,
  type IChartApi,
  type ISeriesApi,
  type LineWidth,
  type Time,
} from 'lightweight-charts'
import type { ChartBar, TradePlan } from '@/types/tradePlan'
import { ENTRY_COLOR, GAIN_COLOR, KEY_LEVEL_COLOR, LOSS_COLOR } from './colors'

const CHART_HEIGHT = 460
// Bars in view after a symbol / timeframe change; older bars are a drag away.
const INITIAL_VISIBLE_BARS = 150

interface PriceLevel {
  price: number
  title: string
  color: string
  style: LineStyle
  width: LineWidth
}

/** Plan prices as horizontal lines: key levels dashed, trade levels solid. */
function planLevels(plan: TradePlan | null): PriceLevel[] {
  if (!plan) return []
  const trade: [number | null, string, string][] = [
    [plan.entry, '進場', ENTRY_COLOR],
    [plan.stop_loss, '停損', LOSS_COLOR],
    [plan.take_profit_1, '停利1', GAIN_COLOR],
    [plan.take_profit_2, '停利2', GAIN_COLOR],
  ]
  // A key level that sits exactly on a trade price would only repeat its axis
  // label; the trade line already marks it (the key-level list still names it).
  const tradePrices = new Set(trade.map(([price]) => price))
  const levels: PriceLevel[] = plan.key_levels
    .filter((k) => !tradePrices.has(k.price))
    .map((k) => ({
      price: k.price,
      title: k.label,
      color: KEY_LEVEL_COLOR,
      style: LineStyle.Dashed,
      width: 1,
    }))
  for (const [price, title, color] of trade) {
    if (price != null) levels.push({ price, title, color, style: LineStyle.Solid, width: 2 })
  }
  return levels
}

/** Candles for one symbol, with the plan's levels drawn as price lines. */
export function PlanChart({ bars, plan }: { bars: ChartBar[]; plan: TradePlan | null }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const candlesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)

  // One chart for the component's lifetime; data and lines are swapped below.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#94a3b8',
      },
      grid: { vertLines: { color: '#1e293b' }, horzLines: { color: '#1e293b' } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: '#334155' },
      timeScale: { borderColor: '#334155', rightOffset: 3 },
      // The chart sits inside a scrolling page: leave the mouse wheel to the page.
      handleScroll: { mouseWheel: false },
      handleScale: { mouseWheel: false },
    })
    // Taiwan convention used across the app: red = up, green = down.
    candlesRef.current = chart.addSeries(CandlestickSeries, {
      upColor: '#f87171',
      downColor: '#4ade80',
      wickUpColor: '#f87171',
      wickDownColor: '#4ade80',
      borderVisible: false,
    })
    chartRef.current = chart

    return () => {
      chart.remove()
      chartRef.current = null
      candlesRef.current = null
    }
  }, [])

  // New bars (symbol / timeframe change): replace the data, show the latest bars.
  useEffect(() => {
    const chart = chartRef.current
    const candles = candlesRef.current
    if (!chart || !candles) return

    const lastClose = bars.at(-1)?.close ?? 1
    const precision = Math.abs(lastClose) < 1 ? 4 : 2
    candles.applyOptions({ priceFormat: { type: 'price', precision, minMove: 10 ** -precision } })
    // Intraday bars carry Unix seconds; only then is the time of day worth showing.
    chart.applyOptions({ timeScale: { timeVisible: typeof bars[0]?.time === 'number' } })

    candles.setData(
      bars.map((b) => ({ time: b.time as Time, open: b.open, high: b.high, low: b.low, close: b.close })),
    )
    if (bars.length > 0) {
      chart.timeScale().setVisibleLogicalRange({
        from: Math.max(0, bars.length - INITIAL_VISIBLE_BARS),
        to: bars.length + 3,
      })
    }
  }, [bars])

  // Plan levels as price lines; autoscale is widened so every level stays in view.
  useEffect(() => {
    const candles = candlesRef.current
    if (!candles) return

    const levels = planLevels(plan)
    const lines = levels.map((l) =>
      candles.createPriceLine({
        price: l.price,
        color: l.color,
        lineWidth: l.width,
        lineStyle: l.style,
        axisLabelVisible: true,
        title: l.title,
      }),
    )
    const prices = levels.map((l) => l.price)
    candles.applyOptions({
      autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
        const info = original()
        if (!info?.priceRange || prices.length === 0) return info
        return {
          ...info,
          priceRange: {
            minValue: Math.min(info.priceRange.minValue, ...prices),
            maxValue: Math.max(info.priceRange.maxValue, ...prices),
          },
        }
      },
    })

    return () => {
      // On unmount the chart (and this series) is already gone.
      if (candlesRef.current !== candles) return
      lines.forEach((line) => candles.removePriceLine(line))
    }
  }, [plan])

  return <div ref={containerRef} style={{ height: CHART_HEIGHT }} className="w-full" />
}
