import { API_PATHS } from '@/constants/apiPaths'
import { get, post, request } from '@/utils/request'
import type { NewPosition, PortfolioSnapshot, Position } from '@/types/portfolio'

export const portfolioService = {
  getSnapshot: () => get<PortfolioSnapshot>(API_PATHS.PORTFOLIO),

  // Refresh re-fetches quotes for every position upstream, which can take a
  // while, so allow a much longer timeout than the 30s default.
  refresh: () =>
    post<PortfolioSnapshot>(API_PATHS.PORTFOLIO_REFRESH, undefined, { timeout: 60000 }),

  add: (position: NewPosition) => post<Position>(API_PATHS.PORTFOLIO, position),

  close: (id: number, exitPrice: number, exitDate: string) =>
    post<Position>(API_PATHS.PORTFOLIO_CLOSE(id), { exit_price: exitPrice, exit_date: exitDate }),

  remove: (id: number) => request<null>(API_PATHS.PORTFOLIO_BY_ID(id), { method: 'DELETE' }),
}
