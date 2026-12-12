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
