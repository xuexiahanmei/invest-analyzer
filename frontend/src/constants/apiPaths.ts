export const API_PATHS = {
  ROOT: '/api/',
  STRATEGIES: '/api/strategies',
  WATCHLIST: '/api/watchlist',

  ANALYZE: '/api/analyze',
  ANALYSES: '/api/analyses',
  ANALYSIS_BY_ID: (id: number) => `/api/analyses/${id}`,

  JOBS: '/api/jobs',
  JOBS_RELOAD: '/api/jobs/reload',
} as const
