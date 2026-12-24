/** Paper-trading portfolio types, mirroring GET /api/portfolio. */

/** stopped = the stop was hit; closed = take-profit or closed by hand. */
export type PositionStatus = 'open' | 'stopped' | 'closed'
export type PositionDirection = 'long' | 'short'
export type PositionExitReason = 'invalid' | 'target' | 'manual'

/** Per-source aggregate row inside the summary block. */
export interface SourceSummary {
  source: string
  count: number
  avg_return_pct: number | null
  win_rate_pct: number | null
}

export interface PortfolioSummary {
  count: number
  open: number
  stopped: number
  closed: number
  /** Equal-weight average return; null until the first quote refresh. */
  avg_return_pct: number | null
  win_rate_pct: number | null
  /** Average SPY return over the same holding windows. */
  avg_spy_return_pct: number | null
  /** avg_return_pct - avg_spy_return_pct, in percentage points. */
  vs_spy_pp: number | null
  by_source: SourceSummary[]
}

export interface Position {
  id: number
  source: string
  symbol: string
  market: string
  direction: PositionDirection
  entry_date: string
  entry_price: number | null
  /** Suggested confirmation price level from the analysis. */
  confirm: number | null
  /** Invalidation (stop) price level from the analysis. */
  invalid: number | null
  /** Take-profit price level. */
  target: number | null
  status: PositionStatus
  exit_date: string | null
  exit_price: number | null
  exit_reason: PositionExitReason | null
  last_price: number | null
  last_date: string | null
  /** True once the price has touched the confirmation level. */
  confirm_touched: boolean
  return_pct: number | null
  note: string | null
}

/** Shape shared by GET /api/portfolio and POST /api/portfolio/refresh. */
export interface PortfolioSnapshot {
  summary: PortfolioSummary
  positions: Position[]
  /** ISO timestamp of the last quote refresh; null if never refreshed. */
  refreshed_at: string | null
  /** Held symbols without prices; only filled in the response to a refresh. */
  missing_symbols: string[]
}

/** A position added by hand; stop, entry and target must be in the right order. */
export interface NewPosition {
  source: string
  symbol: string
  direction: PositionDirection
  entry_date: string
  /** Omitted = that day's close. */
  entry_price?: number
  invalid?: number
  target?: number
  note?: string
}
