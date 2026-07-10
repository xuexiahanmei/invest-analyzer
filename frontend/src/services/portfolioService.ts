import { API_PATHS } from '@/constants/apiPaths'
import { get, post, request } from '@/utils/request'
import type { PortfolioSnapshot } from '@/types/portfolio'

export const portfolioService = {
  getSnapshot: () => get<PortfolioSnapshot>(API_PATHS.PORTFOLIO),

  // Refresh re-fetches quotes for every position upstream, which can take a
  // while, so allow a much longer timeout than the 30s default.
  refresh: () =>
    post<PortfolioSnapshot>(API_PATHS.PORTFOLIO_REFRESH, undefined, { timeout: 60000 }),

  remove: (id: number) => request<null>(API_PATHS.PORTFOLIO_BY_ID(id), { method: 'DELETE' }),
}
