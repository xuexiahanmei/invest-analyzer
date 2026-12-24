import { API_PATHS } from '@/constants/apiPaths'
import { get } from '@/utils/request'
import type { RootInfo, StrategyList } from '@/types/analysis'

export const metaService = {
  getRoot: () => get<RootInfo>(API_PATHS.ROOT),
  getStrategies: () => get<StrategyList>(API_PATHS.STRATEGIES),
  getWatchlist: () => get<Record<string, string[]>>(API_PATHS.WATCHLIST),
}
