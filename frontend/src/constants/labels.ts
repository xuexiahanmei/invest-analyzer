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
