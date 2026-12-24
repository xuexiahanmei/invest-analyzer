import { useCallback, useEffect, useRef, useState } from 'react'
import { analysisService, metaService, scheduleService } from '@/services'
import { ErrorBanner } from '@/components'
import { ControlPanel, HistoryList, JobsPanel, ResultView } from '@/features/analysis'
import { usePolling } from '@/hooks/usePolling'
import { errorText } from '@/utils/format'
import type { AnalysisListItem, AnalysisResult, AnalyzeRequest, RootInfo } from '@/types/analysis'
import type { Job } from '@/types/schedule'

export default function Dashboard() {
  const [info, setInfo] = useState<RootInfo | null>(null)
  const [online, setOnline] = useState<boolean | null>(null)
  const [history, setHistory] = useState<AnalysisListItem[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [result, setResult] = useState<AnalysisResult | null>(null) // the opened analysis
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  const refreshSidebar = useCallback(async () => {
    try {
      const [h, j] = await Promise.all([analysisService.list(30), scheduleService.list()])
      setHistory(h)
      setJobs(j)
    } catch {
      /* sidebar: fail silently */
    }
  }, [])

  useEffect(() => {
    void (async () => {
      try {
        const r = await metaService.getRoot()
        setInfo(r)
        setOnline(true)
        await refreshSidebar()
      } catch {
        setOnline(false)
      }
    })()
  }, [refreshSidebar])

  // Covers analyses started by the schedule or left behind when another record was opened.
  usePolling(refreshSidebar, history.some((item) => item.status === 'running'))

  // Tracks the poll for the opened analysis, so opening another one cancels it.
  const pollRef = useRef<AbortController | null>(null)
  useEffect(() => () => pollRef.current?.abort(), [])

  /** Show an analysis; while it is still running, keep polling until it finishes. */
  const follow = async (initial: AnalysisResult) => {
    pollRef.current?.abort()
    const controller = new AbortController()
    pollRef.current = controller

    setResult(initial)
    void refreshSidebar()
    if (initial.status !== 'running') return
    try {
      const done = await analysisService.pollUntilDone(initial.id, { signal: controller.signal })
      if (controller.signal.aborted) return // another analysis was opened meanwhile
      setResult(done)
      void refreshSidebar()
    } catch (e) {
      if (!controller.signal.aborted) setError(errorText(e))
    }
  }

  const runAnalyze = async (body: AnalyzeRequest) => {
    setError('')
    setStarting(true)
    try {
      void follow(await analysisService.analyze(body))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setStarting(false)
    }
  }

  const openHistory = async (id: number) => {
    setError('')
    try {
      await follow(await analysisService.get(id))
    } catch (e) {
      setError(errorText(e))
    }
  }

  if (online === false) {
    return (
      <div className="grid place-items-center p-10">
        <div className="max-w-md space-y-3 text-center">
          <h1 className="text-xl font-bold text-red-400">無法連線到後端 API</h1>
          <p className="text-sm text-slate-400">
            請先在另一個終端機啟動後端：
            <br />
            <code className="rounded bg-slate-800 px-1">cd backend; python run.py</code>
          </p>
          <button
            onClick={() => location.reload()}
            className="rounded bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
          >
            重新連線
          </button>
        </div>
      </div>
    )
  }

  return (
    <>
      <div className="flex items-center justify-end px-6 pt-3">
        <span
          className={`rounded-full px-2 py-0.5 text-xs ${
            online ? 'bg-green-900/40 text-green-400' : 'bg-slate-800 text-slate-400'
          }`}
        >
          {online === null ? '連線中…' : '後端已連線'}
        </span>
      </div>

      <ControlPanel
        info={info}
        running={starting || result?.status === 'running'}
        onRun={(body) => void runAnalyze(body)}
      />

      <ErrorBanner message={error} />

      <main className="mt-6 grid grid-cols-1 gap-6 px-6 pb-10 lg:grid-cols-[1fr_320px]">
        <ResultView result={result} />
        <aside className="space-y-6">
          <HistoryList
            items={history}
            activeId={result?.id ?? null}
            onOpen={(id) => void openHistory(id)}
          />
          <JobsPanel jobs={jobs} />
        </aside>
      </main>
    </>
  )
}
