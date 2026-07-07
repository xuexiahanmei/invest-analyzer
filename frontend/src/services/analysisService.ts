import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import type { AnalysisListItem, AnalysisResult, AnalyzeRequest } from '@/types/analysis'

export const analysisService = {
  // Analysis can take 30-90s, so use a generous timeout.
  analyze: (body: AnalyzeRequest) =>
    post<AnalysisResult>(API_PATHS.ANALYZE, body, { timeout: 200000 }),

  list: (limit = 30) => get<AnalysisListItem[]>(API_PATHS.ANALYSES, { limit }),

  get: (id: number) => get<AnalysisResult>(API_PATHS.ANALYSIS_BY_ID(id)),
}
