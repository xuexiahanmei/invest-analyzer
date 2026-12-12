import type { Confidence, EntryType, PlanDirection, Timeframe } from '@/types/tradePlan'

export const TIMEFRAMES: { value: Timeframe; label: string }[] = [
  { value: '15m', label: '15分' },
  { value: '1h', label: '1時' },
  { value: '1d', label: '日' },
  { value: '1wk', label: '週' },
  { value: '1mo', label: '月' },
]

export const TIMEFRAME_LABEL: Record<Timeframe, string> = Object.fromEntries(
  TIMEFRAMES.map((t) => [t.value, t.label]),
) as Record<Timeframe, string>

export const DIRECTION_LABEL: Record<PlanDirection, string> = {
  bullish: '看多',
  bearish: '看空',
  neutral: '觀望',
}

export const ENTRY_TYPE_LABEL: Record<EntryType, string> = {
  market: '市價進場',
  limit: '掛單進場',
  none: '暫不進場',
}

export const CONFIDENCE_LABEL: Record<Confidence, string> = {
  low: '低',
  medium: '中',
  high: '高',
}
