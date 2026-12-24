import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Badge, Loading } from '@/components'
import type { AnalysisResult } from '@/types/analysis'

/** One analysis: still running, failed with its reason, or the report. */
export function ResultView({ result }: { result: AnalysisResult | null }) {
  return (
    <section className="min-h-[400px] rounded-lg border border-slate-800 bg-slate-900/40 p-5">
      {!result ? (
        <div className="flex h-[360px] items-center justify-center text-sm text-slate-500">
          選好條件後按「開始分析」,或從右側點開歷史紀錄。
        </div>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2 text-xs">
            <Badge>#{result.id}</Badge>
            <Badge>{result.market}</Badge>
            <Badge>{result.strategy}</Badge>
            <Badge>模型 {result.model}</Badge>
            <Badge>來源 {result.data_source}</Badge>
            <Badge>{result.symbols.join(', ')}</Badge>
            {result.cost_usd != null && <Badge>參考成本 ${result.cost_usd.toFixed(4)}</Badge>}
          </div>
          <Body result={result} />
        </>
      )}
    </section>
  )
}

function Body({ result }: { result: AnalysisResult }) {
  if (result.status === 'running') {
    return <Loading label="AI 分析中,約需 30–90 秒…" />
  }
  if (result.status === 'failed') {
    return (
      <div className="rounded border border-red-800 bg-red-950/50 px-4 py-3 text-sm text-red-300">
        ⚠️ 這次分析失敗:{result.error ?? '沒有留下原因'}
      </div>
    )
  }
  return (
    <div className="markdown text-slate-300">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.result}</ReactMarkdown>
    </div>
  )
}
