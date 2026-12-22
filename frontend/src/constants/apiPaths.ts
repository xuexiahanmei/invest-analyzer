export const API_PATHS = {
  ROOT: '/api/',
  STRATEGIES: '/api/strategies',
  WATCHLIST: '/api/watchlist',

  ANALYZE: '/api/analyze',
  ANALYSES: '/api/analyses',
  ANALYSIS_BY_ID: (id: number) => `/api/analyses/${id}`,

  JOBS: '/api/jobs',
  JOBS_RELOAD: '/api/jobs/reload',

  PORTFOLIO: '/api/portfolio',
  PORTFOLIO_REFRESH: '/api/portfolio/refresh',
  PORTFOLIO_BY_ID: (id: number) => `/api/portfolio/${id}`,

  BACKTEST: '/api/backtest',
  BACKTEST_STRATEGIES: '/api/backtest/strategies',

  MARKET_BARS: '/api/market/bars',
  TRADE_PLANS: '/api/trade-plans',
  TRADE_PLAN_BY_ID: (id: number) => `/api/trade-plans/${id}`,
  TRADE_PLAN_SCORECARD: '/api/trade-plans/scorecard',
  TRADE_PLAN_SCORECARD_REFRESH: '/api/trade-plans/scorecard/refresh',
} as const
