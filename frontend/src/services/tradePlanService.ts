import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import { pollUntilDone, type PollOptions } from '@/utils/poll'
import type {
  ChartData,
  PlanScorecard,
  Timeframe,
  TradePlanListItem,
  TradePlanRequest,
  TradePlanResult,
} from '@/types/tradePlan'

export const tradePlanService = {
  getBars: (symbol: string, interval: Timeframe, dataSource?: string) =>
    get<ChartData>(API_PATHS.MARKET_BARS, {
      symbol,
      interval,
      ...(dataSource ? { data_source: dataSource } : {}),
    }),

  // 202 with status "running"; the plan itself arrives via pollUntilDone.
  start: (body: TradePlanRequest) =>
    post<TradePlanResult>(API_PATHS.TRADE_PLANS, body, { timeout: 15000 }),

  list: (limit = 30) => get<TradePlanListItem[]>(API_PATHS.TRADE_PLANS, { limit }),

  get: (id: number) => get<TradePlanResult>(API_PATHS.TRADE_PLAN_BY_ID(id)),

  pollUntilDone: (id: number, opts: PollOptions = {}) =>
    pollUntilDone(() => get<TradePlanResult>(API_PATHS.TRADE_PLAN_BY_ID(id)), opts),

  getScorecard: () => get<PlanScorecard>(API_PATHS.TRADE_PLAN_SCORECARD),

  // Fetches the bars after every unsettled plan, one series at a time: allow a while.
  refreshScorecard: () =>
    post<PlanScorecard>(API_PATHS.TRADE_PLAN_SCORECARD_REFRESH, undefined, { timeout: 120000 }),
}
