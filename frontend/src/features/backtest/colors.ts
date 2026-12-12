// Shared colors so the chart legend, equity lines and stats table agree.

const STRATEGY_PALETTE = ['#60a5fa', '#c084fc', '#f472b6', '#34d399', '#fb923c', '#a3e635']

export const BENCHMARK_COLOR = '#94a3b8'
export const BUY_MARKER_COLOR = '#fbbf24'
export const SELL_MARKER_COLOR = '#38bdf8'

/** Color for the i-th strategy run (cycles if there are more runs than colors). */
export function strategyColor(index: number): string {
  return STRATEGY_PALETTE[index % STRATEGY_PALETTE.length]
}
