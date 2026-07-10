import { useCallback, useEffect, useState } from 'react'
import { portfolioService } from '@/services'
import { PositionsTable, SourceTable, SummaryCards } from '@/features/portfolio'
import { Loading } from '@/components'
import { fmtDateTime } from '@/utils/format'
import type { PortfolioSnapshot } from '@/types/portfolio'

export default function Portfolio() {
  const [snapshot, setSnapshot] = useState<PortfolioSnapshot | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')

  // Fetch the snapshot; every setState happens after the await, keeping the
  // initial-load effect below clear of react-hooks/set-state-in-effect.
  const load = useCallback(async () => {
    const d = await portfolioService.getSnapshot()
    setSnapshot(d)
    setError('')
  }, [])

  // Initial load. Only this first call shows the full-page spinner (loading
  // starts true and is never set back to true).
  useEffect(() => {
    void (async () => {
      try {
        await load()
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setLoading(false)
      }
    })()
  }, [load])

  // Refresh returns the same snapshot shape, so we can swap state directly.
  const refresh = async () => {
    setRefreshing(true)
    setError('')
    try {
      const d = await portfolioService.refresh()
      setSnapshot(d)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRefreshing(false)
    }
  }

  const removePosition = async (id: number) => {
    setError('')
    try {
      await portfolioService.remove(id)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const positions = snapshot?.positions ?? []
  const summary = snapshot?.summary ?? null

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pt-6">
        <div>
          <h1 className="text-lg font-bold text-slate-100">模擬倉</h1>
          <p className="mt-0.5 text-xs text-slate-500">
            上次更新:{snapshot?.refreshed_at ? fmtDateTime(snapshot.refreshed_at) : '—'}
          </p>
        </div>
        <button
          onClick={() => void refresh()}
          disabled={refreshing || loading}
          className="rounded bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {refreshing ? '更新中…' : '更新報價'}
        </button>
      </div>

      {error && (
        <div className="mx-6 mt-4 rounded border border-red-800 bg-red-950/50 px-4 py-2 text-sm text-red-300">
          ⚠️ {error}
        </div>
      )}

      <main className="space-y-6 px-6 py-6">
        {loading ? (
          <Loading label="載入模擬倉…" />
        ) : !snapshot ? null : positions.length === 0 ? (
          <div className="grid h-[300px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40">
            <div className="max-w-md space-y-2 text-center text-sm text-slate-500">
              <p>目前沒有任何模擬部位。</p>
              <p>請先在後端執行匯入腳本(import API)將分析建議匯入模擬倉,再回到此頁查看績效。</p>
            </div>
          </div>
        ) : (
          <>
            {summary && <SummaryCards summary={summary} />}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
              <PositionsTable positions={positions} onRemove={removePosition} />
              <SourceTable rows={summary?.by_source ?? []} />
            </div>
          </>
        )}
      </main>
    </>
  )
}
