// Shared null-safe display formatters for numbers coming from the API.

/**
 * Return-color per TW market convention: red = gain, green = loss
 * (opposite of the US convention). Neutral slate for zero/unknown.
 */
export function returnColorClass(value: number | null | undefined): string {
  if (value == null || value === 0) return 'text-slate-300'
  return value > 0 ? 'text-red-400' : 'text-green-400'
}

/** 12.3456 → "12.35%"; null/undefined → "—". */
export function fmtPct(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(2)}%`
}

/** Price with 2 decimals; null/undefined → "—". */
export function fmtPrice(value: number | null | undefined): string {
  return value == null ? '—' : value.toFixed(2)
}

/** ISO timestamp → zh-TW locale string; falls back to the raw value. */
export function fmtDateTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('zh-TW', { hour12: false })
}
