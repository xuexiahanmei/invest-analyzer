import { fmtQuote } from '@/utils/format'
import type { TradePlan, TradePlanMetrics } from '@/types/tradePlan'
import { KEY_LEVEL_COLOR } from './colors'

/** Code-side checks, the model's reasoning, invalidation and key levels. */
export function PlanReasons({ plan, metrics }: { plan: TradePlan; metrics: TradePlanMetrics | null }) {
  const warnings = metrics?.warnings ?? []
  return (
    <div className="space-y-5">
      {warnings.length > 0 && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 px-4 py-3 text-sm text-amber-300">
          <div className="mb-1 font-semibold">系統檢查(依計畫價位計算,非 AI 判斷)</div>
          <ul className="list-disc space-y-0.5 pl-5">
            {warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <section>
        <h3 className="flex items-center gap-2 font-semibold text-slate-100">
          結構理由
          <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-300">{plan.reasons.length}</span>
        </h3>
        <ul className="mt-2 list-disc space-y-2 pl-5 leading-relaxed text-slate-300">
          {plan.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="font-semibold text-slate-100">失效條件</h3>
        <p className="mt-1 leading-relaxed text-slate-300">{plan.invalidation}</p>
      </section>

      {plan.key_levels.length > 0 && (
        <section>
          <h3 className="font-semibold text-slate-100">關鍵價位</h3>
          <ul className="mt-2 space-y-1 text-sm">
            {plan.key_levels.map((k) => (
              <li key={`${k.label}-${k.price}`} className="flex items-center gap-2 text-slate-300">
                <span className="inline-block h-0.5 w-4" style={{ backgroundColor: KEY_LEVEL_COLOR }} />
                <span className="tabular-nums">{fmtQuote(k.price)}</span>
                <span>{k.label}</span>
                <span className="text-xs text-slate-500">{k.kind === 'support' ? '支撐' : '壓力'}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
