import { Link } from 'react-router-dom'
import { draftFromBreakout } from '@/features/portfolio/drafts'
import { fmtNum, fmtPct, fmtQuote, fmtSignedPct } from '@/utils/format'
import type { VcpCandidate } from '@/types/scan'

const td = 'px-2 py-2 whitespace-nowrap'
const tdRight = `${td} text-right tabular-nums`

function Header({ labels }: { labels: string[] }) {
  return (
    <thead>
      <tr className="border-b border-slate-800 text-xs text-slate-500">
        {labels.map((label) => (
          <th key={label} className={`${td} font-medium ${label === '突破日' || label === '股票' ? 'text-left' : 'text-right'}`}>
            {label}
          </th>
        ))}
        <th className={td} />
      </tr>
    </thead>
  )
}

/** The cells both tables share: the stop (measured from `entry`) and how the base looks. */
function BaseCells({ candidate: c, entry }: { candidate: VcpCandidate; entry: number }) {
  return (
    <>
      <td className={`${tdRight} text-slate-300`}>
        {fmtQuote(c.stop)}
        <span className="ml-1 text-xs text-slate-500">{fmtSignedPct((c.stop / entry - 1) * 100)}</span>
      </td>
      <td className={`${tdRight} text-slate-400`}>{fmtNum(c.rs, 0)}</td>
      <td className={`${tdRight} text-slate-400`}>{c.depths_pct.map((d) => fmtPct(d, 1)).join(' → ')}</td>
      <td className={`${tdRight} text-slate-400`}>{c.base_bars}</td>
      <td className={`${tdRight} text-slate-400`}>{fmtNum(c.volume_ratio)}</td>
    </>
  )
}

function StockCell({ candidate: c }: { candidate: VcpCandidate }) {
  return (
    <td className={`${td} max-w-[220px] truncate`} title={c.name}>
      <span className="font-medium text-slate-200">{c.symbol}</span>
      <span className="ml-2 text-xs text-slate-500">{c.name}</span>
    </td>
  )
}

function ChartLink({ symbol }: { symbol: string }) {
  return (
    <Link to={`/plan?symbol=${encodeURIComponent(symbol)}`} className="text-xs text-blue-400 hover:text-blue-300">
      看圖
    </Link>
  )
}

const BASE_LABELS = ['停損', 'RS', '各段回檔', '整理天數', '量比']

/** Stocks still below the price to break out of. */
export function SetupsTable({ setups }: { setups: VcpCandidate[] }) {
  return (
    <table className="w-full text-sm">
      <Header labels={['股票', '收盤', '突破價', '還差', ...BASE_LABELS]} />
      <tbody>
        {setups.map((c) => (
          <tr key={c.symbol} className="border-b border-slate-800/60 last:border-0 hover:bg-slate-800/30">
            <StockCell candidate={c} />
            <td className={`${tdRight} text-slate-300`}>{fmtQuote(c.close)}</td>
            <td className={`${tdRight} font-medium text-slate-100`}>{fmtQuote(c.pivot)}</td>
            <td className={`${tdRight} text-slate-300`}>{fmtPct((c.pivot / c.close - 1) * 100, 1)}</td>
            <BaseCells candidate={c} entry={c.pivot} />
            <td className={`${td} text-right`}>
              <ChartLink symbol={c.symbol} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Every breakout on record. */
export function BreakoutsTable({ breakouts }: { breakouts: VcpCandidate[] }) {
  return (
    <table className="w-full text-sm">
      <Header labels={['突破日', '股票', '收盤', '突破價', ...BASE_LABELS]} />
      <tbody>
        {breakouts.map((c) => (
          <tr key={`${c.symbol}-${c.day}`} className="border-b border-slate-800/60 last:border-0 hover:bg-slate-800/30">
            <td className={`${td} text-slate-400`}>{c.day}</td>
            <StockCell candidate={c} />
            <td className={`${tdRight} text-slate-300`}>{fmtQuote(c.close)}</td>
            <td className={`${tdRight} font-medium text-slate-100`}>{fmtQuote(c.pivot)}</td>
            <BaseCells candidate={c} entry={c.close} />
            <td className={`${td} space-x-3 text-right`}>
              <ChartLink symbol={c.symbol} />
              <Link
                to="/portfolio"
                state={draftFromBreakout(c)}
                className="text-xs text-blue-400 hover:text-blue-300"
              >
                加入模擬倉
              </Link>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
