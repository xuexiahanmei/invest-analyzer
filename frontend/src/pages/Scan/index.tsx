import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ErrorBanner, Loading, PageHeader } from '@/components'
import { CARD_CLS, PRIMARY_BUTTON_CLS } from '@/constants/styles'
import { BreakoutsTable, SetupsTable } from '@/features/scan'
import { usePolling } from '@/hooks/usePolling'
import { scanService } from '@/services'
import { errorText, fmtDateTime } from '@/utils/format'
import type { VcpReport } from '@/types/scan'

export default function ScanPage() {
  const [report, setReport] = useState<VcpReport | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setReport(await scanService.getReport())
      setError('')
    } catch (e) {
      setError(errorText(e))
    }
  }, [])
  useEffect(() => {
    void (async () => load())()
  }, [load])

  const running = report?.run?.status === 'running'
  usePolling(load, running)

  const start = async () => {
    try {
      setReport(await scanService.start())
      setError('')
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <>
      <PageHeader
        title="選股掃描"
        description="掃過全部美股,找出正在做 VCP(波動收縮)整理的強勢股:回檔一次比一次淺、量縮,等著突破。不用 AI。"
      >
        <button onClick={() => void start()} disabled={!report || running} className={PRIMARY_BUTTON_CLS}>
          {running ? '掃描中…' : '開始掃描'}
        </button>
      </PageHeader>

      <ErrorBanner message={error || (report?.run?.error ? `上次掃描失敗:${report.run.error}` : '')} />

      <main className="space-y-6 px-6 py-6">
        <div className="rounded border border-amber-800/60 bg-amber-950/30 px-4 py-2 text-sm text-amber-300">
          這是觀察名單,不是買進訊號。先前的回測裡,這套規則 11 年只有 199 筆訊號、每筆平均約
          +1.4%,還在運氣可以解釋的範圍,整體也輸給買進持有 SPY。
        </div>

        {running && (
          <p className="animate-pulse text-sm text-slate-300">
            {report.run?.progress ?? '準備中'}…(全部約 3 分鐘,可以先離開這一頁。這段時間 Yahoo
            可能拒絕其他查詢,AI 分析請等掃完幾分鐘後再做)
          </p>
        )}

        {!report ? (
          !error && <Loading />
        ) : report.as_of === null ? (
          !running && (
            <div className="grid h-[240px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40 text-sm text-slate-500">
              <p>
                還沒有掃描結果。按「開始掃描」,或到
                <Link to="/schedule" className="mx-1 text-blue-400 hover:underline">
                  排程
                </Link>
                設定每天自動掃。
              </p>
            </div>
          )
        ) : (
          <Results report={report} />
        )}
      </main>
    </>
  )
}

function Results({ report }: { report: VcpReport }) {
  return (
    <>
      <p className="text-xs text-slate-500">
        依 {report.as_of} 的收盤判斷,比較了 {report.universe_size?.toLocaleString('en-US')}{' '}
        檔成交量夠大的股票。掃描完成於 {report.finished_at && fmtDateTime(report.finished_at)}。
      </p>
      <TableCard
        title={`等待突破(${report.setups.length})`}
        note="型態已經成形、還沒突破。收盤站上突破價、量比到 1.5 以上才算突破;停損是以突破價進場來算。"
        empty="這一天沒有符合的股票。"
        isEmpty={report.setups.length === 0}
      >
        <SetupsTable setups={report.setups} />
      </TableCard>
      <TableCard
        title={`突破紀錄(${report.breakouts.length})`}
        note="每次掃描發現的突破都留在這裡,之後不會修改,方便日後檢驗這套規則到底有沒有用。"
        empty="還沒有突破紀錄。"
        isEmpty={report.breakouts.length === 0}
      >
        <BreakoutsTable breakouts={report.breakouts} />
      </TableCard>
    </>
  )
}

function TableCard({ title, note, empty, isEmpty, children }: {
  title: string
  note: string
  empty: string
  isEmpty: boolean
  children: ReactNode
}) {
  return (
    <section className={CARD_CLS}>
      <h2 className="text-sm font-semibold text-slate-300">{title}</h2>
      <p className="mb-3 mt-1 text-xs text-slate-500">{note}</p>
      {isEmpty ? <p className="text-sm text-slate-500">{empty}</p> : <div className="overflow-x-auto">{children}</div>}
    </section>
  )
}
