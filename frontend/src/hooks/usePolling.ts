import { useEffect } from 'react'

const RUNNING_MS = 3000
const IDLE_MS = 30000

/**
 * Keep a page current by calling `load` (keep it stable with useCallback) every
 * few seconds while something runs, and now and then otherwise: scheduled jobs
 * start by themselves.
 */
export function usePolling(load: () => void, isRunning: boolean) {
  const delayMs = isRunning ? RUNNING_MS : IDLE_MS
  useEffect(() => {
    const timer = setInterval(load, delayMs)
    return () => clearInterval(timer)
  }, [load, delayMs])
}
