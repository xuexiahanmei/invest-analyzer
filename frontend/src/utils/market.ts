import type { DataProviderInfo, RootInfo } from '@/types/analysis'

/**
 * Infer the market from a yfinance-style ticker, with the same suffix rules
 * as the backend's market_service.guess_market(): decides which data
 * sources can serve the symbol.
 */
export function guessMarket(symbol: string): string {
  const s = symbol.trim().toUpperCase()
  if (s.endsWith('-USD')) return 'crypto'
  if (s.endsWith('.TW') || s.endsWith('.TWO')) return 'tw'
  return 'us'
}

/**
 * "aapl, 2330.tw" → ["AAPL", "2330.TW"]. Separated by spaces, commas, or what a
 * Chinese keyboard types instead: the full-width comma (U+FF0C) and U+3001.
 */
export function parseSymbols(text: string): string[] {
  return text.toUpperCase().split(/[\s,\uff0c\u3001]+/).filter(Boolean)
}

/** Why a data source can't serve these markets, for display; '' when it can. */
export function dataSourceIssue(provider: DataProviderInfo, markets: string[]): string {
  // A missing key comes first: it's the more fundamental reason.
  if (!provider.ready) return '未設金鑰'
  return markets.every((m) => provider.markets.includes(m)) ? '' : '不支援此市場'
}

/** The picked data source, or '' (the backend's default) when it can't serve these markets. */
export function usableDataSource(info: RootInfo | null, picked: string, markets: string[]): string {
  const provider = info?.data_providers.find((p) => p.name === picked)
  return provider && dataSourceIssue(provider, markets) === '' ? picked : ''
}
