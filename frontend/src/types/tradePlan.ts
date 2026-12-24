import type { AnalysisStatus } from './analysis'

/** Chart / plan bar sizes, as accepted by the backend. */
export type Timeframe = '15m' | '1h' | '4h' | '1d' | '1wk' | '1mo'

/** "YYYY-MM-DD" for daily+ bars, Unix seconds (exchange wall-clock) for intraday bars. */
export interface ChartBar {
  time: string | number
  open: number
  high: number
  low: number
  close: number
  volume: number | null
}

export interface ChartData {
  symbol: string
  market: string
  interval: Timeframe
  source: string
  bars: ChartBar[]
  last_close: number
  /** Latest close vs the previous bar's close, in percent. */
  change_pct: number | null
}

export type PlanDirection = 'bullish' | 'bearish' | 'neutral'
export type EntryType = 'market' | 'limit' | 'none'
export type Confidence = 'low' | 'medium' | 'high'

export interface KeyLevel {
  price: number
  label: string
  kind: 'support' | 'resistance'
}

/** The AI's answer (validated server-side against a JSON schema). */
export interface TradePlan {
  direction: PlanDirection
  entry_type: EntryType
  confidence: Confidence
  entry: number | null
  stop_loss: number | null
  take_profit_1: number | null
  take_profit_2: number | null
  key_levels: KeyLevel[]
  reasons: string[]
  invalidation: string
  summary: string
}

/** Computed by the backend from the plan's prices, never by the model. */
export interface TradePlanMetrics {
  risk_pct: number | null
  /** To the furthest valid target. */
  reward_risk: number | null
  reward_risk_tp1: number | null
  warnings: string[]
}

export type OutcomeStatus = 'pending' | 'open' | 'closed' | 'expired' | 'neutral' | 'invalid'
export type ExitReason = 'stop' | 'target' | 'breakeven'

/** What happened after a plan, replayed by the backend from the bars that followed. */
export interface PlanOutcome {
  status: OutcomeStatus
  filled_at: string | null
  fill_price: number | null
  /** The nearer target was reached: half the position exited, the stop moved to the entry. */
  tp1_hit: boolean
  exit_at: string | null
  exit_price: number | null
  exit_reason: ExitReason | null
  /** In units of the plan's risk; realized once closed, marked to the last close while open. */
  r_multiple: number | null
  last_bar: string | null
  evaluated_at: string | null
}

export interface TradePlanResult {
  id: number
  created_at: string
  symbol: string
  market: string
  interval: Timeframe
  strategy: string
  model: string
  data_source: string
  status: AnalysisStatus
  error: string | null
  cost_usd: number | null
  last_close: number | null
  as_of: string | null
  plan: TradePlan | null
  metrics: TradePlanMetrics | null
  /** null until the scorecard is refreshed. */
  outcome: PlanOutcome | null
}

export interface TradePlanListItem {
  id: number
  created_at: string
  symbol: string
  market: string
  interval: Timeframe
  strategy: string
  model: string
  status: AnalysisStatus
  direction: PlanDirection | null
  outcome: OutcomeStatus | null
  r_multiple: number | null
}

export interface ScorecardStats {
  plans: number
  /** No outcome yet: not refreshed since, or its bars could not be fetched. */
  unevaluated: number
  neutral: number
  invalid: number
  /** Limit orders still pending or expired. */
  not_filled: number
  open: number
  closed: number
  win_rate_pct: number | null
  /** Expectancy per closed trade, in R. */
  avg_r: number | null
  total_r: number | null
}

export interface ScorecardGroup extends ScorecardStats {
  strategy: string
  model: string
}

/** A plan the refresh had to skip because its bars could not be fetched. */
export interface PlanFetchFailure {
  plan_id: number
  symbol: string
  reason: string
}

export interface PlanScorecard {
  overall: ScorecardStats
  groups: ScorecardGroup[]
  /** Last refresh, even if no outcome changed. */
  refreshed_at: string | null
  /** Only filled in the response to a refresh. */
  fetch_failures: PlanFetchFailure[]
}

export interface TradePlanRequest {
  symbol: string
  interval: Timeframe
  strategy: string
  model?: string
  data_source?: string
}
