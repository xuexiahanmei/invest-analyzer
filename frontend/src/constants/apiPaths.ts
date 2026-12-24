export const API_PATHS = {
  ROOT: '/api/',
  STRATEGIES: '/api/strategies',
  WATCHLIST: '/api/watchlist',

  ANALYZE: '/api/analyze',
  ANALYSES: '/api/analyses',
  ANALYSIS_BY_ID: (id: number) => `/api/analyses/${id}`,

  JOBS: '/api/jobs',
  JOB_BY_ID: (id: number) => `/api/jobs/${id}`,
  JOB_RUN: (id: number) => `/api/jobs/${id}/run`,
  JOB_RUNS: '/api/jobs/runs',

  PORTFOLIO: '/api/portfolio',
  PORTFOLIO_REFRESH: '/api/portfolio/refresh',
  PORTFOLIO_BY_ID: (id: number) => `/api/portfolio/${id}`,
  PORTFOLIO_CLOSE: (id: number) => `/api/portfolio/${id}/close`,

  VCP_SCAN: '/api/scans/vcp',

  BACKTEST: '/api/backtest',
  BACKTEST_STRATEGIES: '/api/backtest/strategies',

  MARKET_BARS: '/api/market/bars',
  TRADE_PLANS: '/api/trade-plans',
  TRADE_PLAN_BY_ID: (id: number) => `/api/trade-plans/${id}`,
  TRADE_PLAN_SCORECARD: '/api/trade-plans/scorecard',
  TRADE_PLAN_SCORECARD_REFRESH: '/api/trade-plans/scorecard/refresh',
} as const
