import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loading } from '@/components'
// Direct file imports: the feature's index also exports PlanChart, which would
// pull lightweight-charts into this chart-free page.
import { LIMIT_EXPIRY_BARS } from '@/features/tradePlan/labels'
import { ScorecardTable } from '@/features/tradePlan/ScorecardTable'
import { tradePlanService } from '@/services'
import { fmtDateTime, fmtPct, fmtR, returnColorClass } from '@/utils/format'
import type { PlanFetchFailure, PlanScorecard, ScorecardStats } from '@/types/tradePlan'

const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e))

export default function ScorecardPage() {
  const [card, setCard] = useState<PlanScorecard | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    void (async () => {
      try {
        setCard(await tradePlanService.getScorecard())
      } catch (e) {
        setError(errorText(e))
      } finally {
        setLoading(false)
      }
    })()
  }, [])

  const refresh = async () => {
    setRefreshing(true)
    setError('')
    try {
      setCard(await tradePlanService.refreshScorecard())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 pt-6">
        <div>
          <h1 className="text-lg font-bold text-slate-100">計畫成績</h1>
          <p className="mt-0.5 text-xs text-slate-500">
            用每份 AI 交易計畫之後的 K 線,檢查它先碰到停損還是停利,再依策略 × 模型統計。上次更新:
            {card?.refreshed_at ? fmtDateTime(card.refreshed_at) : '—'}
          </p>
        </div>
        <button
          onClick={() => void refresh()}
          disabled={refreshing || loading}
          className="rounded bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {refreshing ? '更新中…' : '更新成績'}
        </button>
      </div>

      {error && (
        <div className="mx-6 mt-4 rounded border border-red-800 bg-red-950/50 px-4 py-2 text-sm text-red-300">
          ⚠️ {error}
        </div>
      )}

      <main className="space-y-6 px-6 py-6">
        {loading ? (
          <Loading label="載入計畫成績…" />
        ) : !card ? null : card.overall.plans === 0 ? (
          <div className="grid h-[240px] place-items-center rounded-lg border border-slate-800 bg-slate-900/40 text-sm text-slate-500">
            <p>
              還沒有交易計畫。先到
              <Link to="/plan" className="mx-1 text-blue-400 hover:underline">
                交易計畫
              </Link>
              讓 AI 擬定幾份計畫,之後回來按「更新成績」。
            </p>
          </div>
        ) : (
          <>
            <Notice unevaluated={card.overall.unevaluated} failures={card.fetch_failures} />
            <SummaryCards stats={card.overall} />
            <ScorecardTable groups={card.groups} />
            <Rules />
          </>
        )}
      </main>
    </>
  )
}

/** What still needs attention: plans the last refresh could not fetch, else plans never evaluated. */
function Notice({ unevaluated, failures }: { unevaluated: number; failures: PlanFetchFailure[] }) {
  if (failures.length === 0 && unevaluated === 0) return null
  return (
    <div className="rounded border border-amber-800/60 bg-amber-950/30 px-4 py-2 text-sm text-amber-300">
      {failures.length > 0 ? (
        <>
          <p>有 {failures.length} 份計畫抓不到 K 線,這次沒有更新:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-amber-300/80">
            {failures.map((f) => (
              <li key={f.plan_id}>
                #{f.plan_id} · {f.symbol}:{f.reason}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p>有 {unevaluated} 份計畫還沒評估,按「更新成績」抓它們之後的 K 線。</p>
      )}
    </div>
  )
}

function Card({ label, value, valueCls = 'text-slate-100', sub }: {
  label: string
  value: string
  valueCls?: string
  sub?: string
}) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4">
      <div className="text-xs text-slate-400">{label}</div>
      <div className={`mt-1 text-2xl font-bold tabular-nums ${valueCls}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}

/** Where the plans that are not closed trades went, e.g. "共 3 份計畫 · 觀望 2"; zero counts are left out. */
function breakdown(s: ScorecardStats): string {
  const counts: [string, number][] = [
    ['持有中', s.open],
    ['未成交', s.not_filled],
    ['觀望', s.neutral],
    ['無法評估', s.invalid],
    ['尚未評估', s.unevaluated],
  ]
  const shown = counts.filter(([, n]) => n > 0).map(([label, n]) => `${label} ${n}`)
  return [`共 ${s.plans} 份計畫`, ...shown].join(' · ')
}

function SummaryCards({ stats }: { stats: ScorecardStats }) {
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Card
        label="已結束交易"
        value={String(stats.closed)}
        sub={breakdown(stats)}
      />
      <Card label="勝率" value={fmtPct(stats.win_rate_pct)} />
      <Card
        label="平均 R(每筆期望值)"
        value={fmtR(stats.avg_r)}
        valueCls={returnColorClass(stats.avg_r)}
        sub="大於 0 代表長期下來是賺的"
      />
      <Card label="累計 R" value={fmtR(stats.total_r)} valueCls={returnColorClass(stats.total_r)} />
    </div>
  )
}

function Rules() {
  return (
    <details className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 text-sm text-slate-400">
      <summary className="cursor-pointer font-semibold text-slate-300">怎麼算的</summary>
      <ul className="mt-3 list-disc space-y-1.5 pl-5 leading-relaxed">
        <li>每份成功產生的計畫都自動評估,不用手動挑選,避免只記得好看的結果。</li>
        <li>R = 損益 ÷ 進場到停損的距離。+2R 是賺到兩倍的風險,−1R 是正常停損。</li>
        <li>
          市價進場以 AI 看到的最新收盤價成交;掛單進場要等之後的 K 棒碰到掛單價才成交,{LIMIT_EXPIRY_BARS}{' '}
          根內沒碰到算未成交。
        </li>
        <li>只看計畫之後的 K 棒,週期和計畫相同。</li>
        <li>同一根 K 棒同時碰到停損和停利時算停損;跳空越過停損時以開盤價出場。都是偏保守的假設。</li>
        <li>兩段停利:停利 1 先出一半,剩下一半的停損移到進場價,到停利 2 出完。只有一個停利就在那裡全部出場。</li>
        <li>觀望計畫、停損或停利放錯邊的計畫不算交易,不列入勝率與 R。</li>
        <li>不含手續費與滑價;資料來源事後做的權息還原,可能讓舊價位和計畫當時略有差異。</li>
      </ul>
    </details>
  )
}
