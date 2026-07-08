import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Badge, Loading } from '@/components'
import type { ResultMeta } from '@/types/analysis'

export function ResultView({
  markdown,
  meta,
  loading,
}: {
  markdown: string
  meta: ResultMeta | null
  loading: boolean
}) {
  return (
    <section className="min-h-[400px] rounded-lg border border-slate-800 bg-slate-900/40 p-5">
      {loading ? (
        <Loading label="AI 分析中，約需 30–90 秒…" />
      ) : !markdown ? (
        <div className="flex h-[360px] items-center justify-center text-sm text-slate-500">
          選好條件後按「開始分析」，或從右側點開歷史紀錄。
        </div>
      ) : (
        <>
          {meta && (
            <div className="mb-4 flex flex-wrap gap-2 text-xs">
              {meta.status === 'failed' && (
                <span className="rounded-full border border-red-800 bg-red-950/50 px-2.5 py-0.5 text-red-300">
                  失敗
                </span>
              )}
              <Badge>{meta.market}</Badge>
              <Badge>{meta.strategy}</Badge>
              <Badge>模型 {meta.model}</Badge>
              {meta.data_source && <Badge>來源 {meta.data_source}</Badge>}
              <Badge>{meta.symbols.join(', ')}</Badge>
              {meta.cost_usd != null && <Badge>參考成本 ${meta.cost_usd.toFixed(4)}</Badge>}
              {meta.id != null && <Badge>#{meta.id}</Badge>}
            </div>
          )}
          <div className="markdown text-slate-300">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{markdown}</ReactMarkdown>
          </div>
        </>
      )}
    </section>
  )
}
