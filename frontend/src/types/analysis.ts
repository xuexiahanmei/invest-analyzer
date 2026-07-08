/** One selectable market-data backend, as advertised by the API root. */
export interface DataProviderInfo {
  name: string
  label: string
  ready: boolean
  markets: string[]
}

export interface RootInfo {
  app: string
  version: string
  default_model: string
  allowed_models: string[]
  strategies: string[]
  markets: string[]
  data_providers: DataProviderInfo[]
  default_data_provider: string
}

export interface AnalyzeRequest {
  market: string
  strategy: string
  model?: string
  symbols?: string[]
  lookback_days?: number
  interval?: string
  data_source?: string
}

export type AnalysisStatus = 'running' | 'succeeded' | 'failed'

export interface AnalysisResult {
  id: number
  market: string
  strategy: string
  symbols: string[]
  model: string
  cost_usd: number | null
  trigger: string
  result: string
  status: AnalysisStatus
  error: string | null
  data_source: string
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
  status: AnalysisStatus
  data_source: string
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
  status?: AnalysisStatus
  data_source?: string
}
