import { useState } from 'react'
import { Field } from '@/components'
import { CARD_CLS, INPUT_CLS } from '@/constants/styles'
import { fmtPct, fmtQuote } from '@/utils/format'
import { positionSize } from './positionSize'

const SHARES_PER_LOT = 1000 // one Taiwan board lot (張)

/** An input's text, remembered in this browser under `key`. */
function useStoredText(key: string, initial: string) {
  const [text, setText] = useState(() => localStorage.getItem(key) ?? initial)
  const store = (next: string) => {
    localStorage.setItem(key, next)
    setText(next)
  }
  return [text, store] as const
}

function fmtQuantity(quantity: number, market: string): string {
  if (market === 'crypto') return `${quantity} 顆`
  const shares = `${quantity.toLocaleString('en-US')} 股`
  const lots = Math.floor(quantity / SHARES_PER_LOT)
  if (market !== 'tw' || lots === 0) return shares
  const oddShares = quantity % SHARES_PER_LOT
  return `${shares}(${lots} 張${oddShares ? ` + ${oddShares} 股` : ''})`
}

/**
 * How many shares to trade for a fixed loss at the stop. Capital is remembered
 * per currency: give the component a `key` that changes with the currency.
 */
export function PositionSizer({ entry, stop, market }: { entry: number; stop: number; market: string }) {
  const currency = market === 'tw' ? 'TWD' : 'USD'
  const [capital, setCapital] = useStoredText(`sizing.capital.${currency}`, '')
  const [riskPct, setRiskPct] = useStoredText('sizing.riskPct', '1')

  const size = positionSize({ capital: Number(capital), riskPct: Number(riskPct), entry, stop, market })
  const ofCapital = (amount: number) => fmtPct((amount / Number(capital)) * 100)

  return (
    <div className={`${CARD_CLS} flex flex-wrap items-end gap-x-6 gap-y-3`}>
      <Field label={`可用資金(${currency})`}>
        <input
          type="number"
          min={0}
          className={`${INPUT_CLS} w-36`}
          value={capital}
          placeholder={currency === 'TWD' ? '例:300000' : '例:10000'}
          onChange={(e) => setCapital(e.target.value)}
        />
      </Field>
      <Field label="這筆最多虧資金的 %">
        <input
          type="number"
          min={0}
          step={0.25}
          className={`${INPUT_CLS} w-24`}
          value={riskPct}
          onChange={(e) => setRiskPct(e.target.value)}
        />
      </Field>
      <div className="min-w-[260px] flex-1 text-sm text-slate-300">
        {!size ? (
          <span className="text-slate-500">填入資金,就會依進場到停損的距離算出可以買多少。</span>
        ) : size.quantity === 0 ? (
          <span className="text-amber-300">以這個資金和風險,連最小單位都買不起。</span>
        ) : (
          <>
            <div className="text-2xl font-semibold tabular-nums text-slate-100">
              {fmtQuantity(size.quantity, market)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              約 {fmtQuote(size.cost)} {currency}(資金的 {ofCapital(size.cost)}),碰到停損約虧{' '}
              {fmtQuote(size.loss)} {currency}({ofCapital(size.loss)})
              {size.limitedByCapital && ';受資金上限限制,不開槓桿'}
            </div>
          </>
        )}
      </div>
      <p className="w-full text-xs text-slate-500">不含手續費、稅與滑價;跳空時實際虧損可能更大。</p>
    </div>
  )
}
