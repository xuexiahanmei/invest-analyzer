// Poll a background job (AI analysis, trade plan) until it leaves "running".

// Backend ANALYSIS_TIMEOUT is 180s; 240s leaves buffer for queueing/network
// latency before we give up.
const POLL_INTERVAL_MS = 2500
const POLL_TIMEOUT_MS = 240000

export interface PollOptions {
  /** Stop polling early, e.g. when the user starts a new run. */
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

/** Call `fetchOnce` every `intervalMs` until status is no longer "running"; throw after `timeoutMs`. */
export async function pollUntilDone<T extends { status: string }>(
  fetchOnce: () => Promise<T>,
  opts: PollOptions = {},
): Promise<T> {
  const { signal, intervalMs = POLL_INTERVAL_MS, timeoutMs = POLL_TIMEOUT_MS } = opts
  const startedAt = Date.now()

  for (;;) {
    if (signal?.aborted) throw new Error('輪詢已取消')

    const res = await fetchOnce()
    if (res.status !== 'running') return res

    if (Date.now() - startedAt >= timeoutMs) {
      throw new Error('輪詢逾時:後端仍在執行,稍後可從歷史紀錄查看結果')
    }

    await sleep(intervalMs, signal)
  }
}
