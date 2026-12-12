import type { AnalysisStatus } from './analysis'

/** Chart / plan bar sizes, as accepted by the backend. */
export type Timeframe = '15m' | '1h' | '1d' | '1wk' | '1mo'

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
}

export interface TradePlanRequest {
  symbol: string
  interval: Timeframe
  strategy: string
  model?: string
  data_source?: string
}
