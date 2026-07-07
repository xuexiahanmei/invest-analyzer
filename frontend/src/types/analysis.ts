export interface RootInfo {
  app: string
  version: string
  default_model: string
  allowed_models: string[]
  strategies: string[]
  markets: string[]
}

export interface AnalyzeRequest {
  market: string
  strategy: string
  model?: string
  symbols?: string[]
  lookback_days?: number
  interval?: string
}

export interface AnalysisResult {
  id: number
  market: string
  strategy: string
  symbols: string[]
  model: string
  cost_usd: number | null
  trigger: string
  result: string
}

export interface AnalysisListItem {
  id: number
  created_at: string
  market: string
  symbols: string
  strategy: string
  model: string
  cost_usd: number | null
  trigger: string
}

export interface JobInfo {
  id: string
  next_run: string | null
  trigger: string
}

export interface StrategyList {
  strategies: string[]
}

/** UI-only: metadata shown above a rendered report. */
export interface ResultMeta {
  id?: number
  market: string
  strategy: string
  model: string
  symbols: string[]
  cost_usd: number | null
  created_at?: string
}
