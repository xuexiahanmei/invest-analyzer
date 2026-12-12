import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import type { BacktestRequest, BacktestResult, BacktestStrategyInfo } from '@/types/backtest'

export const backtestService = {
  getStrategies: () => get<BacktestStrategyInfo[]>(API_PATHS.BACKTEST_STRATEGIES),

  // A run downloads the full price history (several FinMind requests for
  // Taiwan stocks) before simulating, so allow well over the 30s default.
  run: (body: BacktestRequest) =>
    post<BacktestResult>(API_PATHS.BACKTEST, body, { timeout: 120000 }),
}
