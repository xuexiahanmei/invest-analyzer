import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ErrorBanner, Loading, PageHeader } from '@/components'
import { PRIMARY_BUTTON_CLS, SECONDARY_BUTTON_CLS } from '@/constants/styles'
import { AddPositionForm, PositionsTable, SourceTable, SummaryCards } from '@/features/portfolio'
import { emptyDraft, type PortfolioLinkState } from '@/features/portfolio/drafts'
import { portfolioService } from '@/services'
import { errorText, fmtDateTime } from '@/utils/format'
import type { NewPosition, PortfolioSnapshot, Position } from '@/types/portfolio'

export default function Portfolio() {
  const navigate = useNavigate()
  // Another page may link here with a position to add (see features/portfolio/drafts).
  const linked = useLocation().state as PortfolioLinkState | null

  const [snapshot, setSnapshot] = useState<PortfolioSnapshot | null>(null)
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState<PortfolioLinkState | null>(linked)
  const [saving, setSaving] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => setSnapshot(await portfolioService.getSnapshot()), [])

  useEffect(() => {
    void (async () => {
      try {
        await load()
      } catch (e) {
        setError(errorText(e))
      } finally {
        setLoading(false)
      }
    })()
  }, [load])

  const refresh = async () => {
    setRefreshing(true)
    setError('')
    try {
      setSnapshot(await portfolioService.refresh())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setRefreshing(false)
    }
  }

  /** Save one change and reload; resolves to false (with the reason shown) when it was refused. */
  const save = async (change: () => Promise<unknown>): Promise<boolean> => {
    setSaving(true)
    setError('')
    try {
      await change()
      await load()
      return true
    } catch (e) {
      setError(errorText(e))
      return false
    } finally {
      setSaving(false)
    }
  }

  const closeForm = () => {
    setForm(null)
    // Forget the linked position, or reloading the page would offer it again.
    if (linked) void navigate('.', { replace: true, state: null })
  }

  const addPosition = async (position: NewPosition) => {
    if (await save(() => portfolioService.add(position))) {
      closeForm()
      void refresh() // prices the new position
    }
  }

  const closePosition = async (id: number, exitPrice: number, exitDate: string) => {
    const saved = await save(() => portfolioService.close(id, exitPrice, exitDate))
    if (saved) void refresh() // settles its SPY benchmark
    return saved
  }

  const removePosition = (p: Position) => {
    if (window.confirm(`刪除 ${p.symbol}(${p.entry_date} 進場)?它的損益也會從績效統計中消失。`)) {
      void save(() => portfolioService.remove(p.id))
    }
  }

  const positions = snapshot?.positions ?? []
  const missing = snapshot?.missing_symbols ?? []

  return (
    <>
      <PageHeader
        title="模擬倉"
        description={<>上次更新:{snapshot?.refreshed_at ? fmtDateTime(snapshot.refreshed_at) : '—'}</>}
      >
        <button
          onClick={() => setForm({ draft: emptyDraft() })}
          disabled={form !== null}
          className={SECONDARY_BUTTON_CLS}
        >
          新增部位
        </button>
        <button onClick={() => void refresh()} disabled={refreshing || loading} className={PRIMARY_BUTTON_CLS}>
          {refreshing ? '更新中…' : '更新報價'}
        </button>
      </PageHeader>

      <ErrorBanner message={error} />

      <main className="space-y-6 px-6 py-6">
        {form && (
          <AddPositionForm
            initial={form.draft}
            hint={form.hint}
            sources={snapshot?.summary.by_source.map((s) => s.source) ?? []}
            saving={saving}
            onSubmit={(position) => void addPosition(position)}
            onCancel={closeForm}
          />
        )}
        {missing.length > 0 && (
          <div className="rounded border border-amber-800/60 bg-amber-950/30 px-4 py-2 text-sm text-amber-300">
            抓不到這些代號的行情:{missing.join('、')}。請確認代號沒打錯(美股 AAPL、加密 BTC-USD、台股
            2330.TW,上櫃是 .TWO)。
          </div>
        )}
        {loading ? (
          <Loading label="載入模擬倉…" />
        ) : !snapshot ? null : positions.length === 0 ? (
          <div className="grid h-[300px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40">
            <div className="max-w-md space-y-2 text-center text-sm text-slate-500">
              <p>目前沒有任何模擬部位。</p>
              <p>按右上角「新增部位」,或從交易計畫、選股掃描頁按「加入模擬倉」。</p>
            </div>
          </div>
        ) : (
          <>
            <SummaryCards summary={snapshot.summary} />
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
              <PositionsTable
                positions={positions}
                busy={saving}
                onClosePosition={closePosition}
                onRemove={removePosition}
              />
              <SourceTable rows={snapshot.summary.by_source} />
            </div>
          </>
        )}
      </main>
    </>
  )
}
