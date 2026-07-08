import { useCallback, useEffect, useRef, useState } from 'react'
import { analysisService, metaService } from '@/services'
import { ControlPanel, HistoryList, JobsPanel, ResultView } from '@/features/analysis'
import type {
  AnalysisListItem,
  AnalyzeRequest,
  JobInfo,
  ResultMeta,
  RootInfo,
} from '@/types/analysis'

export default function Dashboard() {
  const [info, setInfo] = useState<RootInfo | null>(null)
  const [online, setOnline] = useState<boolean | null>(null)
  const [history, setHistory] = useState<AnalysisListItem[]>([])
  const [jobs, setJobs] = useState<JobInfo[]>([])
  const [resultMd, setResultMd] = useState('')
  const [meta, setMeta] = useState<ResultMeta | null>(null)
  const [activeId, setActiveId] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Mirrors activeId for the long-lived pollUntilDone continuation below, whose
  // closure would otherwise only see the value from when runAnalyze started.
  const activeIdRef = useRef<number | null>(null)
  useEffect(() => {
    activeIdRef.current = activeId
  }, [activeId])

  // Tracks the in-flight poll so a fresh run can cancel a stale one.
  const pollControllerRef = useRef<AbortController | null>(null)
  useEffect(() => () => pollControllerRef.current?.abort(), [])

  const refreshSidebar = useCallback(async () => {
    try {
      const [h, j] = await Promise.all([analysisService.list(30), metaService.getJobs()])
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

  const runAnalyze = async (body: AnalyzeRequest) => {
    // A fresh run supersedes whatever poll is still going from a previous click.
    pollControllerRef.current?.abort()
    const controller = new AbortController()
    pollControllerRef.current = controller
    const isCurrent = () => pollControllerRef.current === controller

    setLoading(true)
    setError('')
    try {
      const res = await analysisService.analyze(body)
      setActiveId(res.id) // select the new running row so its result lands here
      await refreshSidebar() // history shows the new "running" row right away

      const done = await analysisService.pollUntilDone(res.id, { signal: controller.signal })
      if (!isCurrent()) return // superseded by a newer run while polling

      // Only overwrite the main panel if the user hasn't since opened another
      // history item; the sidebar refresh below always happens regardless.
      if (activeIdRef.current === done.id) {
        if (done.status === 'failed') {
          setError(done.error ?? '分析失敗')
        } else {
          setResultMd(done.result)
          setMeta({
            id: done.id,
            market: done.market,
            strategy: done.strategy,
            model: done.model,
            symbols: done.symbols,
            cost_usd: done.cost_usd,
            status: done.status,
            data_source: done.data_source,
          })
          setActiveId(done.id)
        }
      }
      await refreshSidebar()
    } catch (e) {
      if (!isCurrent()) return // stale run (cancelled or late failure); ignore
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (isCurrent()) setLoading(false)
    }
  }

  const openHistory = async (id: number) => {
    setError('')
    try {
      const d = await analysisService.get(id)
      setResultMd(d.result)
      setMeta({
        id: d.id,
        market: d.market,
        strategy: d.strategy,
        model: d.model,
        symbols: d.symbols,
        cost_usd: d.cost_usd,
        status: d.status,
        data_source: d.data_source,
      })
      setActiveId(id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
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

      <ControlPanel info={info} loading={loading} onRun={runAnalyze} />

      {error && (
        <div className="mx-6 mb-4 rounded border border-red-800 bg-red-950/50 px-4 py-2 text-sm text-red-300">
          ⚠️ {error}
        </div>
      )}

      <main className="grid grid-cols-1 gap-6 px-6 pb-10 lg:grid-cols-[1fr_320px]">
        <ResultView markdown={resultMd} meta={meta} loading={loading} />
        <aside className="space-y-6">
          <HistoryList items={history} activeId={activeId} onOpen={openHistory} />
          <JobsPanel
            jobs={jobs}
            onReload={async () => {
              await metaService.reloadJobs()
              await refreshSidebar()
            }}
          />
        </aside>
      </main>
    </>
  )
}
