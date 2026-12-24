export interface PositionSize {
  quantity: number
  /** quantity × entry */
  cost: number
  /** What a stop-out would lose. */
  loss: number
  /** The capital ran out before the risk budget did. */
  limitedByCapital: boolean
}

/**
 * How much to trade so that a stop-out loses `riskPct` percent of the capital,
 * without spending more than the capital (no leverage). Stocks are rounded down
 * to whole shares, crypto to 6 decimals. Null when an input makes no sense.
 */
export function positionSize({ capital, riskPct, entry, stop, market }: {
  capital: number
  riskPct: number
  entry: number
  stop: number
  market: string
}): PositionSize | null {
  const riskPerUnit = Math.abs(entry - stop)
  if (!(capital > 0 && riskPct > 0 && entry > 0 && riskPerUnit > 0)) return null

  const byRisk = (capital * (riskPct / 100)) / riskPerUnit
  const byCapital = capital / entry
  const quantity = roundDown(Math.min(byRisk, byCapital), market === 'crypto' ? 6 : 0)
  return {
    quantity,
    cost: quantity * entry,
    loss: quantity * riskPerUnit,
    limitedByCapital: byCapital < byRisk,
  }
}

function roundDown(value: number, decimals: number): number {
  const factor = 10 ** decimals
  // The tiny addition keeps float noise (99.99999999999999) from costing a whole unit.
  return Math.floor(value * factor + 1e-6) / factor
}
