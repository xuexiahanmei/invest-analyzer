// Mirrors backend schemas (BacktestRequest / BacktestResponse).
// Dates are "YYYY-MM-DD"; percentages are in percent units (5 = 5%);
// equity values are multiples of starting capital (1 = break-even).

export interface BacktestStrategyInfo {
  name: string
  label: string
  description: string
  required_columns: string[]
}

export interface BacktestRequest {
  symbol: string
  strategies: string[]
  start?: string
  end?: string
  cost?: number
  data_source?: string
}

export interface BacktestBar {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number | null
}

export interface SeriesPoint {
  time: string
  value: number
}

export interface EquityStats {
  total_return_pct: number
  cagr_pct: number | null
  max_drawdown_pct: number
  volatility_pct: number | null
  sharpe: number | null
  exposure_pct: number
}

export interface TradeStats {
  count: number
  open_count: number
  win_rate_pct: number | null
  avg_win_pct: number | null
  avg_loss_pct: number | null
  payoff_ratio: number | null
  expectancy_pct: number | null
  expectancy_ci_low: number | null
  expectancy_ci_high: number | null
  profit_factor: number | null
  avg_days_held: number | null
}

export interface BacktestTrade {
  entry_date: string
  entry_price: number
  exit_date: string
  exit_price: number
  return_pct: number
  days_held: number
  is_open: boolean
}

export interface YearlyReturn {
  year: number
  strategy: number
  benchmark: number
}

export interface StrategyRun {
  strategy: BacktestStrategyInfo
  stats: EquityStats
  trade_stats: TradeStats
  trades: BacktestTrade[]
  equity: SeriesPoint[]
  yearly: YearlyReturn[]
  interpretation: string[]
}

export interface BacktestResult {
  symbol: string
  source: string
  start: string
  end: string
  cost: number
  notes: string[]
  warnings: string[]
  bars: BacktestBar[]
  benchmark_stats: EquityStats
  benchmark_equity: SeriesPoint[]
  runs: StrategyRun[]
}
