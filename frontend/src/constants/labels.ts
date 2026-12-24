import type { Timeframe } from '@/types/tradePlan'

// Display labels shared across pages; unknown keys fall back to the raw value.

export const MARKET_LABEL: Record<string, string> = {
  us: '美股',
  crypto: '加密貨幣',
  tw: '台股',
}

export const STRATEGY_LABEL: Record<string, string> = {
  trend_following: '趨勢跟蹤',
  trend_200ma: '趨勢200MA(月度)',
  mean_reversion: '均值回歸',
  news_event: '事件驅動',
}

export const TIMEFRAMES: { value: Timeframe; label: string }[] = [
  { value: '15m', label: '15分' },
  { value: '1h', label: '1時' },
  { value: '4h', label: '4時' },
  { value: '1d', label: '日' },
  { value: '1wk', label: '週' },
  { value: '1mo', label: '月' },
]

export const TIMEFRAME_LABEL = Object.fromEntries(
  TIMEFRAMES.map((t) => [t.value, t.label]),
) as Record<Timeframe, string>
