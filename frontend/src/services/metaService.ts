import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import type { JobInfo, RootInfo, StrategyList } from '@/types/analysis'

export const metaService = {
  getRoot: () => get<RootInfo>(API_PATHS.ROOT),
  getStrategies: () => get<StrategyList>(API_PATHS.STRATEGIES),
  getWatchlist: () => get<Record<string, string[]>>(API_PATHS.WATCHLIST),
  getJobs: () => get<JobInfo[]>(API_PATHS.JOBS),
  reloadJobs: () => post<string[]>(API_PATHS.JOBS_RELOAD),
}
