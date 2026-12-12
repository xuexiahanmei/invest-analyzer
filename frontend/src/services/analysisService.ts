import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import { pollUntilDone, type PollOptions } from '@/utils/poll'
import type { AnalysisListItem, AnalysisResult, AnalyzeRequest } from '@/types/analysis'

export const analysisService = {
  // POST now returns immediately (202, status: "running"); the actual AI run is
  // observed via pollUntilDone below, so a short timeout is enough here.
  analyze: (body: AnalyzeRequest) =>
    post<AnalysisResult>(API_PATHS.ANALYZE, body, { timeout: 15000 }),

  list: (limit = 30) => get<AnalysisListItem[]>(API_PATHS.ANALYSES, { limit }),

  get: (id: number) => get<AnalysisResult>(API_PATHS.ANALYSIS_BY_ID(id)),

  // Poll GET /api/analyses/{id} until status is no longer "running".
  pollUntilDone: (id: number, opts: PollOptions = {}) =>
    pollUntilDone(() => get<AnalysisResult>(API_PATHS.ANALYSIS_BY_ID(id)), opts),
}
