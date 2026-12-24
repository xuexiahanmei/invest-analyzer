import { STRATEGY_LABEL } from '@/constants/labels'
import { fmtQuote, priceInputValue, todayIso } from '@/utils/format'
import type { NewPosition, PositionDirection } from '@/types/portfolio'
import type { VcpCandidate } from '@/types/scan'
import type { TradePlanResult } from '@/types/tradePlan'

/** The add-position form's fields, as typed. */
export interface PositionDraft {
  source: string
  symbol: string
  direction: PositionDirection
  entryDate: string
  entryPrice: string
  stop: string
  target: string
  note: string
}

/** What a page passes along when it links to the portfolio's add form (router state). */
export interface PortfolioLinkState {
  draft: PositionDraft
  /** Something to check before saving. */
  hint?: string
}

export function emptyDraft(): PositionDraft {
  return {
    source: '手動',
    symbol: '',
    direction: 'long',
    entryDate: todayIso(),
    entryPrice: '',
    stop: '',
    target: '',
    note: '',
  }
}

/** An AI trade plan as a position; null when the plan has nothing to enter. */
export function draftFromPlan(result: TradePlanResult): PortfolioLinkState | null {
  const plan = result.plan
  if (!plan || plan.direction === 'neutral' || plan.entry == null) return null

  const isLimit = plan.entry_type === 'limit'
  const target = plan.take_profit_2 ?? plan.take_profit_1
  const hints = [
    isLimit && '這是掛單計畫:等價格真的到了掛單價再加入,進場日填成交那天。',
    plan.take_profit_2 != null &&
      `停利填的是停利 2;想在停利 1(${fmtQuote(plan.take_profit_1)})就全部出場的話請改掉。`,
  ]
  return {
    draft: {
      source: `AI ${STRATEGY_LABEL[result.strategy] ?? result.strategy}`,
      symbol: result.symbol,
      direction: plan.direction === 'bullish' ? 'long' : 'short',
      // A market plan enters at the close the AI saw.
      entryDate: isLimit || !result.as_of ? todayIso() : result.as_of.slice(0, 10),
      entryPrice: priceInputValue(isLimit ? plan.entry : (result.last_close ?? plan.entry)),
      stop: priceInputValue(plan.stop_loss),
      target: priceInputValue(target),
      note: `交易計畫 #${result.id}`,
    },
    hint: hints.filter(Boolean).join(' ') || undefined,
  }
}

/** A breakout from the VCP scan, entered at that day's close. */
export function draftFromBreakout(candidate: VcpCandidate): PortfolioLinkState {
  return {
    draft: {
      source: 'VCP 掃描',
      symbol: candidate.symbol,
      direction: 'long',
      entryDate: candidate.day,
      entryPrice: priceInputValue(candidate.close),
      stop: priceInputValue(candidate.stop),
      target: '',
      note: `突破 ${fmtQuote(candidate.pivot)},RS ${candidate.rs}`,
    },
  }
}

export function toNewPosition(draft: PositionDraft): NewPosition {
  const price = (text: string) => (text.trim() ? Number(text) : undefined)
  return {
    source: draft.source.trim(),
    symbol: draft.symbol.trim(),
    direction: draft.direction,
    entry_date: draft.entryDate,
    entry_price: price(draft.entryPrice),
    invalid: price(draft.stop),
    target: price(draft.target),
    note: draft.note.trim() || undefined,
  }
}
