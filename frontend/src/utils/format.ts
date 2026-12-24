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
export function fmtPct(value: number | null | undefined, digits = 2): string {
  return value == null ? '—' : `${value.toFixed(digits)}%`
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

/** 12.345 → "+12.3%" (signed, for returns); null/undefined → "—". */
export function fmtSignedPct(value: number | null | undefined, digits = 1): string {
  if (value == null) return '—'
  const rounded = Number(value.toFixed(digits)) || 0 // avoid "-0.0%"
  return `${rounded > 0 ? '+' : ''}${rounded.toFixed(digits)}%`
}

/**
 * Quote with thousands separators: 2 decimals, or 4 below 1 (small crypto
 * prices); null/undefined → "—".
 */
export function fmtQuote(value: number | null | undefined): string {
  if (value == null) return '—'
  const digits = Math.abs(value) < 1 ? 4 : 2
  return value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

/** A price for an input box, without float noise: 458.8399963 → "458.84"; null/undefined → "". */
export function priceInputValue(value: number | null | undefined): string {
  return value == null ? '' : String(Number(value.toPrecision(8)))
}

/** R multiple (profit in units of the plan's risk), signed: 1.234 → "+1.23R"; null/undefined → "—". */
export function fmtR(value: number | null | undefined): string {
  if (value == null) return '—'
  const rounded = Number(value.toFixed(2)) || 0 // avoid "-0.00R"
  return `${rounded > 0 ? '+' : ''}${rounded.toFixed(2)}R`
}

/** Plain number with fixed decimals; null/undefined → "—". */
export function fmtNum(value: number | null | undefined, digits = 2): string {
  return value == null ? '—' : value.toFixed(digits)
}

/** Any thrown value as text for the user. */
export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

/** Today as "YYYY-MM-DD" in the user's own timezone. */
export function todayIso(): string {
  return new Date().toLocaleDateString('sv-SE')
}
