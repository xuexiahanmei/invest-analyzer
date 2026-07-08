import { API_PATHS } from '@/constants/apiPaths'
import { get, post } from '@/utils/request'
import type { AnalysisListItem, AnalysisResult, AnalyzeRequest } from '@/types/analysis'

// Poll cadence and overall budget for pollUntilDone. Backend ANALYSIS_TIMEOUT is
// 180s; 240s leaves buffer for queueing/network latency before we give up.
const POLL_INTERVAL_MS = 2500
const POLL_TIMEOUT_MS = 240000

export interface PollOptions {
  /** Stop polling early, e.g. when the user starts a new analysis. */
  signal?: AbortSignal
  intervalMs?: number
  timeoutMs?: number
}

// Resolves after `ms`, or rejects immediately once `signal` is/becomes aborted.
function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new Error('輪詢已取消'))
      return
    }
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new Error('輪詢已取消'))
      },
      { once: true },
    )
  })
}

export const analysisService = {
  // POST now returns immediately (202, status: "running"); the actual AI run is
  // observed via pollUntilDone below, so a short timeout is enough here.
  analyze: (body: AnalyzeRequest) =>
    post<AnalysisResult>(API_PATHS.ANALYZE, body, { timeout: 15000 }),

  list: (limit = 30) => get<AnalysisListItem[]>(API_PATHS.ANALYSES, { limit }),

  get: (id: number) => get<AnalysisResult>(API_PATHS.ANALYSIS_BY_ID(id)),

  // Poll GET /api/analyses/{id} every `intervalMs` until status is no longer
  // "running", or throw once `timeoutMs` elapses.
  async pollUntilDone(id: number, opts: PollOptions = {}): Promise<AnalysisResult> {
    const { signal, intervalMs = POLL_INTERVAL_MS, timeoutMs = POLL_TIMEOUT_MS } = opts
    const startedAt = Date.now()

    for (;;) {
      if (signal?.aborted) throw new Error('輪詢已取消')

      const res = await get<AnalysisResult>(API_PATHS.ANALYSIS_BY_ID(id))
      if (res.status !== 'running') return res

      if (Date.now() - startedAt >= timeoutMs) {
        throw new Error('輪詢逾時:後端仍在執行,稍後可從歷史紀錄查看結果')
      }

      await sleep(intervalMs, signal)
    }
  },
}
