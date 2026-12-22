import type {
  Confidence,
  EntryType,
  ExitReason,
  OutcomeStatus,
  PlanDirection,
  Timeframe,
} from '@/types/tradePlan'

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

export const OUTCOME_LABEL: Record<OutcomeStatus, string> = {
  pending: '等待成交',
  open: '持有中',
  closed: '已結束',
  expired: '未成交',
  neutral: '觀望',
  invalid: '無法評估',
}

export const EXIT_REASON_LABEL: Record<ExitReason, string> = {
  stop: '停損出場',
  target: '停利出場',
  breakeven: '達停利 1 後保本出場',
}

// Must match LIMIT_EXPIRY_BARS in backend/app/services/plan_outcome_service.py.
export const LIMIT_EXPIRY_BARS = 20
